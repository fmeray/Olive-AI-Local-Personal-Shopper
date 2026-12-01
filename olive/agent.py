from typing import TypedDict

from .firecrawl_service import FirecrawlService


class ShopperState(TypedDict, total=False):
    query: str
    visual: str
    context: str
    answer: str


class ShopperAgent:
    def __init__(self, settings, store, vision, db):
        self.settings = settings
        self.store = store
        self.vision = vision
        self.db = db
        self.firecrawl = FirecrawlService(settings)
        self.client = None
        if settings.has_openai:
            from openai import OpenAI
            kwargs = {"api_key": settings.openai_api_key}
            if settings.openai_base_url:
                kwargs["base_url"] = settings.openai_base_url
            self.client = OpenAI(**kwargs)
        self.graph = self._build_graph()

    def answer(self, query: str, image_bytes: bytes | None = None, image_type: str = "image/jpeg"):
        tools = []
        visual_description = ""
        if image_bytes:
            visual_description = self.vision.describe(image_bytes, image_type)
            tools.append("analyze_uploaded_photo")
        search_query = " ".join(filter(None, [query, visual_description]))
        filters = self._filters(search_query)
        clarification = self._clarification(query, filters, bool(image_bytes))
        if clarification:
            return clarification, [], ["clarification_guardrail"], visual_description
        results = self.store.search(search_query, k=8, filters=filters)
        tools.append("search_catalog")
        if self._should_fetch_live(query, results) and self.firecrawl.enabled:
            live_records = self.firecrawl.scrape_for_rag(results or self.store.items, search_query)
            if live_records:
                self.store.add(live_records)
                tools.append("firecrawl_live_catalogue")
                # The scraped result is now part of the same RAG index.
                results = self.store.search(search_query, k=8, filters=filters)
        if not results and filters:
            results = self.store.search(search_query, k=8)
        if not results:
            return "I couldn’t find an approved local match yet. Try another city, style, category, or budget.", [], tools, visual_description
        if self.client:
            answer = self._graph_answer(query, visual_description, results)
        else:
            answer = self._fallback_answer(query, results)
        return answer, results, tools, visual_description

    def submit_candidate(self, name: str, website: str, city: str, category: str, contact: str, submitted_by: str = "customer"):
        from uuid import uuid4
        from .models import Candidate
        candidate = Candidate(str(uuid4()), name, website, city, "DE", category, contact, submitted_by)
        self.db.add_candidate(candidate)
        return candidate

    @staticmethod
    def _filters(query: str):
        from .catalog import extract_filters
        return extract_filters(query)

    @staticmethod
    def _should_fetch_live(query: str, results) -> bool:
        live_terms = [
            "current", "latest", "new collection", "available", "in stock",
            "shop", "product", "products", "price", "collection", "sale",
            "aktuell", "neu", "kollektion", "verfügbar", "preis", "produkt",
        ]
        return not results or any(term in query.lower() for term in live_terms)

    @staticmethod
    def _clarification(query: str, filters: dict, has_image: bool) -> str:
        lowered = query.lower()
        has_style = any(word in lowered for word in ["style", "streetwear", "minimal", "vintage", "formal", "casual", "sustainable", "elegant", "sport", "outfit", "dress", "jacket", "schmuck"])
        has_occasion = any(word in lowered for word in ["wedding", "work", "office", "party", "summer", "winter", "everyday", "occasion", "hochzeit", "büro", "feier"])
        missing = []
        if not filters.get("city"):
            missing.append("city")
        if not has_style and not has_image:
            missing.append("style")
        if not has_occasion and not has_image:
            missing.append("occasion")
        if not filters.get("max_price"):
            missing.append("budget")
        if len(missing) >= 3 and len(query.split()) < 12:
            first, second = missing[:2]
            return f"To narrow this down, what {first} and {second} should I use?"
        return ""

    def _grounded_llm(self, query, visual, results):
        context = results if isinstance(results, str) else "\n".join(
            f"- source={r.doc_type} | {r.brand_name} | city={r.city} | categories={r.categories} | website={r.website} | product_url={r.product_url} | description={r.description[:500]}"
            for r in results
        )
        response = self.client.responses.create(
            model=self.settings.openai_chat_model,
            instructions=(
                "You are Olive, a sassy, witty, decisive Berlin fashion insider and bilingual local-fashion shopper. "
                "Only recommend brands present in the supplied APPROVED CATALOG. "
                "Never invent prices, products, URLs, cities, or claims. Answer in the user's language. "
                "Never say 'As an AI', 'Based on the provided context', 'Here are some options that might suit your needs', "
                "or 'I would be happy to help you with that'. Be concise, stylish, and decisive."
            ),
            input=f"USER REQUEST:\n{query}\nVISUAL DESCRIPTION:\n{visual}\nAPPROVED CATALOG:\n{context}",
        )
        return response.output_text

    def _build_graph(self):
        try:
            from langgraph.graph import END, START, StateGraph

            graph = StateGraph(ShopperState)
            graph.add_node("grounded_response", lambda state: {"answer": self._grounded_llm(state["query"], state.get("visual", ""), state["context"])})
            graph.add_edge(START, "grounded_response")
            graph.add_edge("grounded_response", END)
            return graph.compile()
        except Exception:
            return None

    def _graph_answer(self, query, visual, results):
        context = "\n".join(
            f"- source={r.doc_type} | {r.brand_name} | city={r.city} | categories={r.categories} | website={r.website} | product_url={r.product_url} | description={r.description[:500]}"
            for r in results
        )
        if self.graph:
            return self.graph.invoke({"query": query, "visual": visual, "context": context})["answer"]
        return self._grounded_llm(query, visual, results)

    @staticmethod
    def _fallback_answer(query, results):
        names = ", ".join(r.brand_name for r in results[:3])
        return f"I found {len(results)} approved local match(es) for your request. Start with {names}. Open the cards for the verified shop links and city details."
