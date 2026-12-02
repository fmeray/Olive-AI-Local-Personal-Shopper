from pathlib import Path

import numpy as np


class LocalVectorStore:
    def __init__(self, path: Path, embedder):
        self.path = path
        self.embedder = embedder
        self.items = []
        self.vectors = np.empty((0, 1536), dtype=np.float32)

    def build(self, items) -> None:
        self.items = items
        self.vectors = self.embedder.embed([self._text(item) for item in items])
        self.path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(self.path, vectors=self.vectors, item_ids=np.asarray([item.id for item in items]))

    def load_or_build(self, items) -> bool:
        """Reuse a vector cache only when it matches the current catalogue."""
        expected_ids = np.asarray([item.id for item in items])
        try:
            with np.load(self.path, allow_pickle=False) as cached:
                cached_ids = cached["item_ids"]
                vectors = cached["vectors"]
            if vectors.ndim == 2 and len(cached_ids) == len(expected_ids) and np.array_equal(cached_ids, expected_ids):
                self.items = items
                self.vectors = vectors.astype(np.float32, copy=False)
                return True
        except (FileNotFoundError, KeyError, OSError, ValueError):
            pass
        self.build(items)
        return False

    def add(self, items) -> None:
        if not items:
            return
        new_vectors = self.embedder.embed([self._text(item) for item in items])
        self.items.extend(items)
        self.vectors = np.vstack([self.vectors, new_vectors]) if len(self.vectors) else new_vectors
        self.path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(self.path, vectors=self.vectors, item_ids=np.asarray([item.id for item in self.items]))

    def search(self, query: str, k: int = 8, filters: dict | None = None):
        if not self.items:
            return []
        query_vector = self.embedder.embed([query])[0]
        scores = self.vectors @ query_vector
        ranked = np.argsort(scores)[::-1]
        results = []
        for index in ranked:
            item = self.items[int(index)]
            if filters and filters.get("doc_type") and item.doc_type != filters["doc_type"]:
                continue
            if filters and filters.get("city") and filters["city"].lower() not in item.city.lower():
                continue
            if filters and filters.get("max_price") and item.price_eur and item.price_eur > filters["max_price"]:
                continue
            item.score = float(scores[index])
            results.append(item)
            if len(results) >= k:
                break
        return results

    @staticmethod
    def _text(item) -> str:
        return " ".join(filter(None, [item.brand_name, item.product_name, item.city, item.description, item.categories, item.price_range]))
