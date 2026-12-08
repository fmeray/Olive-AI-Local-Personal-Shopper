"""Domain records shared across retrieval, the agent and persistence."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class CatalogItem:
    id: str
    doc_type: str
    brand_name: str
    website: str
    city: str
    postal_code: str
    country_code: str
    description: str
    categories: str
    price_range: str = ""
    product_name: str = ""
    price_eur: float | None = None
    product_url: str = ""
    image_url: str = ""
    og_image: str = ""
    logo_url: str = ""
    latitude: float | None = None
    longitude: float | None = None
    score: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def to_record(self) -> dict[str, Any]:
        """Fields exposed to the LLM as grounded catalogue context."""
        return {field: getattr(self, field) for field in _RECORD_FIELDS}


_RECORD_FIELDS = (
    "id", "brand_name", "product_name", "city", "categories", "description", "website",
    "product_url", "price_eur", "price_range", "image_url", "og_image", "logo_url",
)


@dataclass
class Candidate:
    id: str
    name: str
    website: str
    city: str = ""
    country_code: str = "DE"
    category: str = ""
    contact: str = ""
    submitted_by: str = "customer"
    status: str = "new"
    reviewer_notes: str = ""
