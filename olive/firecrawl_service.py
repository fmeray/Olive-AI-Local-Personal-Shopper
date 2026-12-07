import hashlib
import json
from urllib.request import Request, urlopen

from .models import CatalogItem


class FirecrawlService:
    """Agent-invoked live enrichment that turns scraped pages into RAG records."""

    def __init__(self, settings):
        self.api_key = settings.firecrawl_api_key
        self.client = None
        if self.api_key:
            try:
                from firecrawl import Firecrawl
                self.client = Firecrawl(api_key=self.api_key)
            except ModuleNotFoundError:
                # The REST fallback keeps the app usable when the SDK was not
                # installed in an existing environment.
                self.client = None

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def scrape_markdown(self, url: str) -> str:
        if self.client:
            page = self.client.scrape(url, formats=["markdown"])
            return page.get("markdown", "") if isinstance(page, dict) else getattr(page, "markdown", "")
        if not self.api_key:
            return ""
        payload = json.dumps({"url": url, "formats": ["markdown"]}).encode("utf-8")
        request = Request(
            "https://api.firecrawl.dev/v2/scrape",
            data=payload,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urlopen(request, timeout=60) as response:
            body = json.loads(response.read().decode("utf-8"))
        data = body.get("data", body)
        return data.get("markdown", "") if isinstance(data, dict) else ""

    def scrape_for_rag(self, brands, query: str, limit: int = 3) -> list[CatalogItem]:
        if not self.client:
            return []
        records = []
        for brand in brands[:limit]:
            if not brand.website:
                continue
            try:
                markdown = self.scrape_markdown(brand.website)
                if not markdown:
                    continue
                content = markdown[:12000]
                record_id = hashlib.sha1(f"firecrawl:{brand.website}:{query}".encode()).hexdigest()[:16]
                records.append(CatalogItem(
                    id=record_id,
                    doc_type="web_product_evidence",
                    brand_name=brand.brand_name,
                    website=brand.website,
                    city=brand.city,
                    postal_code=brand.postal_code,
                    country_code=brand.country_code,
                    description=content,
                    categories=brand.categories,
                    product_name=f"Live catalogue from {brand.brand_name}",
                    product_url=brand.website,
                    logo_url=brand.logo_url,
                ))
            except Exception:
                # A blocked or rate-limited website should not break the shopper turn.
                continue
        return records
