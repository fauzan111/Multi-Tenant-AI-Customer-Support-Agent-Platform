"""Per-tenant document ingestion pipeline: chunk -> embed -> store (tenant-scoped).

The embeddings never leave the tenant's namespace: chunks are written to the
vector store keyed by ``tenant_id``.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.db.models import Document
from app.rag.chunking import chunk_text
from app.rag.embeddings import Embedder
from app.rag.vector_store import ChunkRecord, VectorStore


def ingest_document(
    *,
    db: Session,
    store: VectorStore,
    embedder: Embedder,
    tenant_id: str,
    title: str,
    content: str,
) -> Document:
    chunks = chunk_text(content)
    doc = Document(tenant_id=tenant_id, title=title, chunk_count=len(chunks))
    db.add(doc)
    db.flush()  # assign doc.id before we tag chunks with it

    if chunks:
        embeddings = embedder.embed_batch([c.text for c in chunks])
        records = [
            ChunkRecord(
                document_id=doc.id,
                chunk_index=c.index,
                content=c.text,
                embedding=emb,
            )
            for c, emb in zip(chunks, embeddings, strict=True)
        ]
        store.upsert(tenant_id=tenant_id, records=records)

    db.commit()
    return doc
