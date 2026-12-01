"""MVP ETL entry point: reload the approved CSV into the local vector index."""

from .catalog import load_catalog
from .config import get_settings
from .embeddings import Embeddings
from .geocode import enrich
from .vector_store import LocalVectorStore


def rebuild_local_index():
    settings = get_settings()
    items = enrich(load_catalog(settings.dataset_file))
    store = LocalVectorStore(settings.index_file, Embeddings(settings))
    store.build(items)
    return len(items)


if __name__ == "__main__":
    print(f"Indexed {rebuild_local_index()} catalogue records")
