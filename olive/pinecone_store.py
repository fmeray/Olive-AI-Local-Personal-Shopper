from __future__ import annotations

from collections.abc import Sequence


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
            metadata = {key: value for key, value in item.to_dict().items() if value is not None}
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
