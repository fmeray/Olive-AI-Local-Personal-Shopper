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
