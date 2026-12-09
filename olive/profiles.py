"""Curated brand profiles: the shopper-facing facts Olive recommends from.

A profile is drafted by Gemini from the brand's own website (scraped with
Firecrawl), stored as a ``draft`` and then approved, edited or rejected by a
reviewer. Usage::

    python -m olive.profiles                 # draft profiles for brands without one
    python -m olive.profiles --limit 5       # try a few first
    python -m olive.profiles --brand "Dawn Denim" --force
    python -m olive.profiles --publish       # push profiles to the index + Pinecone
"""

from __future__ import annotations

import argparse
import json
import re
import time
from typing import Literal

from pydantic import BaseModel, Field

from .config import get_settings
from .utils import get_logger, https_url

log = get_logger(__name__)

# Controlled vocabularies keep filters reliable (free text would not be).
ProductType = Literal[
    "dresses", "tops", "shirts", "knitwear", "hoodies_sweatshirts", "trousers", "jeans", "skirts",
    "jackets", "coats", "suits_tailoring", "shoes", "bags", "accessories", "jewelry", "swimwear",
    "lingerie", "sportswear", "kidswear", "home",
]
PRODUCT_TYPES: tuple[str, ...] = ProductType.__args__
Gender = Literal["womenswear", "menswear", "unisex"]
PriceTier = Literal["budget", "mid", "premium", "luxury"]
PRICE_TIER_HELP = "budget: typical item < €50, mid: €50-150, premium: €150-400, luxury: > €400"
PROFILE_STATUSES = ("draft", "approved", "rejected")


class BrandProfile(BaseModel):
    """What a stylist needs to know about a brand. Empty means unknown."""

    summary: str = Field("", description="2-3 sentences for shoppers: what they make, the look, who it is for.")
    product_types: list[ProductType] = Field(default_factory=list, description="Product categories the brand sells.")
    gender: list[Gender] = Field(default_factory=list)
    style_tags: list[str] = Field(
        default_factory=list,
        description="3-8 lowercase style words, e.g. minimal, streetwear, avant-garde, tailored, romantic, sporty.",
    )
    price_tier: PriceTier | None = Field(None, description=PRICE_TIER_HELP)
    price_min_eur: float | None = Field(None, description="Lowest visible product price in EUR.")
    price_max_eur: float | None = Field(None, description="Highest visible product price in EUR.")
    materials: list[str] = Field(default_factory=list, description="Notable materials, e.g. organic cotton, linen.")
    sustainability: str = Field("", description="Concrete sustainability claims stated by the brand, else empty.")
    store_address: str = Field("", description="Physical store address in Berlin if stated, else empty.")
    shop_url: str = Field("", description="Online shop URL if different from the homepage.")
    sells_fashion: bool = Field(True, description="False if the site is not a fashion/accessories brand.")


_EXTRACTION_PROMPT = """You build a shopping profile for the fashion brand "{brand}" ({city}).
Use ONLY facts visible in the website content below. Leave a field empty (or null) when the
content does not state it; never guess prices, addresses or claims. Prices must be in EUR.

Website content:
{content}
"""


def draft_profile(brand_name: str, city: str, website: str, settings, scraper, client) -> BrandProfile:
    """Scrape ``website`` and ask Gemini for a structured profile."""
    from google.genai import types

    markdown = _with_retries(lambda: scraper.scrape_markdown(website), "Firecrawl")
    if not markdown.strip():
        raise RuntimeError("website returned no readable content")
    prompt = _EXTRACTION_PROMPT.format(brand=brand_name, city=city or "Germany", content=markdown[:15000])
    config = types.GenerateContentConfig(response_mime_type="application/json", response_schema=BrandProfile)
    response = _with_retries(
        lambda: client.models.generate_content(model=settings.gemini_extraction_model, contents=prompt, config=config),
        "Gemini",
    )
    profile = response.parsed if isinstance(response.parsed, BrandProfile) else BrandProfile.model_validate_json(response.text)
    return clean_profile(profile, website)


_TRANSIENT = re.compile(r"rate limit|429|503|unavailable|overloaded|timed? ?out", re.I)
# Errors that will not go away by waiting: dead domains, bad certificates, blocked sites.
_PERMANENT = re.compile(r"dns|certificate|ssl|tls|all scraping engines failed|404|not found", re.I)


def _with_retries(call, service: str, attempts: int = 5):
    """Retry rate limits and temporary outages, honouring a server-given delay."""
    for attempt in range(attempts):
        try:
            return call()
        except Exception as exc:
            message = str(exc)
            if attempt == attempts - 1 or _PERMANENT.search(message) or not _TRANSIENT.search(message):
                raise
            match = re.search(r"retry in ([0-9.]+)s", message)
            wait = int(float(match.group(1))) + 2 if match else 30 * (attempt + 1)
            log.warning("%s temporarily unavailable (%s); retrying in %ss", service, message[:80], wait)
            time.sleep(wait)


def clean_profile(profile: BrandProfile, website: str = "") -> BrandProfile:
    profile.style_tags = sorted({tag.strip().lower() for tag in profile.style_tags if tag.strip()})[:8]
    profile.shop_url = https_url(profile.shop_url, website)
    if profile.price_min_eur is not None and profile.price_min_eur <= 0:
        profile.price_min_eur = None
    if profile.price_max_eur is not None and profile.price_max_eur <= 0:
        profile.price_max_eur = None
    return profile


def build_profiles(force: bool = False, limit: int | None = None, brand: str | None = None,
                   delay_seconds: float = 1.0) -> dict:
    from google import genai

    from .catalog import load_catalog
    from .db import LocalDB
    from .firecrawl_service import FirecrawlService

    settings = get_settings()
    if not settings.has_gemini:
        raise RuntimeError("GEMINI_API_KEY is required to draft brand profiles.")
    scraper = FirecrawlService(settings)
    if not scraper.enabled:
        raise RuntimeError("FIRECRAWL_API_KEY is required to draft brand profiles.")
    client = genai.Client(api_key=settings.gemini_api_key)
    db = LocalDB(settings.db_file)
    existing = db.list_profiles()

    brands = [item for item in load_catalog(settings.dataset_file) if item.doc_type == "brand"]
    if brand:
        brands = [item for item in brands if item.brand_name.casefold() == brand.casefold()]
    todo = [item for item in brands if item.website and (force or item.id not in existing)]
    if limit:
        todo = todo[:limit]

    summary = {"brands": len(brands), "drafted": 0, "not_fashion": 0, "errors": []}
    for position, item in enumerate(todo, 1):
        try:
            profile = draft_profile(item.brand_name, item.city, item.website, settings, scraper, client)
            # Never overwrite a reviewer's decision with a fresh draft.
            status = existing.get(item.id, {}).get("status", "draft") if not force else "draft"
            db.save_profile(item.id, item.brand_name, profile.model_dump(), status=status, source_url=item.website)
            summary["drafted"] += 1
            summary["not_fashion"] += int(not profile.sells_fashion)
            log.info("[%d/%d] %s: %s", position, len(todo), item.brand_name, ", ".join(profile.product_types) or "-")
        except Exception as exc:  # one broken site must not stop the batch
            log.warning("[%d/%d] %s failed: %s", position, len(todo), item.brand_name, exc)
            summary["errors"].append({"brand": item.brand_name, "error": str(exc)[:300]})
        if delay_seconds:
            time.sleep(delay_seconds)
    return summary


def publish_brands() -> dict:
    """Push brands with their current profiles to Pinecone.

    Reuses the local index vectors (same embedding text), so this costs no extra
    embedding quota when the local index is current. Brands curated out of the
    catalogue are deleted from Pinecone.
    """
    from .catalog import load_catalog, load_runtime_catalog
    from .embeddings import Embeddings
    from .pinecone_store import PineconeStore
    from .vector_store import LocalVectorStore

    settings = get_settings()
    pinecone = PineconeStore(settings)
    if not pinecone.enabled:
        raise RuntimeError(f"Pinecone is unavailable: {pinecone.status}")
    items = load_runtime_catalog(settings)
    store = LocalVectorStore(settings.index_file, Embeddings(settings))
    store.load_or_build(items)
    brand_rows = [(item, vector) for item, vector in zip(store.items, store.vectors) if item.doc_type == "brand"]
    upserted = pinecone.upsert([item for item, _ in brand_rows], [vector for _, vector in brand_rows])

    kept = {item.id for item, _ in brand_rows}
    removed = [item.id for item in load_catalog(settings.dataset_file) if item.doc_type == "brand" and item.id not in kept]
    if removed:
        pinecone.index.delete(ids=removed, namespace=settings.pinecone_namespace or "")
    return {"brands_upserted": upserted, "brands_removed": len(removed),
            "with_profile": sum(1 for item, _ in brand_rows if item.profile_status)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Draft brand profiles from brand websites with Gemini.")
    parser.add_argument("--force", action="store_true", help="Re-draft brands that already have a profile.")
    parser.add_argument("--limit", type=int, help="Only process this many brands.")
    parser.add_argument("--brand", help="Only process this brand (exact name).")
    parser.add_argument("--delay", type=float, default=3.0, help="Seconds between brands (Firecrawl rate limit).")
    parser.add_argument("--publish", action="store_true",
                        help="Don't draft; push current profiles to the local index and Pinecone.")
    args = parser.parse_args()
    result = publish_brands() if args.publish else build_profiles(force=args.force, limit=args.limit, brand=args.brand,
                                                                   delay_seconds=args.delay)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
