"""Batch ingestion for the local MVP catalogue.

The seed CSV is deliberately read from the container filesystem. Product
extraction is optional for local/offline demos and requires Firecrawl.
"""

import json
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

from .catalog import load_catalog
from .config import get_settings
from .embeddings import Embeddings
from .geocode import enrich


class Product(BaseModel):
    product_name: str
    price: Optional[float] = None
    currency: str = "EUR"
    product_url: str = ""
    image_url: str = ""
    style_description: str = ""


class ProductExtraction(BaseModel):
    products: list[Product] = Field(default_factory=list)


def _firecrawl_products(website: str, settings) -> list[Product]:
    if not settings.firecrawl_api_key or not website:
        return []
    try:
        from firecrawl import Firecrawl
    except ModuleNotFoundError:
        print("Firecrawl SDK is not installed; skipping structured product extraction. Install requirements.txt.")
        return []

    client = Firecrawl(api_key=settings.firecrawl_api_key)
    prompt = (
        "Extract clothing and accessory products from this website. Return only products "
        "with a product name, price when visible, currency, canonical product URL, "
        "image URL, and a concise style description."
    )
    result = client.extract(urls=[website], prompt=prompt, schema=ProductExtraction.model_json_schema())
    payload = result.get("data", result) if isinstance(result, dict) else getattr(result, "data", result)
    if isinstance(payload, str):
        payload = json.loads(payload)
    if isinstance(payload, dict) and "products" in payload:
        return [Product.model_validate(item) for item in payload["products"]]
    return []


def ingest(local_only: bool = False) -> dict:
    settings = get_settings()
    items = enrich(load_catalog(settings.dataset_file))
    products = []
    if not local_only:
        for item in items:
            try:
                products.extend((item, product) for product in _firecrawl_products(item.website, settings))
            except Exception as exc:
                print(f"Firecrawl skipped for {item.brand_name}: {exc}")

    embedder = Embeddings(settings)
    brand_vectors = embedder.embed([" ".join([x.brand_name, x.city, x.categories, x.description]) for x in items])
    product_texts = [" ".join([product.product_name, product.style_description, item.brand_name, item.city]) for item, product in products]
    product_vectors = embedder.embed(product_texts) if product_texts else []

    # Keep a portable local export for the fallback retrieval path.
    export_path = Path(settings.dataset_file).with_name("olive_ingest.json")
    export_path.write_text(json.dumps({
        "brands": [item.to_dict() for item in items],
        "products": [{"brand_name": item.brand_name, **product.model_dump()} for item, product in products],
        "embedding_model": embedder.model_name,
        "brand_vector_count": len(brand_vectors),
        "product_vector_count": len(product_vectors),
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    return {"brands": len(items), "products": len(products), "export": str(export_path)}


if __name__ == "__main__":
    print(json.dumps(ingest(), indent=2))
