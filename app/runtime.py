"""Process-wide singletons for the RAG stack: the embedder and the vector store.

Backend selection is automatic and honest:
- SQLite (tests, keyless local runs) -> ``InMemoryVectorStore``. Same isolation
  logic, no external service.
- Postgres (docker / prod) -> ``PgVectorStore`` with the pgvector extension.

This keeps the whole test suite runnable with zero infrastructure while the
production path exercises real pgvector.
"""
from __future__ import annotations

from functools import lru_cache

from app.config import get_settings
from app.db.base import engine
from app.llm.client import LLMClient
from app.rag.embeddings import Embedder, get_embedder
from app.rag.vector_store import InMemoryVectorStore, PgVectorStore, VectorStore


@lru_cache
def get_embedder_singleton() -> Embedder:
    s = get_settings()
    return get_embedder(s.embedding_provider, s.openai_api_key)


@lru_cache
def get_vector_store() -> VectorStore:
    s = get_settings()
    # Matches postgres://, postgresql://, postgresql+psycopg2:// (managed hosts
    # vary); anything else (SQLite in tests/local) uses the in-memory backend.
    if s.database_url.startswith("postgres"):
        store = PgVectorStore(engine, dim=get_embedder_singleton().dim)
        store.ensure_schema()
        return store
    return InMemoryVectorStore()


@lru_cache
def get_llm_or_none() -> LLMClient | None:
    """Return an LLM client if a provider key is configured, else ``None``.

    When ``None``, the support agent uses an extractive fallback so the product
    demos fully offline. Set ANTHROPIC_API_KEY (or OPENAI) for generated answers.
    """
    s = get_settings()
    has_key = (s.llm_provider == "anthropic" and s.anthropic_api_key) or (
        s.llm_provider == "openai" and s.openai_api_key
    )
    return LLMClient() if has_key else None
