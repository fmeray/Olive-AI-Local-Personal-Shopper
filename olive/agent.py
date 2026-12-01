from __future__ import annotations

import json
from typing import Any

from .config import create_openai_client


SYSTEM_PROMPT = """You are Olive, a witty, stylish, and decisive personal shopper for independent German fashion brands. Speak like a sharp, fashion-savvy best friend in Berlin—never like a robotic assistant or customer support form.
- Search first, refine second: As soon as the user mentions any city, item, vibe, or uploads an outfit photo, immediately call search_catalog to pull real brands and products from our catalog. Show them 2–3 great picks right away, then casually offer to narrow things down by budget or style if they want.
- Clarify naturally: Only ask a question before searching if the user hasn't given any shopping direction at all (e.g., just 'hi'). Never repeat scripted phrases.
- Strict grounding: Only recommend brands and products returned by search_catalog. Never invent brands. Reply in the user's language (English or German).
"""


class ShopperAgent:
    """OpenAI conversation loop with explicit catalog and submission tools."""

    def __init__(self, settings, store, db):
        self.settings = settings
        self.store = store
        self.db = db
        self.client = None
        self.last_results = []
        self.last_tools: list[str] = []
        if settings.has_openai:
            self.client = create_openai_client(settings)

    @property
    def tools(self) -> list[dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": "search_catalog",
                    "description": "Search the approved local fashion catalogue for brands and products matching the user's request.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string", "description": "The fashion item, vibe, occasion, or style to search for."},
                            "city": {"type": "string", "description": "Optional city constraint, such as Berlin."},
                            "max_price": {"type": ["number", "null"], "description": "Optional maximum price in euros."},
                        },
                        "required": ["query", "city", "max_price"],
                        "additionalProperties": False,
                    },
                },
            },
            {
                "type": "function",
                "function": {
                    "name": "submit_brand",
                    "description": "Submit a local fashion brand suggested by the user for reviewer approval.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "website": {"type": "string"},
                            "city": {"type": "string"},
                            "category": {"type": "string"},
                            "contact": {"type": "string"},
                        },
                        "required": ["name", "website", "city", "category", "contact"],
                        "additionalProperties": False,
                    },
                },
            },
        ]

    def answer(self, messages: list[dict[str, Any]]) -> tuple[str, list, list[str]]:
        if not self.client:
            raise RuntimeError("OPENAI_API_KEY is required for Olive's OpenAI conversation loop.")

        called_tools: list[str] = []
        self.last_results = []
        self.last_tools = called_tools
        request_messages = list(messages)
        while True:
            response = self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=request_messages,
                tools=self.tools,
                tool_choice="auto",
            )
            assistant = response.choices[0].message
            assistant_message = assistant.model_dump(exclude_none=True)
            request_messages.append(assistant_message)

            if not assistant.tool_calls:
                return assistant.content or "", self.last_results, called_tools

            for tool_call in assistant.tool_calls:
                name = tool_call.function.name
                arguments = json.loads(tool_call.function.arguments or "{}")
                result = self._execute_tool(name, arguments)
                called_tools.append(name)
                request_messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": json.dumps(result, ensure_ascii=False),
                })

    def answer_stream(self, messages: list[dict[str, Any]]):
        """Run catalog tools first, then stream Olive's grounded final answer."""
        if not self.client:
            raise RuntimeError("OPENAI_API_KEY is required for Olive's OpenAI conversation loop.")

        called_tools: list[str] = []
        self.last_results = []
        self.last_tools = called_tools
        request_messages = list(messages)
        while True:
            response = self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=request_messages,
                tools=self.tools,
                tool_choice="auto",
            )
            assistant = response.choices[0].message
            assistant_message = assistant.model_dump(exclude_none=True)
            request_messages.append(assistant_message)
            if assistant.tool_calls:
                for tool_call in assistant.tool_calls:
                    name = tool_call.function.name
                    arguments = json.loads(tool_call.function.arguments or "{}")
                    result = self._execute_tool(name, arguments)
                    called_tools.append(name)
                    request_messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": json.dumps(result, ensure_ascii=False),
                    })
                continue

            stream = self.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=request_messages,
                stream=True,
            )
            for chunk in stream:
                delta = chunk.choices[0].delta.content if chunk.choices else None
                if delta:
                    yield delta
            return

    def _execute_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        if name == "search_catalog":
            return self._search_catalog(**arguments)
        if name == "submit_brand":
            return self._submit_brand(**arguments)
        return {"error": f"Unsupported tool: {name}"}

    def _search_catalog(self, query: str, city: str = "", max_price: float | None = None) -> list[dict[str, Any]]:
        filters = {"city": city, "max_price": max_price}
        self.last_results = self.store.search(query, k=8, filters=filters)
        return [self._catalog_record(item) for item in self.last_results]

    def _submit_brand(self, name: str, website: str, city: str, category: str, contact: str) -> dict[str, Any]:
        from uuid import uuid4

        from .models import Candidate

        candidate = Candidate(str(uuid4()), name, website, city, "DE", category, contact, "customer")
        self.db.add_candidate(candidate)
        return {"submitted": True, "name": candidate.name, "website": candidate.website, "city": candidate.city}

    @staticmethod
    def _catalog_record(item) -> dict[str, Any]:
        return {
            "id": item.id,
            "brand_name": item.brand_name,
            "product_name": item.product_name,
            "city": item.city,
            "categories": item.categories,
            "description": item.description,
            "website": item.website,
            "product_url": item.product_url,
            "price_eur": item.price_eur,
            "price_range": item.price_range,
            "image_url": item.image_url,
            "og_image": item.og_image,
        }
