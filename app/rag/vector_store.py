"""Tenant-scoped vector store — the core multi-tenant isolation boundary.

**Every** read and write takes a ``tenant_id`` and filters on it. There is no
method that can return another tenant's chunks. This is the concrete answer to
the OWASP LLM Top-10 #1 risk ("could Tenant A's agent retrieve Tenant B's
documents?"): no, because the tenant filter is applied at the storage layer, not
left to the agent's prompt.

Two backends:
- ``InMemoryVectorStore`` — used in tests; the isolation logic is identical so
  the isolation test needs no Postgres.
- ``PgVectorStore`` — production; the tenant filter is a SQL ``WHERE`` clause,
  so isolation holds even under concurrent load.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.rag.embeddings import Vector, cosine_similarity


@dataclass
class SearchResult:
    document_id: str
    chunk_index: int
    content: str
    score: float  # cosine similarity in [-1, 1]; higher is closer


@dataclass
class ChunkRecord:
    document_id: str
    chunk_index: int
    content: str
    embedding: Vector


class VectorStore(ABC):
    @abstractmethod
    def upsert(self, *, tenant_id: str, records: list[ChunkRecord]) -> None: ...

    @abstractmethod
    def search(self, *, tenant_id: str, query: Vector, top_k: int = 4) -> list[SearchResult]: ...

    @abstractmethod
    def delete_document(self, *, tenant_id: str, document_id: str) -> None: ...


class InMemoryVectorStore(VectorStore):
    def __init__(self) -> None:
        # tenant_id -> list[ChunkRecord]. The dict key IS the isolation boundary.
        self._by_tenant: dict[str, list[ChunkRecord]] = {}

    def upsert(self, *, tenant_id: str, records: list[ChunkRecord]) -> None:
        self._by_tenant.setdefault(tenant_id, []).extend(records)

    def search(self, *, tenant_id: str, query: Vector, top_k: int = 4) -> list[SearchResult]:
        candidates = self._by_tenant.get(tenant_id, [])  # never crosses tenants
        scored = [
            SearchResult(
                document_id=r.document_id,
                chunk_index=r.chunk_index,
                content=r.content,
                score=cosine_similarity(query, r.embedding),
            )
            for r in candidates
        ]
        scored.sort(key=lambda s: s.score, reverse=True)
        return scored[:top_k]

    def delete_document(self, *, tenant_id: str, document_id: str) -> None:
        recs = self._by_tenant.get(tenant_id, [])
        self._by_tenant[tenant_id] = [r for r in recs if r.document_id != document_id]


class PgVectorStore(VectorStore):
    """pgvector-backed store. Chunks + embeddings live in their own table with a
    ``tenant_id`` column; every query is filtered by it in SQL."""

    def __init__(self, engine: Engine, dim: int) -> None:
        self._engine = engine
        self._dim = dim

    def ensure_schema(self) -> None:
        with self._engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            conn.execute(
                text(
                    f"""
                    CREATE TABLE IF NOT EXISTS support_chunks (
                        id           BIGSERIAL PRIMARY KEY,
                        tenant_id    VARCHAR(36) NOT NULL,
                        document_id  VARCHAR(36) NOT NULL,
                        chunk_index  INTEGER NOT NULL,
                        content      TEXT NOT NULL,
                        embedding    VECTOR({self._dim}) NOT NULL
                    )
                    """
                )
            )
            # Composite index: tenant scoping first, then vector search within it.
            conn.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_support_chunks_tenant "
                    "ON support_chunks (tenant_id, document_id)"
                )
            )

    def upsert(self, *, tenant_id: str, records: list[ChunkRecord]) -> None:
        with self._engine.begin() as conn:
            for r in records:
                conn.execute(
                    text(
                        "INSERT INTO support_chunks "
                        "(tenant_id, document_id, chunk_index, content, embedding) "
                        "VALUES (:tid, :did, :idx, :content, :emb)"
                    ),
                    {
                        "tid": tenant_id,
                        "did": r.document_id,
                        "idx": r.chunk_index,
                        "content": r.content,
                        "emb": _to_pgvector(r.embedding),
                    },
                )

    def search(self, *, tenant_id: str, query: Vector, top_k: int = 4) -> list[SearchResult]:
        with self._engine.begin() as conn:
            rows = conn.execute(
                text(
                    "SELECT document_id, chunk_index, content, "
                    "1 - (embedding <=> :q) AS score "
                    "FROM support_chunks "
                    "WHERE tenant_id = :tid "  # <-- the isolation boundary
                    "ORDER BY embedding <=> :q ASC "
                    "LIMIT :k"
                ),
                {"tid": tenant_id, "q": _to_pgvector(query), "k": top_k},
            ).fetchall()
        return [
            SearchResult(document_id=r[0], chunk_index=r[1], content=r[2], score=float(r[3]))
            for r in rows
        ]

    def delete_document(self, *, tenant_id: str, document_id: str) -> None:
        with self._engine.begin() as conn:
            conn.execute(
                text("DELETE FROM support_chunks WHERE tenant_id = :tid AND document_id = :did"),
                {"tid": tenant_id, "did": document_id},
            )


def _to_pgvector(vec: Vector) -> str:
    return "[" + ",".join(f"{x:.8f}" for x in vec) + "]"
