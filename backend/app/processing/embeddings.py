from __future__ import annotations

import asyncio
import hashlib
import math
import re
import threading
from abc import ABC, abstractmethod
from functools import lru_cache

from app.config import Settings, get_settings

TOKEN_RE = re.compile(r"[a-z0-9]+")


class EmbeddingProvider(ABC):
    model_name: str
    dimension: int

    @abstractmethod
    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError

    async def embed_query(self, text: str) -> list[float]:
        vectors = await self.embed_documents([text])
        return vectors[0]


class HashEmbeddingProvider(EmbeddingProvider):
    """Deterministic local vectorizer for tests and offline CI.

    It is a hashed bag-of-words vector, not a semantic model. Production
    configuration uses SentenceTransformerEmbeddingProvider.
    """

    def __init__(self, dimension: int = 384) -> None:
        self.dimension = dimension
        self.model_name = f"hash-bow-{dimension}"

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        tokens = TOKEN_RE.findall(text.lower())
        if not tokens:
            return vector
        counts: dict[str, int] = {}
        for token in tokens:
            counts[token] = counts.get(token, 0) + 1
        for token, count in counts.items():
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "little") % self.dimension
            sign = 1.0 if digest[4] & 1 else -1.0
            vector[index] += sign * (1.0 + math.log(count))
        norm = math.sqrt(sum(value * value for value in vector))
        if norm:
            vector = [value / norm for value in vector]
        return vector


class SentenceTransformerEmbeddingProvider(EmbeddingProvider):
    def __init__(self, model_name: str, *, device: str = "cpu", dimension: int = 384) -> None:
        self.model_name = model_name
        self.dimension = dimension
        self.device = device
        self._model = None
        self._lock = threading.Lock()

    def _load(self):
        with self._lock:
            if self._model is None:
                from sentence_transformers import SentenceTransformer

                self._model = SentenceTransformer(self.model_name, device=self.device)
                model_dimension = self._model.get_sentence_embedding_dimension()
                if model_dimension and model_dimension != self.dimension:
                    raise ValueError(
                        f"Embedding model dimension {model_dimension} does not match "
                        f"configured dimension {self.dimension}"
                    )
            return self._model

    def _encode(self, texts: list[str]) -> list[list[float]]:
        model = self._load()
        vectors = model.encode(
            texts,
            normalize_embeddings=True,
            batch_size=32,
            show_progress_bar=False,
        )
        return [[float(value) for value in vector] for vector in vectors]

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return await asyncio.to_thread(self._encode, texts)


@lru_cache(maxsize=8)
def get_embedding_provider(
    provider_name: str,
    model_name: str,
    dimension: int,
    device: str,
) -> EmbeddingProvider:
    if provider_name in {"hash", "hashed", "test"}:
        return HashEmbeddingProvider(dimension=dimension)
    if provider_name in {"sentence_transformers", "sentence-transformers"}:
        return SentenceTransformerEmbeddingProvider(model_name, device=device, dimension=dimension)
    raise ValueError(f"Unknown embedding provider: {provider_name}")


def build_embedding_provider(settings: Settings | None = None) -> EmbeddingProvider:
    cfg = settings or get_settings()
    return get_embedding_provider(
        cfg.embedding_provider,
        cfg.embedding_model,
        cfg.embedding_dimension,
        cfg.embedding_device,
    )
