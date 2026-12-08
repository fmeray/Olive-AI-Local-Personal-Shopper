"""In-process cosine-similarity index persisted as a compressed ``.npz`` cache."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from pathlib import Path

import numpy as np

from .catalog import embedding_text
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
        self.vectors = self.embedder.embed([self.text(item) for item in self.items])
        self._save()

    def load_or_build(self, items: list[CatalogItem]) -> bool:
        """Reuse the cache only when catalogue text and embedding model are unchanged."""
        expected = self._fingerprint(items)
        try:
            with np.load(self.path, allow_pickle=False) as cached:
                vectors = cached["vectors"]
                model = str(cached["model"]) if "model" in cached.files else ""
                fingerprint = str(cached["fingerprint"]) if "fingerprint" in cached.files else ""
            if model == self.embedder.model_name and vectors.ndim == 2 and fingerprint == expected:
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
            fingerprint=np.asarray(self._fingerprint(self.items)),
        )
        tmp.replace(self.path)  # atomic: a crash never leaves a half-written cache

    def search(self, query: str, k: int = 8, filters: dict | None = None) -> list[CatalogItem]:
        if not self.items:
            return []
        filters = filters or {}
        doc_type = filters.get("doc_type")
        city = (filters.get("city") or "").lower()
        max_price = filters.get("max_price")
        product_types = set(filters.get("product_types") or ())
        gender = filters.get("gender") or ""

        scores = self.vectors @ self.embedder.embed_query(query)
        results = []
        for index in np.argsort(scores)[::-1]:
            item = self.items[int(index)]
            if doc_type and item.doc_type != doc_type:
                continue
            if city and city not in item.city.lower():
                continue
            if max_price is not None and _min_price(item) and _min_price(item) > max_price:
                continue
            if product_types and not product_types & set(item.product_types):
                continue
            if gender and item.gender and gender not in item.gender and "unisex" not in item.gender:
                continue
            # Copy so concurrent sessions never mutate the shared catalogue.
            results.append(replace(item, score=float(scores[index])))
            if len(results) >= k:
                break
        return results

    @staticmethod
    def text(item: CatalogItem) -> str:
        return embedding_text(item)

    @classmethod
    def _fingerprint(cls, items: list[CatalogItem]) -> str:
        digest = hashlib.sha256()
        for item in items:
            digest.update(f"{item.id}\x1f{cls.text(item)}\x1e".encode())
        return digest.hexdigest()


def _min_price(item: CatalogItem) -> float | None:
    return item.price_eur or item.price_min_eur
