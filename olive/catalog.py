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


def embedding_text(item: CatalogItem) -> str:
    """The text embedded for any catalogue item (local index and Pinecone alike):
    curated profile facts first, raw source categories last."""
    return " ".join(filter(None, [
        item.brand_name, item.product_name, item.city, item.description,
        " ".join(item.product_types).replace("_", " "), " ".join(item.style_tags),
        " ".join(item.gender), " ".join(item.materials), item.sustainability, item.categories,
    ]))


def load_runtime_catalog(settings) -> list[CatalogItem]:
    """CSV brands + ingested products, with curated brand profiles applied."""
    from .db import LocalDB
    from .geocode import enrich

    items = enrich(load_catalog(settings.dataset_file))
    return apply_profiles(items, LocalDB(settings.db_file).list_profiles())


def price_label(tier: str, low: float | None, high: float | None) -> str:
    """Human price hint for a brand, e.g. '€150–400 · premium'."""
    if low and high and high > low:
        amount = f"€{low:,.0f}–{high:,.0f}"
    elif low:
        amount = f"from €{low:,.0f}"
    else:
        amount = ""
    return " · ".join(part for part in (amount, tier) if part)


def apply_profiles(items: list[CatalogItem], profiles: dict[str, dict]) -> list[CatalogItem]:
    """Merge reviewed/drafted brand profiles into catalogue brands.

    Rejected brands are removed. Brands whose own website says they do not sell
    fashion are removed unless a reviewer approved them anyway. Products inherit
    nothing here; they carry their own facts.
    """
    kept = []
    for item in items:
        entry = profiles.get(item.id) if item.doc_type == "brand" else None
        if not entry:
            kept.append(item)
            continue
        status, profile = entry["status"], entry["profile"]
        if status == "rejected" or (status != "approved" and profile.get("sells_fashion") is False):
            continue
        item.profile_status = status
        item.description = profile.get("summary") or item.description
        item.product_types = list(profile.get("product_types") or [])
        item.gender = list(profile.get("gender") or [])
        item.style_tags = list(profile.get("style_tags") or [])
        item.materials = list(profile.get("materials") or [])
        item.price_tier = profile.get("price_tier") or ""
        item.price_min_eur = profile.get("price_min_eur")
        item.price_max_eur = profile.get("price_max_eur")
        item.sustainability = profile.get("sustainability") or ""
        item.store_address = profile.get("store_address") or ""
        item.product_url = profile.get("shop_url") or item.product_url
        item.price_range = price_label(item.price_tier, item.price_min_eur, item.price_max_eur)
        kept.append(item)
    removed = {item.brand_name for item in items if item.doc_type == "brand"} - {
        item.brand_name for item in kept if item.doc_type == "brand"}
    # Drop products of removed brands as well.
    return [item for item in kept if item.brand_name not in removed or item.doc_type == "brand"]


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
            # REVENUE_RANGE_ORG is company revenue, not a product price, so it
            # is deliberately not used; prices come from brand profiles.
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
