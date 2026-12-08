"""In-process cosine-similarity index persisted as a compressed ``.npz`` cache."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np

from .models import CatalogItem
from .utils import get_logger

log = get_logger(__name__)


class LocalVectorStore:
    def __init__(self, path: Path, embedder):
        self.path = path
        self.embedder = embedder
        self.items: list[CatalogItem] = []
        self.vectors = np.empty((0, 0), dtype=np.float32)

    def build(self, items: list[CatalogItem]) -> None:
        log.info("Embedding %d catalogue records with %s", len(items), self.embedder.model_name)
        self.items = list(items)
        self.vectors = self.embedder.embed([self._text(item) for item in self.items])
        self._save()

    def load_or_build(self, items: list[CatalogItem]) -> bool:
        """Reuse the cache only when it matches the catalogue *and* embedding model."""
        expected_ids = np.asarray([item.id for item in items])
        try:
            with np.load(self.path, allow_pickle=False) as cached:
                cached_ids = cached["item_ids"]
                vectors = cached["vectors"]
                model = str(cached["model"]) if "model" in cached.files else ""
            if (
                model == self.embedder.model_name
                and vectors.ndim == 2
                and np.array_equal(cached_ids, expected_ids)
            ):
                self.items = list(items)
                self.vectors = vectors.astype(np.float32, copy=False)
                return True
        except (FileNotFoundError, KeyError, OSError, ValueError):
            pass
        self.build(items)
        return False

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp.npz")
        np.savez_compressed(
            tmp,
            vectors=self.vectors,
            item_ids=np.asarray([item.id for item in self.items]),
            model=np.asarray(self.embedder.model_name),
        )
        tmp.replace(self.path)  # atomic: a crash never leaves a half-written cache

    def search(self, query: str, k: int = 8, filters: dict | None = None) -> list[CatalogItem]:
        if not self.items:
            return []
        filters = filters or {}
        doc_type = filters.get("doc_type")
        city = (filters.get("city") or "").lower()
        max_price = filters.get("max_price")

        scores = self.vectors @ self.embedder.embed_query(query)
        results = []
        for index in np.argsort(scores)[::-1]:
            item = self.items[int(index)]
            if doc_type and item.doc_type != doc_type:
                continue
            if city and city not in item.city.lower():
                continue
            if max_price is not None and item.price_eur and item.price_eur > max_price:
                continue
            # Copy so concurrent sessions never mutate the shared catalogue.
            results.append(replace(item, score=float(scores[index])))
            if len(results) >= k:
                break
        return results

    @staticmethod
    def _text(item: CatalogItem) -> str:
        return " ".join(filter(None, [
            item.brand_name, item.product_name, item.city, item.description, item.categories, item.price_range,
        ]))
