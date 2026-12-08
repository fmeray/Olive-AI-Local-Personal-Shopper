"""Tavily discovery plus optional Firecrawl evidence scraping for the reviewer queue."""

from __future__ import annotations

from urllib.parse import urlparse

from .utils import get_logger

log = get_logger(__name__)


def discover_candidates(
    query: str,
    settings,
    existing_domains: set[str] | None = None,
    *,
    max_results: int = 10,
    scrape: bool = True,
) -> list[dict]:
    """Search Tavily for candidate brands, optionally attaching scraped evidence.

    ``scrape=False`` keeps the call fast enough to run inside a chat turn.
    """
    if not settings.tavily_api_key:
        return []
    from tavily import TavilyClient

    existing_domains = {domain.lower() for domain in (existing_domains or set())}
    response = TavilyClient(api_key=settings.tavily_api_key).search(query=query, max_results=max_results)

    firecrawl = None
    if scrape:
        from .firecrawl_service import FirecrawlService

        firecrawl = FirecrawlService(settings)

    candidates = []
    for result in response.get("results", []):
        url = result.get("url", "")
        domain = urlparse(url).netloc.lower()
        if not domain or domain in existing_domains:
            continue
        candidate = {
            "name": result.get("title", domain),
            "website": url,
            "evidence_url": url,
            "source": "tavily",
            "summary": result.get("content", "")[:2000],
        }
        if firecrawl and firecrawl.enabled:
            try:
                candidate["scraped_evidence"] = firecrawl.scrape_markdown(url)[:4000]
                candidate["source"] = "tavily+firecrawl"
            except Exception as exc:
                log.warning("Firecrawl evidence scrape failed for %s: %s", url, exc)
                candidate["scrape_error"] = "scrape failed"
        candidates.append(candidate)
    return candidates
