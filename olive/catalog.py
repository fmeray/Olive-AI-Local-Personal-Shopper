"""Load the approved brand CSV plus any ingested products into catalogue records."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd

from .models import CatalogItem
from .utils import get_logger

log = get_logger(__name__)

INGEST_EXPORT_NAME = "olive_ingest.json"


def product_id(brand_name: str, product_url: str, product_name: str) -> str:
    return hashlib.sha1(f"product:{brand_name}:{product_url}:{product_name}".encode()).hexdigest()[:16]


def _first(row, *names) -> str:
    for name in names:
        value = row.get(name, "")
        if pd.notna(value) and str(value).strip() and str(value).lower() not in {"nan", "none"}:
            return str(value).strip()
    return ""


def brand_text(brand_name: str, city: str, categories: str, description: str) -> str:
    """Text embedded for a brand vector in Pinecone."""
    return " ".join(filter(None, [brand_name, city, categories, description]))


def product_text(product_name: str, description: str, brand_name: str, city: str) -> str:
    """Text embedded for a product vector in Pinecone."""
    return " ".join(filter(None, [product_name, description, brand_name, city]))


def load_catalog(path: Path) -> list[CatalogItem]:
    if not path.exists():
        raise FileNotFoundError(
            f"Catalogue CSV not found at {path}. Set DATASET_PATH or mount the data directory."
        )
    frame = pd.read_csv(path, dtype=str).fillna("")
    items: list[CatalogItem] = []
    for _, row in frame.iterrows():
        brand = _first(row, "COMPANY_NAME_ORG")
        if not brand:
            continue
        website = _first(row, "WEBSITE_ORG", "DOMAIN_ORG")
        if website and not website.startswith("http"):
            website = "https://" + website
        city = _first(row, "CITY_ORG", "HEADQUARTERS_CITY_ORG")
        postal = _first(row, "POSTCODE_ORG")
        description = _first(row, "ABOUT_US_ORG")
        categories = _first(row, "SPECIALTIES_ORG", "INDUSTRY_LINKEDIN_ORG")
        item_id = hashlib.sha1(f"brand:{brand}:{website}".encode()).hexdigest()[:16]
        items.append(CatalogItem(
            id=item_id, doc_type="brand", brand_name=brand, website=website,
            city=city, postal_code=postal, country_code=_first(row, "COUNTRY_CODE_ORG") or "DE",
            description=description, categories=categories,
            logo_url=_first(row, "LOGO_URL_ORG"),
            price_range=_first(row, "REVENUE_RANGE_ORG"),
        ))

    # Ingested Firecrawl products are kept beside the seed CSV so the same
    # local retrieval path can recommend actual pieces, not only brands.
    ingest_path = path.with_name(INGEST_EXPORT_NAME)
    if ingest_path.exists():
        try:
            payload = json.loads(ingest_path.read_text(encoding="utf-8"))
            brands_by_name = {item.brand_name: item for item in items}
            for product in payload.get("products", []):
                brand = brands_by_name.get(product.get("brand_name", ""))
                if not brand or not product.get("product_name"):
                    continue
                items.append(CatalogItem(
                    id=product_id(brand.brand_name, product.get("product_url", ""), product["product_name"]),
                    doc_type="product",
                    brand_name=brand.brand_name,
                    website=brand.website,
                    city=brand.city,
                    postal_code=brand.postal_code,
                    country_code=brand.country_code,
                    description=product.get("style_description", ""),
                    categories=brand.categories,
                    product_name=product["product_name"],
                    price_eur=product.get("price"),
                    product_url=product.get("product_url", ""),
                    image_url=product.get("image_url", ""),
                    og_image=product.get("og_image", "") or brand.og_image,
                    logo_url=brand.logo_url,
                ))
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            log.exception("Ignoring unreadable ingest export %s", ingest_path)
    return items
