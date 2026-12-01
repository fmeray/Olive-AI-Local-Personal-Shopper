"""Tavily discovery plus Firecrawl evidence scraping for the reviewer queue."""


def discover_candidates(query: str, settings, existing_domains: set[str] | None = None) -> list[dict]:
    if not settings.tavily_api_key:
        return []
    from tavily import TavilyClient

    existing_domains = existing_domains or set()
    response = TavilyClient(api_key=settings.tavily_api_key).search(query=query, max_results=10)
    firecrawl = None
    if settings.firecrawl_api_key:
        from firecrawl import Firecrawl
        firecrawl = Firecrawl(api_key=settings.firecrawl_api_key)
    candidates = []
    for result in response.get("results", []):
        url = result.get("url", "")
        domain = url.split("/")[2].lower() if "://" in url else url.lower()
        if domain and domain not in existing_domains:
            candidate = {"name": result.get("title", domain), "website": url, "evidence_url": url, "source": "tavily"}
            if firecrawl:
                try:
                    page = firecrawl.scrape(url, formats=["markdown"])
                    markdown = page.get("markdown", "") if isinstance(page, dict) else getattr(page, "markdown", "")
                    candidate["scraped_evidence"] = markdown[:4000]
                    candidate["source"] = "tavily+firecrawl"
                except Exception as exc:
                    candidate["scrape_error"] = str(exc)
            candidates.append(candidate)
    return candidates
