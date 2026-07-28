"""Pluggable embedding backends.

Anthropic (our default chat provider) has no embeddings API, so embeddings are
their own abstraction. The default is a **deterministic local embedder** so the
whole product runs and demos offline with no API key — a recruiter can
``docker compose up`` and immediately query. Swap to OpenAI for production
quality via ``EMBEDDING_PROVIDER=openai``.
"""
from __future__ import annotations

import hashlib
import math
import re
from abc import ABC, abstractmethod

Vector = list[float]


class Embedder(ABC):
    dim: int

    @abstractmethod
    def embed(self, text: str) -> Vector: ...

    def embed_batch(self, texts: list[str]) -> list[Vector]:
        return [self.embed(t) for t in texts]


class HashEmbedder(Embedder):
    """Deterministic bag-of-words hashing embedder. No network, no key.

    Good enough to demonstrate retrieval + tenant isolation end-to-end and to
    make tests fully offline. Not semantically strong — production uses OpenAI.
    """

    def __init__(self, dim: int = 256) -> None:
        self.dim = dim

    def embed(self, text: str) -> Vector:
        vec = [0.0] * self.dim
        for token in _tokenize(text):
            h = int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16)
            idx = h % self.dim
            sign = 1.0 if (h >> 8) % 2 == 0 else -1.0
            vec[idx] += sign
        return _l2_normalize(vec)


class OpenAIEmbedder(Embedder):
    def __init__(self, api_key: str, model: str = "text-embedding-3-small") -> None:
        from openai import OpenAI

        self._client = OpenAI(api_key=api_key)
        self._model = model
        self.dim = 1536

    def embed(self, text: str) -> Vector:
        resp = self._client.embeddings.create(model=self._model, input=text)
        return resp.data[0].embedding

    def embed_batch(self, texts: list[str]) -> list[Vector]:
        resp = self._client.embeddings.create(model=self._model, input=texts)
        return [d.embedding for d in resp.data]


def get_embedder(provider: str, openai_api_key: str = "") -> Embedder:
    if provider == "openai":
        return OpenAIEmbedder(api_key=openai_api_key)
    return HashEmbedder()


def cosine_similarity(a: Vector, b: Vector) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _l2_normalize(vec: Vector) -> Vector:
    norm = math.sqrt(sum(x * x for x in vec))
    if norm == 0:
        return vec
    return [x / norm for x in vec]
