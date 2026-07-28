"""Per-tenant knowledge-base upload + ingestion."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.tenant import TenantContext, get_tenant_context
from app.billing.usage import record_usage
from app.db.base import get_db
from app.rag.ingest import ingest_document
from app.runtime import get_embedder_singleton, get_vector_store

router = APIRouter(prefix="/documents", tags=["documents"])


class DocumentIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=512)
    content: str = Field(..., min_length=1)


class DocumentOut(BaseModel):
    document_id: str
    title: str
    chunk_count: int


@router.post("", response_model=DocumentOut)
def upload_document(
    body: DocumentIn,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> DocumentOut:
    doc = ingest_document(
        db=db,
        store=get_vector_store(),
        embedder=get_embedder_singleton(),
        tenant_id=ctx.tenant_id,
        title=body.title,
        content=body.content,
    )
    record_usage(db, tenant_id=ctx.tenant_id, kind="ingest", tokens=len(body.content) // 4)
    db.commit()
    return DocumentOut(document_id=doc.id, title=doc.title, chunk_count=doc.chunk_count)
