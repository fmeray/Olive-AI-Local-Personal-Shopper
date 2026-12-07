import hashlib
import json
import re
from pathlib import Path

import pandas as pd

from .models import CatalogItem


def _first(row, *names) -> str:
    for name in names:
        value = row.get(name, "")
        if pd.notna(value) and str(value).strip() and str(value).lower() not in {"nan", "none"}:
            return str(value).strip()
    return ""


def load_catalog(path: Path) -> list[CatalogItem]:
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
    ingest_path = path.with_name("olive_ingest.json")
    if ingest_path.exists():
        try:
            payload = json.loads(ingest_path.read_text(encoding="utf-8"))
            brands_by_name = {item.brand_name: item for item in items}
            for product in payload.get("products", []):
                brand = brands_by_name.get(product.get("brand_name", ""))
                if not brand or not product.get("product_name"):
                    continue
                items.append(CatalogItem(
                    id=hashlib.sha1(f"product:{brand.brand_name}:{product.get('product_url', '')}:{product['product_name']}".encode()).hexdigest()[:16],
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
            pass
    return items


def extract_filters(query: str) -> dict:
    city = ""
    known_cities = ["Berlin", "Hamburg", "München", "Munich", "Köln", "Cologne", "Frankfurt", "Leipzig", "Düsseldorf", "Stuttgart"]
    for candidate in known_cities:
        if candidate.lower() in query.lower():
            city = candidate
            break
    price = None
    match = re.search(r"(?:€\s*([0-9][0-9.,]*)|(?:under|unter|budget(?: of)?)\s*(?:€\s*)?([0-9][0-9.,]*))", query.lower())
    if match:
        try:
            raw = next(group for group in match.groups() if group)
            price = float(raw.replace(".", "").replace(",", "."))
        except ValueError:
            pass
    return {"city": city, "max_price": price}
