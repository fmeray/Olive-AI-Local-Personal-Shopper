"""Thin Firecrawl wrapper with a REST fallback when the SDK is unavailable."""

from __future__ import annotations

import json
from urllib.request import Request, urlopen

FIRECRAWL_SCRAPE_URL = "https://api.firecrawl.dev/v2/scrape"


class FirecrawlService:
    def __init__(self, settings):
        self.api_key = settings.firecrawl_api_key
        self.client = None
        if self.api_key:
            try:
                from firecrawl import Firecrawl

                self.client = Firecrawl(api_key=self.api_key)
            except ModuleNotFoundError:
                self.client = None

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def scrape_markdown(self, url: str, timeout: int = 60) -> str:
        if not self.api_key:
            return ""
        if self.client:
            page = self.client.scrape(url, formats=["markdown"])
            return page.get("markdown", "") if isinstance(page, dict) else getattr(page, "markdown", "") or ""
        request = Request(
            FIRECRAWL_SCRAPE_URL,
            data=json.dumps({"url": url, "formats": ["markdown"]}).encode("utf-8"),
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
        data = body.get("data", body)
        return data.get("markdown", "") if isinstance(data, dict) else ""
