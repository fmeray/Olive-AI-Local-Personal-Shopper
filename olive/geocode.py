from functools import lru_cache

CITY_CENTROIDS = {
    "berlin": (52.5200, 13.4050),
    "hamburg": (53.5511, 9.9937),
    "munich": (48.1351, 11.5820),
    "münchen": (48.1351, 11.5820),
    "cologne": (50.9375, 6.9603),
    "köln": (50.9375, 6.9603),
    "frankfurt": (50.1109, 8.6821),
    "leipzig": (51.3397, 12.3731),
    "düsseldorf": (51.2277, 6.7735),
    "stuttgart": (48.7758, 9.1829),
}


@lru_cache(maxsize=512)
def geocode(postal_code: str, country_code: str = "DE") -> tuple[float | None, float | None]:
    if not postal_code:
        return None, None
    try:
        import pgeocode
        nomi = pgeocode.GeoNames(country_code)
        row = nomi.query_postal_code(str(postal_code))
        lat, lon = row.get("latitude"), row.get("longitude")
        return (float(lat), float(lon)) if lat == lat and lon == lon else (None, None)
    except Exception:
        return None, None


def enrich(items):
    for item in items:
        item.latitude, item.longitude = geocode(item.postal_code, item.country_code or "DE")
        if item.latitude is None or item.longitude is None:
            for city, coordinates in CITY_CENTROIDS.items():
                if city in item.city.lower():
                    item.latitude, item.longitude = coordinates
                    break
    return items
