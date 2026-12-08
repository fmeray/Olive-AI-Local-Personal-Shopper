"""Idempotently scrape and index products for brands already in Pinecone.

Usage::

    python -m olive.enrich_products
    python -m olive.enrich_products --force

The script uses deterministic product IDs and updates the parent brand's
``scraped_at`` metadata only after a successful scrape/upsert.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

from pydantic import BaseModel, Field

from .catalog import embedding_text
from .models import CatalogItem
from .config import get_settings
from .embeddings import Embeddings
from .pinecone_store import PineconeStore
from .utils import as_dict, get_logger, https_url, slugify

log = get_logger(__name__)


class ProductItem(BaseModel):
    product_name: str = ""
    description: str = ""
    price: float | None = None
    currency: str = "EUR"
    product_url: str = ""
    image_url: str = ""


class ProductList(BaseModel):
    products: list[ProductItem] = Field(default_factory=list)


def _scraped_at(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _iter_vector_ids(response: Any) -> Iterable[str]:
    """Handle the list response shapes used by current Pinecone SDKs."""
    if isinstance(response, dict):
        values = response.get("vectors") or response.get("ids") or response.get("data") or []
    else:
        values = getattr(response, "vectors", None) or getattr(response, "ids", None) or response
    if isinstance(values, str):
        values = [values]
    for value in values or []:
        if isinstance(value, str):
            yield value
        elif isinstance(value, dict) and value.get("id"):
            yield str(value["id"])
        elif getattr(value, "id", None):
            yield str(value.id)


def _all_vector_ids(index, namespace: str) -> list[str]:
    response = index.list(namespace=namespace)
    ids: list[str] = []
    pages = [response] if isinstance(response, dict) else response
    for page in pages:
        ids.extend(_iter_vector_ids(page))
    return list(dict.fromkeys(ids))


def _fetch_brands(index, namespace: str) -> list[dict[str, Any]]:
    ids = _all_vector_ids(index, namespace)
    brands: list[dict[str, Any]] = []
    for start in range(0, len(ids), 100):
        fetched = index.fetch(ids=ids[start : start + 100], namespace=namespace)
        vectors = fetched.get("vectors", {}) if isinstance(fetched, dict) else getattr(fetched, "vectors", {})
        if hasattr(vectors, "items"):
            records = vectors.items()
        else:
            records = ((item.id, item) for item in vectors or [])
        for vector_id, vector in records:
            metadata = vector.get("metadata", {}) if isinstance(vector, dict) else getattr(vector, "metadata", {})
            if metadata.get("doc_type") != "brand":
                continue
            brands.append({
                "id": str(vector_id),
                "brand_name": str(metadata.get("brand_name", "")),
                "website": str(metadata.get("website", "")),
                "city": str(metadata.get("city", "")),
                "scraped_at": metadata.get("scraped_at", ""),
            })
    return brands


def _extract_products(website: str, settings) -> list[ProductItem]:
    if not settings.firecrawl_api_key:
        raise RuntimeError("FIRECRAWL_API_KEY is required for product enrichment.")
    try:
        from firecrawl import Firecrawl
    except ModuleNotFoundError as exc:
        raise RuntimeError("Firecrawl SDK is not installed.") from exc

    client = Firecrawl(api_key=settings.firecrawl_api_key)
    schema = ProductList.model_json_schema()
    prompt = (
        "Extract every clothing, accessory, or fashion product visible on this website. "
        "Return only products with a valid canonical product URL and product name. "
        "Capture the visible numeric price and currency when available, plus a concise "
        "description and product image URL."
    )
    result = client.scrape(
        website,
        formats=[{"type": "json", "schema": schema, "prompt": prompt}],
    )
    payload = as_dict(result)
    data = as_dict(payload.get("data", payload))
    structured = data.get("json", data.get("structuredData", data))
    if isinstance(structured, str):
        structured = json.loads(structured)
    parsed = ProductList.model_validate(structured or {})

    normalized: list[ProductItem] = []
    for product in parsed.products:
        product.product_name = product.product_name.strip()
        product.product_url = https_url(product.product_url, website)
        product.image_url = https_url(product.image_url, website)
        if product.product_name and product.product_url:
            normalized.append(product)
    return normalized


def enrich_products(force: bool = False, delay_seconds: float = 1.0) -> dict[str, Any]:
    settings = get_settings()
    if not settings.pinecone_api_key:
        raise RuntimeError("PINECONE_API_KEY is required for product enrichment.")
    if not settings.has_gemini:
        raise RuntimeError("GEMINI_API_KEY is required for product enrichment.")

    pinecone = PineconeStore(settings)
    if not pinecone.enabled:
        raise RuntimeError(f"Pinecone is unavailable: {pinecone.status}")
    namespace = settings.pinecone_namespace or ""
    index = pinecone.index
    brands = _fetch_brands(index, namespace)
    embedder = Embeddings(settings)
    cutoff = datetime.now(timezone.utc) - timedelta(days=14)
    today = datetime.now(timezone.utc).date().isoformat()
    summary = {"brands_found": len(brands), "brands_skipped": 0, "brands_scraped": 0, "products_upserted": 0, "errors": []}

    for brand in brands:
        website = https_url(brand["website"])
        fresh = _scraped_at(brand.get("scraped_at"))
        if not website or (not force and fresh and fresh >= cutoff):
            summary["brands_skipped"] += 1
            continue
        try:
            products = _extract_products(website, settings)
            texts = [
                embedding_text(CatalogItem(
                    id="", doc_type="product", brand_name=brand["brand_name"], website=website,
                    city=brand["city"], postal_code="", country_code="DE",
                    description=product.description, categories="", product_name=product.product_name,
                ))
                for product in products
            ]
            vectors = embedder.embed(texts) if texts else []
            records = []
            for product, vector in zip(products, vectors):
                product_hash = hashlib.sha256(f"{product.product_url}|{product.product_name}".encode()).hexdigest()[:16]
                product_id = f"prod::{slugify(brand['brand_name'])}::{product_hash}"
                records.append({
                    "id": product_id,
                    "values": vector.tolist(),
                    "metadata": {
                        "doc_type": "product", "brand_name": brand["brand_name"], "city": brand["city"],
                        "website": website, "product_name": product.product_name, "description": product.description,
                        **({"price": product.price} if product.price else {}),
                        "currency": product.currency or "EUR", "product_url": product.product_url,
                        "image_url": product.image_url, "scraped_at": today,
                    },
                })
            if records:
                index.upsert(vectors=records, namespace=namespace)
            index.update(id=brand["id"], namespace=namespace, set_metadata={"scraped_at": today, "product_count": len(products)})
            summary["brands_scraped"] += 1
            summary["products_upserted"] += len(records)
        except Exception as exc:  # one broken site must not stop the batch
            log.warning("Product enrichment failed for %s: %s", brand["brand_name"], exc)
            summary["errors"].append({"brand": brand["brand_name"], "error": str(exc)})
        if delay_seconds > 0:
            time.sleep(delay_seconds)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Scrape and embed products for Pinecone brand vectors.")
    parser.add_argument("--force", action="store_true", help="Re-scrape brands regardless of scraped_at.")
    parser.add_argument("--delay", type=float, default=1.0, help="Seconds between Firecrawl requests.")
    args = parser.parse_args()
    print(json.dumps(enrich_products(force=args.force, delay_seconds=args.delay), indent=2))


if __name__ == "__main__":
    main()
