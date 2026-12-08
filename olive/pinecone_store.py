from __future__ import annotations

from collections.abc import Sequence
from dataclasses import fields
from typing import Any

from .models import CatalogItem

_SKIP_METADATA = {"score"}
_LIST_FIELDS = {f.name for f in fields(CatalogItem) if f.name in
                {"product_types", "gender", "style_tags", "materials"}}
_FLOAT_FIELDS = {"price_eur", "price_min_eur", "price_max_eur", "latitude", "longitude"}


def item_metadata(item: CatalogItem) -> dict[str, Any]:
    """Pinecone metadata for an item: no nulls or empty values (Pinecone rejects nulls)."""
    metadata = {}
    for key, value in item.to_dict().items():
        if key in _SKIP_METADATA or value is None or value == "" or value == []:
            continue
        metadata[key] = value
    # Products use "price" for the $lte filter; keep it in sync.
    if item.price_eur is not None:
        metadata["price"] = item.price_eur
    return metadata


def item_from_metadata(vector_id: str, metadata: dict[str, Any], score: float = 0.0) -> CatalogItem:
    """Rebuild a CatalogItem from Pinecone metadata (tolerates older records)."""
    values: dict[str, Any] = {}
    for f in fields(CatalogItem):
        raw = metadata.get(f.name)
        if f.name in _LIST_FIELDS:
            values[f.name] = [str(v) for v in raw] if isinstance(raw, list) else []
        elif f.name in _FLOAT_FIELDS:
            try:
                values[f.name] = float(raw) if raw not in (None, "") else None
            except (TypeError, ValueError):
                values[f.name] = None
        elif f.name not in ("id", "score"):
            values[f.name] = str(raw or "")
    if values["price_eur"] is None and metadata.get("price") not in (None, ""):
        try:
            values["price_eur"] = float(metadata["price"]) or None
        except (TypeError, ValueError):
            pass
    values["country_code"] = values["country_code"] or "DE"
    values["description"] = values["description"] or str(metadata.get("style_description", ""))
    return CatalogItem(id=vector_id, score=score, **values)


class PineconeStore:
    """Create and synchronize Pinecone while keeping local retrieval available."""

    def __init__(self, settings):
        self.settings = settings
        self.client = None
        self.index = None
        self.error = ""
        if not settings.pinecone_api_key:
            self.error = "PINECONE_API_KEY is not configured"
            return
        try:
            from pinecone import Pinecone, ServerlessSpec

            self.client = Pinecone(api_key=settings.pinecone_api_key)
            self._ensure_index(ServerlessSpec)
            self.index = self.client.Index(settings.pinecone_index_name)
        except Exception as exc:
            self.error = f"Pinecone initialization failed: {exc}"

    @property
    def enabled(self) -> bool:
        return self.index is not None

    @property
    def status(self) -> str:
        return f"connected ({self.settings.pinecone_index_name})" if self.enabled else (self.error or "disabled")

    def _ensure_index(self, serverless_spec) -> None:
        index_name = self.settings.pinecone_index_name
        listed = self.client.list_indexes()
        try:
            names = set(listed.names())
        except AttributeError:
            names = {entry["name"] if isinstance(entry, dict) else entry.name for entry in listed}
        if index_name not in names:
            self.client.create_index(
                name=index_name,
                dimension=self.settings.pinecone_dimension,
                metric=self.settings.pinecone_metric,
                spec=serverless_spec(cloud=self.settings.pinecone_cloud, region=self.settings.pinecone_region),
            )

    def upsert(self, items: Sequence, vectors, batch_size: int = 100) -> int:
        if not self.index:
            return 0
        records = []
        for item, vector in zip(items, vectors):
            metadata = item_metadata(item)
            records.append({"id": item.id, "values": vector.tolist(), "metadata": metadata})
        for start in range(0, len(records), batch_size):
            self.index.upsert(vectors=records[start : start + batch_size], namespace=self.settings.pinecone_namespace or "")
        return len(records)

    def query(self, vector, top_k=8, filter: dict | None = None):
        if not self.index:
            return []
        return self.index.query(
            vector=vector.tolist(),
            top_k=top_k,
            include_metadata=True,
            namespace=self.settings.pinecone_namespace or "",
            filter=filter,
        )
