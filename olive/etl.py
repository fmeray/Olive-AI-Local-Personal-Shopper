"""MVP ETL entry point: reload the approved CSV into the local vector index."""

from .catalog import load_catalog
from .config import get_settings
from .embeddings import Embeddings
from .geocode import enrich
from .pinecone_store import PineconeStore
from .vector_store import LocalVectorStore


def rebuild_local_index():
    settings = get_settings()
    items = enrich(load_catalog(settings.dataset_file))
    store = LocalVectorStore(settings.index_file, Embeddings(settings))
    store.load_or_build(items)
    pinecone = PineconeStore(settings)
    if pinecone.enabled and store.embedder.client:
        pinecone.upsert(items, store.vectors)
    return len(items)


if __name__ == "__main__":
    print(f"Indexed {rebuild_local_index()} catalogue records")
