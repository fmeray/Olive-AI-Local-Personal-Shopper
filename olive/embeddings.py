"""OpenAI embeddings with a deterministic offline hash-vector fallback."""

from __future__ import annotations

import hashlib
import re

import numpy as np

from .config import create_openai_client

EMBEDDING_DIMENSIONS = 1536
_BATCH_SIZE = 256  # well under the OpenAI per-request input limit


class Embeddings:
    def __init__(self, settings):
        self.settings = settings
        self.client = create_openai_client(settings) if settings.has_openai else None

    @property
    def model_name(self) -> str:
        return self.settings.openai_embedding_model if self.client else "local-hash-embedding"

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.empty((0, EMBEDDING_DIMENSIONS), dtype=np.float32)
        if not self.client:
            return np.asarray([self._local(text) for text in texts], dtype=np.float32)
        vectors: list[list[float]] = []
        for start in range(0, len(texts), _BATCH_SIZE):
            batch = [text or " " for text in texts[start : start + _BATCH_SIZE]]  # API rejects empty strings
            response = self.client.embeddings.create(model=self.settings.openai_embedding_model, input=batch)
            vectors.extend(item.embedding for item in response.data)
        return np.asarray(vectors, dtype=np.float32)

    @staticmethod
    def _local(text: str, dimensions: int = EMBEDDING_DIMENSIONS) -> np.ndarray:
        vector = np.zeros(dimensions, dtype=np.float32)
        for token in re.findall(r"[\wäöüÄÖÜß-]+", text.lower()):
            digest = hashlib.blake2b(token.encode(), digest_size=8).digest()
            vector[int.from_bytes(digest, "big") % dimensions] += 1.0
        norm = np.linalg.norm(vector)
        return vector / norm if norm else vector
