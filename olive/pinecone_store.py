class PineconeStore:
    """Optional Pinecone adapter; local retrieval remains the default MVP path."""

    def __init__(self, settings):
        self.settings = settings
        self.index = None
        if settings.pinecone_api_key:
            from pinecone import Pinecone
            self.index = Pinecone(api_key=settings.pinecone_api_key).Index(settings.pinecone_index_name)

    @property
    def enabled(self):
        return self.index is not None

    def upsert(self, items, vectors):
        if not self.index:
            return
        records = []
        for item, vector in zip(items, vectors):
            records.append({"id": item.id, "values": vector.tolist(), "metadata": item.to_dict()})
        self.index.upsert(vectors=records, namespace=self.settings.pinecone_namespace or "")

    def query(self, vector, top_k=8):
        if not self.index:
            return []
        return self.index.query(vector=vector.tolist(), top_k=top_k, include_metadata=True, namespace=self.settings.pinecone_namespace or "")
