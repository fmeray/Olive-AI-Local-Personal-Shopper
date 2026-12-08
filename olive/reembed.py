"""Re-embed every vector already in Pinecone with the configured Gemini model.

Run this after changing GEMINI_EMBEDDING_MODEL (or moving from another
provider). Vectors are rewritten in place: same IDs, same metadata, new values,
so no website has to be scraped again::

    python -m olive.reembed            # re-embed everything
    python -m olive.reembed --dry-run  # count what would be re-embedded
"""

from __future__ import annotations

import argparse
import json

from .catalog import brand_text, product_text
from .config import get_settings
from .embeddings import Embeddings
from .enrich_products import _all_vector_ids
from .pinecone_store import PineconeStore
from .utils import get_logger

log = get_logger(__name__)
_FETCH_BATCH = 100


def _text_for(metadata: dict) -> str:
    get = lambda key: str(metadata.get(key) or "")  # noqa: E731
    if metadata.get("doc_type") == "brand":
        return brand_text(get("brand_name"), get("city"), get("categories"), get("description"))
    return product_text(get("product_name"), get("description"), get("brand_name"), get("city"))


def reembed(dry_run: bool = False) -> dict:
    settings = get_settings()
    if not settings.has_gemini:
        raise RuntimeError("GEMINI_API_KEY is required to re-embed Pinecone vectors.")
    pinecone = PineconeStore(settings)
    if not pinecone.enabled:
        raise RuntimeError(f"Pinecone is unavailable: {pinecone.status}")
    namespace = settings.pinecone_namespace or ""
    index = pinecone.index
    embedder = Embeddings(settings)

    ids = _all_vector_ids(index, namespace)
    summary = {"model": embedder.model_name, "vectors_found": len(ids), "vectors_reembedded": 0, "skipped": 0}
    log.info("Re-embedding %d Pinecone vectors with %s", len(ids), embedder.model_name)
    for start in range(0, len(ids), _FETCH_BATCH):
        fetched = index.fetch(ids=ids[start : start + _FETCH_BATCH], namespace=namespace)
        records = []
        for vector_id, vector in fetched.vectors.items():
            metadata = dict(vector.metadata or {})
            text = _text_for(metadata)
            if not text.strip():
                summary["skipped"] += 1
                continue
            records.append((vector_id, metadata, text))
        if dry_run or not records:
            continue
        vectors = embedder.embed([text for _, _, text in records])
        index.upsert(
            vectors=[
                {"id": vector_id, "values": values.tolist(), "metadata": metadata}
                for (vector_id, metadata, _), values in zip(records, vectors)
            ],
            namespace=namespace,
        )
        summary["vectors_reembedded"] += len(records)
        log.info("Upserted %d/%d", summary["vectors_reembedded"], len(ids))
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Re-embed all Pinecone vectors with the configured Gemini model.")
    parser.add_argument("--dry-run", action="store_true", help="Only count the vectors; write nothing.")
    args = parser.parse_args()
    print(json.dumps(reembed(dry_run=args.dry_run), indent=2))


if __name__ == "__main__":
    main()
