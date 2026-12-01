"""Optional brand discovery helper for the reviewer queue."""


def discover_candidates(query: str, settings, existing_domains: set[str] | None = None) -> list[dict]:
    if not settings.tavily_api_key:
        return []
    from tavily import TavilyClient

    existing_domains = existing_domains or set()
    response = TavilyClient(api_key=settings.tavily_api_key).search(query=query, max_results=10)
    candidates = []
    for result in response.get("results", []):
        url = result.get("url", "")
        domain = url.split("/")[2].lower() if "://" in url else url.lower()
        if domain and domain not in existing_domains:
            candidates.append({"name": result.get("title", domain), "website": url, "evidence_url": url})
    return candidates
