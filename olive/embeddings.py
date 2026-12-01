import hashlib
import re

import numpy as np


class Embeddings:
    def __init__(self, settings):
        self.settings = settings
        self.client = None
        if settings.has_openai:
            from openai import OpenAI
            kwargs = {"api_key": settings.openai_api_key}
            if settings.openai_base_url:
                kwargs["base_url"] = settings.openai_base_url
            self.client = OpenAI(**kwargs)

    @property
    def model_name(self) -> str:
        return self.settings.openai_embedding_model if self.client else "local-hash-embedding"

    def embed(self, texts: list[str]) -> np.ndarray:
        if self.client:
            response = self.client.embeddings.create(model=self.settings.openai_embedding_model, input=texts)
            return np.asarray([item.embedding for item in response.data], dtype=np.float32)
        return np.asarray([self._local(text) for text in texts], dtype=np.float32)

    @staticmethod
    def _local(text: str, dimensions: int = 1536) -> np.ndarray:
        vector = np.zeros(dimensions, dtype=np.float32)
        tokens = re.findall(r"[\wäöüÄÖÜß-]+", text.lower())
        for token in tokens:
            digest = hashlib.blake2b(token.encode(), digest_size=8).digest()
            index = int.from_bytes(digest, "big") % dimensions
            vector[index] += 1.0
        norm = np.linalg.norm(vector)
        return vector / norm if norm else vector
