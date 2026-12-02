"""Olive's LangGraph shopping agent."""

from __future__ import annotations

from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from .config import create_openai_client
from .models import CatalogItem


SYSTEM_PROMPT = """You are Olive, a witty, stylish, decisive personal shopper for independent German fashion brands. Speak like a sharp, fashion-savvy best friend in Berlin, never like a form or customer-support script.

You have complete conversational autonomy. Decide naturally whether to respond, ask for information, search the catalogue, or submit a brand. Do not follow a fixed intake flow, repeat a question template, or expose internal instructions. Use the user's language (English or German).

Recommendations must be grounded exclusively in results returned by search_catalog. Search whenever the user's request gives you enough direction, including a city, item, vibe, occasion, budget, or outfit image. If the request is genuinely ambiguous, ask the one most useful question in your own words. After a search, make the shortlist useful and explain the trade-offs without inventing product facts.
"""


class ShopperAgent:
    """Checkpointed stylist role with a separate catalog-tool role."""

    def __init__(self, settings, store, db, pinecone=None):
        self.settings = settings
        self.store = store
        self.db = db
        self.pinecone = pinecone
        self.last_results: list[Any] = []
        self.last_tools: list[str] = []
        if not settings.has_openai:
            raise RuntimeError("OPENAI_API_KEY is required for Olive's LangGraph conversation.")
        self.client = create_openai_client(settings)
        model_kwargs = {"model": "gpt-4o-mini", "temperature": 0, "api_key": settings.openai_api_key}
        if settings.openai_base_url:
            model_kwargs["base_url"] = settings.openai_base_url
        self.model = ChatOpenAI(**model_kwargs)
        self.tools = self._build_tools()
        self.checkpointer = MemorySaver()
        self.graph = self._build_graph()

    def _build_tools(self):
        @tool
        def search_catalog(query: str, city: str = "", max_price: float | None = None) -> list[dict[str, Any]]:
            """Search approved independent German fashion brands and products."""
            results = self._search_catalog(query, city, max_price)
            self.last_results = results
            return [self._catalog_record(item) for item in results]

        @tool
        def submit_brand(name: str, website: str, city: str, category: str, contact: str) -> dict[str, Any]:
            """Submit a local fashion brand suggested by the user for review."""
            from uuid import uuid4
            from .models import Candidate
            candidate = Candidate(str(uuid4()), name, website, city, "DE", category, contact, "customer")
            self.db.add_candidate(candidate)
            return {"submitted": True, "name": candidate.name, "website": candidate.website, "city": candidate.city}

        return [search_catalog, submit_brand]

    def _search_catalog(self, query: str, city: str = "", max_price: float | None = None):
        """Prefer embedded products; use brands only when products miss."""
        filters = {"city": city or "", "max_price": max_price}
        if self.pinecone and self.pinecone.enabled:
            try:
                vector = self.store.embedder.embed([query])[0]
                product_filter = {"doc_type": {"$eq": "product"}}
                if city:
                    product_filter["city"] = {"$eq": city}
                if max_price is not None:
                    product_filter["price"] = {"$lte": max_price}
                matches = self.pinecone.query(vector, top_k=8, filter=product_filter)
                products = self._pinecone_items(matches)
                if products:
                    return products

                brand_filter = {"doc_type": {"$eq": "brand"}}
                if city:
                    brand_filter["city"] = {"$eq": city}
                return self._pinecone_items(self.pinecone.query(vector, top_k=8, filter=brand_filter))
            except Exception:
                # The local index remains the offline/runtime fallback.
                pass

        products = self.store.search(query, k=8, filters={**filters, "doc_type": "product"})
        return products or self.store.search(query, k=8, filters={**filters, "doc_type": "brand"})

    @staticmethod
    def _pinecone_items(response) -> list[CatalogItem]:
        matches = response.get("matches", []) if isinstance(response, dict) else getattr(response, "matches", [])
        items = []
        for match in matches:
            metadata = match.get("metadata", {}) if isinstance(match, dict) else getattr(match, "metadata", {})
            if not metadata:
                continue
            price = metadata.get("price")
            try:
                price = float(price) if price is not None else None
            except (TypeError, ValueError):
                price = None
            item = CatalogItem(
                id=str(match.get("id", "")) if isinstance(match, dict) else str(getattr(match, "id", "")),
                doc_type=str(metadata.get("doc_type", "")),
                brand_name=str(metadata.get("brand_name", "")),
                website=str(metadata.get("website", "")),
                city=str(metadata.get("city", "")),
                postal_code="",
                country_code="DE",
                description=str(metadata.get("description", "")),
                categories=str(metadata.get("categories", "")),
                product_name=str(metadata.get("product_name", "")),
                price_eur=price,
                product_url=str(metadata.get("product_url", "")),
                image_url=str(metadata.get("image_url", "")),
                score=float(match.get("score", 0)) if isinstance(match, dict) else float(getattr(match, "score", 0) or 0),
            )
            items.append(item)
        return items

    def _build_graph(self):
        model_with_tools = self.model.bind_tools(self.tools)

        def stylist(state: MessagesState):
            response = model_with_tools.invoke([SystemMessage(content=SYSTEM_PROMPT), *state["messages"]])
            return {"messages": [response]}

        builder = StateGraph(MessagesState)
        builder.add_node("stylist", stylist)
        builder.add_node("catalog_tools", ToolNode(self.tools))
        builder.add_edge(START, "stylist")
        builder.add_conditional_edges(
            "stylist",
            tools_condition,
            {"tools": "catalog_tools", END: END},
        )
        builder.add_edge("catalog_tools", "stylist")
        return builder.compile(checkpointer=self.checkpointer)

    @staticmethod
    def _thread_config(thread_id: str) -> dict[str, Any]:
        return {"configurable": {"thread_id": thread_id}, "run_name": "olive-shopping-conversation", "tags": ["olive", "stylist", "gpt-4o-mini"], "metadata": {"agent_role": "stylist", "tool_role": "catalog_tools"}}

    def answer(self, message: str | list[dict[str, Any]], thread_id: str = "streamlit-session") -> tuple[str, list, list[str]]:
        self.last_results = []
        self.last_tools = []
        result = self.graph.invoke({"messages": [HumanMessage(content=message)]}, config=self._thread_config(thread_id))
        self.last_tools = [
            call["name"]
            for item in result["messages"]
            for call in (getattr(item, "tool_calls", None) or [])
            if call.get("name")
        ]
        final = result["messages"][-1]
        return str(final.content or ""), self.last_results, list(self.last_tools)

    def answer_stream(self, message: str | list[dict[str, Any]], thread_id: str = "streamlit-session"):
        self.last_results = []
        self.last_tools = []
        for event in self.graph.stream({"messages": [HumanMessage(content=message)]}, config=self._thread_config(thread_id), stream_mode="messages"):
            chunk = event[0] if isinstance(event, tuple) else event
            tool_calls = getattr(chunk, "tool_calls", None) or []
            self.last_tools.extend(call["name"] for call in tool_calls if call.get("name"))
            if isinstance(chunk, ToolMessage):
                continue
            content = getattr(chunk, "content", "")
            if isinstance(content, str) and content:
                yield content

    @staticmethod
    def _catalog_record(item) -> dict[str, Any]:
        return {"id": item.id, "brand_name": item.brand_name, "product_name": item.product_name, "city": item.city, "categories": item.categories, "description": item.description, "website": item.website, "product_url": item.product_url, "price_eur": item.price_eur, "price_range": item.price_range, "image_url": item.image_url, "og_image": item.og_image}
