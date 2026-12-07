"""Batch ingestion for the local MVP catalogue.

The seed CSV is deliberately read from the container filesystem. Product
extraction is optional for local/offline demos and requires Firecrawl.
"""

import json
from hashlib import sha1
from pathlib import Path
from typing import Optional
from urllib.parse import urljoin, urlparse

from pydantic import BaseModel, Field

from .catalog import load_catalog
from .config import get_settings
from .embeddings import Embeddings
from .geocode import enrich
from .models import CatalogItem
from .pinecone_store import PineconeStore


class Product(BaseModel):
    product_name: str
    price: Optional[float] = None
    currency: str = "EUR"
    product_url: str = ""
    image_url: str = ""
    style_description: str = ""


class ProductExtraction(BaseModel):
    products: list[Product] = Field(default_factory=list)


def _as_dict(value):
    if isinstance(value, dict):
        return value
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if hasattr(value, "__dict__"):
        return vars(value)
    return {}


def _https_url(value: str, base_url: str) -> str:
    if not value:
        return ""
    resolved = urljoin(base_url, value.strip())
    parsed = urlparse(resolved)
    if parsed.scheme == "http":
        resolved = resolved.replace("http://", "https://", 1)
    return resolved if urlparse(resolved).scheme == "https" else ""


def _normalise_product(product: Product, website: str) -> Product:
    product.product_url = _https_url(product.product_url, website) or website
    product.image_url = _https_url(product.image_url, website)
    return product


def _firecrawl_products(website: str, settings) -> tuple[list[Product], str]:
    if not settings.firecrawl_api_key or not website:
        return [], ""
    try:
        from firecrawl import Firecrawl
    except ModuleNotFoundError:
        print("Firecrawl SDK is not installed; skipping structured product extraction. Install requirements.txt.")
        return [], ""

    client = Firecrawl(api_key=settings.firecrawl_api_key)
    prompt = (
        "Extract clothing and accessory products from this website. Return only products "
        "with a product name, price when visible, currency, canonical product URL, "
        "image URL, and a concise style description."
    )
    og_image = ""
    payload = {}
    try:
        result = client.scrape(
            website,
            formats=[
                {"type": "json", "schema": ProductExtraction.model_json_schema(), "prompt": prompt},
                "markdown",
            ],
        )
        result_dict = _as_dict(result)
        data = _as_dict(result_dict.get("data", result_dict))
        metadata = _as_dict(data.get("metadata", result_dict.get("metadata", {})))
        og_image = _https_url(metadata.get("ogImage") or metadata.get("og:image", ""), website)
        payload = data.get("json", data.get("structuredData", data))
    except Exception:
        # Older Firecrawl SDKs expose structured extraction separately.
        result = client.extract(urls=[website], prompt=prompt, schema=ProductExtraction.model_json_schema())
        result_dict = _as_dict(result)
        payload = result_dict.get("data", result_dict)

    if isinstance(payload, str):
        payload = json.loads(payload)
    if isinstance(payload, dict) and "products" in payload:
        products = [Product.model_validate(item) for item in payload["products"]]
        return [_normalise_product(product, website) for product in products], og_image
    return [], og_image


def ingest(local_only: bool = False) -> dict:
    settings = get_settings()
    items = enrich(load_catalog(settings.dataset_file))
    products = []
    if not local_only:
        for item in items:
            try:
                extracted, og_image = _firecrawl_products(item.website, settings)
                item.og_image = og_image
                item.image_url = item.image_url or og_image
                products.extend((item, product) for product in extracted)
            except Exception as exc:
                print(f"Firecrawl skipped for {item.brand_name}: {exc}")

    embedder = Embeddings(settings)
    brand_vectors = embedder.embed([" ".join([x.brand_name, x.city, x.categories, x.description]) for x in items])
    product_texts = [" ".join([product.product_name, product.style_description, item.brand_name, item.city]) for item, product in products]
    product_vectors = embedder.embed(product_texts) if product_texts else []

    product_items = []
    for item, product in products:
        product_items.append(CatalogItem(
            id=sha1(f"product:{item.brand_name}:{product.product_url}:{product.product_name}".encode()).hexdigest()[:16],
            doc_type="product",
            brand_name=item.brand_name,
            website=item.website,
            city=item.city,
            postal_code=item.postal_code,
            country_code=item.country_code,
            description=product.style_description,
            categories=item.categories,
            product_name=product.product_name,
            price_eur=product.price,
            price_range="",
            product_url=product.product_url,
            image_url=product.image_url or item.og_image,
            og_image=item.og_image,
            logo_url=item.logo_url,
        ))

    # Keep Pinecone in sync when credentials are available. The local export
    # remains the portable source for offline/demo runs.
    pinecone = PineconeStore(settings)
    if pinecone.enabled:
        pinecone.upsert(items, brand_vectors)
        if product_items and product_vectors:
            pinecone.upsert(product_items, product_vectors)

    # Keep a portable local export for the fallback retrieval path.
    export_path = Path(settings.dataset_file).with_name("olive_ingest.json")
    export_path.write_text(json.dumps({
        "brands": [item.to_dict() for item in items],
        "products": [{
            "brand_name": item.brand_name,
            "website": item.website,
            "city": item.city,
            "categories": item.categories,
            **product.model_dump(),
            "og_image": item.og_image,
        } for item, product in products],
        "embedding_model": embedder.model_name,
        "brand_vector_count": len(brand_vectors),
        "product_vector_count": len(product_vectors),
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    return {"brands": len(items), "products": len(products), "export": str(export_path)}


if __name__ == "__main__":
    print(json.dumps(ingest(), indent=2))
