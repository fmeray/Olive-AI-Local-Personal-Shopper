"""Process-wide state for the web app: catalogue, search index, agent, database.

Loaded once at startup (see ``create_app``). Everything here is read-only after
loading, except the agent, which keeps its own per-thread state.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ..catalog import load_runtime_catalog
from ..config import Settings, get_settings
from ..db import LocalDB
from ..embeddings import Embeddings
from ..models import CatalogItem
from ..pinecone_store import PineconeStore
from ..utils import get_logger, slugify
from ..vector_store import LocalVectorStore

log = get_logger(__name__)

PRICE_TIERS = ("budget", "mid", "premium", "luxury")


@dataclass
class Runtime:
    settings: Settings
    db: LocalDB
    store: LocalVectorStore
    agent: Any  # ShopperAgent; Any so tests can pass a fake
    pinecone: PineconeStore | None = None
    brands: list[CatalogItem] = field(default_factory=list)
    brands_by_slug: dict[str, CatalogItem] = field(default_factory=dict)
    slug_by_brand: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.index_brands([item for item in self.store.items if item.doc_type == "brand"])

    def index_brands(self, brands: list[CatalogItem]) -> None:
        self.brands = sorted(brands, key=lambda item: item.brand_name.casefold())
        self.brands_by_slug, self.slug_by_brand = {}, {}
        for brand in self.brands:
            slug = base = slugify(brand.brand_name)
            counter = 2
            while slug in self.brands_by_slug:
                slug, counter = f"{base}-{counter}", counter + 1
            self.brands_by_slug[slug] = brand
            self.slug_by_brand[brand.brand_name.casefold()] = slug

    # -- directory ---------------------------------------------------------

    def filter_brands(self, q: str = "", product_type: str = "", style: str = "", gender: str = "",
                      tier: str = "") -> list[CatalogItem]:
        terms = [term for term in re.split(r"\s+", q.casefold().strip()) if term]
        results = []
        for brand in self.brands:
            if product_type and product_type not in brand.product_types:
                continue
            if style and style not in brand.style_tags:
                continue
            if gender and brand.gender and gender not in brand.gender and "unisex" not in brand.gender:
                continue
            if gender and not brand.gender:
                continue
            if tier and brand.price_tier != tier:
                continue
            if terms:
                haystack = " ".join([brand.brand_name, brand.description, " ".join(brand.style_tags),
                                     " ".join(brand.product_types), " ".join(brand.materials)]).casefold()
                if not all(term in haystack for term in terms):
                    continue
            results.append(brand)
        # Profiled brands first: they carry the facts shoppers filter on.
        return sorted(results, key=lambda b: (not b.profile_status, b.brand_name.casefold()))

    def facets(self) -> dict[str, list[tuple[str, int]]]:
        profiled = [brand for brand in self.brands if brand.profile_status]
        types = Counter(t for brand in profiled for t in brand.product_types)
        styles = Counter(s for brand in profiled for s in brand.style_tags)
        return {
            "product_types": sorted(types.items()),
            "styles": [(style, count) for style, count in styles.most_common(24) if count >= 2],
            "tiers": [(tier, sum(1 for b in profiled if b.price_tier == tier)) for tier in PRICE_TIERS],
        }

    def similar_brands(self, brand: CatalogItem, k: int = 4) -> list[CatalogItem]:
        """Nearest brands by embedding, from the already-loaded index (no API call)."""
        positions = {item.id: index for index, item in enumerate(self.store.items)}
        if brand.id not in positions or not len(self.store.vectors):
            return []
        brand_rows = [index for index, item in enumerate(self.store.items)
                      if item.doc_type == "brand" and item.id != brand.id]
        if not brand_rows:
            return []
        scores = self.store.vectors[brand_rows] @ self.store.vectors[positions[brand.id]]
        best = np.argsort(scores)[::-1][:k]
        return [self.store.items[brand_rows[int(i)]] for i in best]

    def map_points(self) -> list[dict[str, Any]]:
        points = []
        for slug, brand in self.brands_by_slug.items():
            if brand.latitude is None or brand.longitude is None:
                continue
            points.append({
                "name": brand.brand_name, "slug": slug, "lat": brand.latitude, "lng": brand.longitude,
                "address": brand.store_address, "types": brand.product_types[:4],
                "exact": bool(brand.store_address),
            })
        return points

    # -- cards -------------------------------------------------------------

    def card(self, item: CatalogItem) -> dict[str, Any]:
        """JSON-safe recommendation card for the chat lookbook."""
        brand_slug = self.slug_by_brand.get(item.brand_name.casefold(), "")
        is_product = item.doc_type == "product"
        price = f"€{item.price_eur:,.2f}" if item.price_eur else item.price_range
        return {
            "kind": "product" if is_product else "brand",
            "title": item.product_name if is_product and item.product_name else item.brand_name,
            "brand": item.brand_name,
            "brand_url": f"/brands/{brand_slug}" if brand_slug else "",
            "description": _shorten(item.description, 160),
            "price": price or "",
            "tags": (item.style_tags[:3] if item.style_tags else []),
            "types": [t.replace("_", " ") for t in item.product_types[:3]],
            "shop_url": item.product_url or item.website,
            "image_url": item.image_url or item.og_image,
            "logo_url": item.logo_url,
        }


def _shorten(text: str, limit: int) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def load_runtime(settings: Settings | None = None) -> Runtime:
    """Build the production runtime: catalogue + index + Pinecone + agent."""
    from ..agent import ShopperAgent

    settings = settings or get_settings()
    if not settings.has_gemini:
        raise RuntimeError("GEMINI_API_KEY is not configured.")
    store = LocalVectorStore(settings.index_file, Embeddings(settings))
    store.load_or_build(load_runtime_catalog(settings))
    pinecone = PineconeStore(settings)
    db = LocalDB(settings.db_file)
    purged = db.purge_chat_logs(settings.chat_log_retention_days)
    if purged:
        log.info("Purged %d chat logs older than %d days", purged, settings.chat_log_retention_days)
    agent = ShopperAgent(settings, store, db, pinecone)
    runtime = Runtime(settings=settings, db=db, store=store, agent=agent, pinecone=pinecone)
    log.info("Olive web runtime ready: %d brands, Pinecone %s", len(runtime.brands), pinecone.status)
    return runtime
