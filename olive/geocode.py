from functools import lru_cache

from .utils import get_logger

logger = get_logger(__name__)

@lru_cache(maxsize=16)
def _postcode_index(country_code: str):
    import pgeocode
    return pgeocode.Nominatim(country_code)


@lru_cache(maxsize=512)
def geocode(postal_code: str, country_code: str = "DE") -> tuple[float | None, float | None]:
    if not postal_code:
        return None, None
    try:
        row = _postcode_index(country_code.lower()).query_postal_code(str(postal_code))
        lat, lon = row.get("latitude"), row.get("longitude")
        return (float(lat), float(lon)) if lat == lat and lon == lon else (None, None)
    except Exception as exc:
        logger.warning("Postcode lookup failed for %s: %s", postal_code, exc)
        return None, None


def enrich(items):
    """Attach postcode-area coordinates. Brands without a postcode stay off the map."""
    for item in items:
        item.latitude, item.longitude = geocode(item.postal_code, item.country_code or "DE")
    return items
