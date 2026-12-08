"""Gemini embeddings with a deterministic offline hash-vector fallback."""

from __future__ import annotations

import hashlib
import re
import time

import numpy as np

from .utils import get_logger

log = get_logger(__name__)

EMBEDDING_DIMENSIONS = 1536  # matches the Pinecone index
_BATCH_SIZE = 50
_MAX_RATE_LIMIT_WAITS = 10

# Gemini tunes vectors differently for stored documents and search queries.
DOCUMENT = "RETRIEVAL_DOCUMENT"
QUERY = "RETRIEVAL_QUERY"


class Embeddings:
    def __init__(self, settings):
        self.settings = settings
        self.client = None
        if getattr(settings, "has_gemini", False):
            from google import genai

            self.client = genai.Client(api_key=settings.gemini_api_key)

    @property
    def model_name(self) -> str:
        return self.settings.gemini_embedding_model if self.client else "local-hash-embedding"

    def embed(self, texts: list[str], task: str = DOCUMENT) -> np.ndarray:
        if not texts:
            return np.empty((0, EMBEDDING_DIMENSIONS), dtype=np.float32)
        if not self.client:
            return np.asarray([self._local(text) for text in texts], dtype=np.float32)
        vectors: list[list[float]] = []
        for start in range(0, len(texts), _BATCH_SIZE):
            vectors.extend(self._embed_batch(texts[start : start + _BATCH_SIZE], task))
            if len(texts) > _BATCH_SIZE:
                log.info("Embedded %d/%d texts", len(vectors), len(texts))
        return _normalise(np.asarray(vectors, dtype=np.float32))

    def embed_query(self, text: str) -> np.ndarray:
        return self.embed([text], task=QUERY)[0]

    def _embed_batch(self, texts: list[str], task: str) -> list[list[float]]:
        from google.genai import errors, types

        # Each text must be its own Content: a plain list of strings is treated
        # by gemini-embedding-2 as parts of ONE input and returns one vector.
        contents = [types.Content(parts=[types.Part(text=text or " ")]) for text in texts]
        config = types.EmbedContentConfig(output_dimensionality=EMBEDDING_DIMENSIONS, task_type=task)
        for attempt in range(_MAX_RATE_LIMIT_WAITS + 1):
            try:
                response = self.client.models.embed_content(
                    model=self.settings.gemini_embedding_model, contents=contents, config=config
                )
                break
            except errors.ClientError as exc:
                if exc.code != 429 or attempt == _MAX_RATE_LIMIT_WAITS:
                    raise
                wait = _retry_delay(exc)
                log.warning("Gemini embedding rate limit hit; waiting %ss", wait)
                time.sleep(wait)
        if len(response.embeddings) != len(texts):
            raise RuntimeError(f"Expected {len(texts)} embeddings, got {len(response.embeddings)}")
        return [embedding.values for embedding in response.embeddings]

    @staticmethod
    def _local(text: str, dimensions: int = EMBEDDING_DIMENSIONS) -> np.ndarray:
        vector = np.zeros(dimensions, dtype=np.float32)
        for token in re.findall(r"[\wäöüÄÖÜß-]+", text.lower()):
            digest = hashlib.blake2b(token.encode(), digest_size=8).digest()
            vector[int.from_bytes(digest, "big") % dimensions] += 1.0
        norm = np.linalg.norm(vector)
        return vector / norm if norm else vector


def _normalise(vectors: np.ndarray) -> np.ndarray:
    """Unit-length vectors so dot product equals cosine similarity."""
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return vectors / norms


def _retry_delay(exc) -> int:
    """Seconds Google asks us to wait (from RetryInfo), defaulting to 60."""
    match = re.search(r"retry in ([0-9.]+)s", str(exc))
    return int(float(match.group(1))) + 2 if match else 60
