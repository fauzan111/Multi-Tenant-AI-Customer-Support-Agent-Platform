"""Customer chat endpoint: tenant-scoped RAG -> answer or human escalation.

Every turn writes a Message, an AuditLog (with trace_id), and a UsageRecord.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.support_graph import build_support_graph
from app.auth.tenant import TenantContext, get_tenant_context
from app.billing.usage import record_usage
from app.config import get_settings
from app.db.base import get_db
from app.db.models import AuditLog, Conversation, Message, MessageRole, Tenant
from app.escalation import create_escalation
from app.runtime import get_embedder_singleton, get_llm_or_none, get_vector_store

router = APIRouter(prefix="/chat", tags=["chat"])


class ChatIn(BaseModel):
    message: str = Field(..., min_length=1)
    end_user_ref: str = Field(..., min_length=1, max_length=128)
    conversation_id: str | None = None


class ChatOut(BaseModel):
    conversation_id: str
    trace_id: str
    decision: str  # "answer" | "escalate"
    answer: str
    confidence: float
    answered_by: str  # "llm" | "code"
    escalation_id: str | None = None


def _get_or_create_conversation(
    db: Session, *, tenant_id: str, end_user_ref: str, conversation_id: str | None
) -> Conversation:
    if conversation_id:
        conv = db.get(Conversation, conversation_id)
        # Tenant scoping: never attach to another tenant's conversation.
        if conv and conv.tenant_id == tenant_id:
            return conv
    conv = Conversation(tenant_id=tenant_id, end_user_ref=end_user_ref)
    db.add(conv)
    db.flush()
    return conv


@router.post("", response_model=ChatOut)
def chat(
    body: ChatIn,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> ChatOut:
    settings = get_settings()
    trace_id = str(uuid.uuid4())
    tenant = db.get(Tenant, ctx.tenant_id)
    threshold = tenant.escalation_threshold if tenant else settings.default_escalation_threshold

    conv = _get_or_create_conversation(
        db, tenant_id=ctx.tenant_id, end_user_ref=body.end_user_ref,
        conversation_id=body.conversation_id,
    )

    graph = build_support_graph(
        store=get_vector_store(), embedder=get_embedder_singleton(), llm=get_llm_or_none()
    )
    final = graph.invoke(
        {
            "tenant_id": ctx.tenant_id,
            "question": body.message,
            "threshold": threshold,
            "top_k": settings.retrieval_top_k,
        }
    )

    decision = final["decision"]
    confidence = final.get("confidence", 0.0)
    answer = final.get("answer", "")
    answered_by = final.get("answered_by", "code")

    # Persist the user turn.
    db.add(Message(tenant_id=ctx.tenant_id, conversation_id=conv.id, role=MessageRole.USER,
                   content=body.message, trace_id=trace_id))

    escalation_id: str | None = None
    if decision == "escalate":
        esc = create_escalation(
            db, tenant_id=ctx.tenant_id, conversation_id=conv.id, question=body.message,
            confidence=confidence,
            webhook_url=tenant.escalation_webhook_url if tenant else None,
        )
        escalation_id = esc.id
        answer = "This has been escalated to a human agent who will follow up shortly."
        db.add(AuditLog(tenant_id=ctx.tenant_id, trace_id=trace_id, actor="agent",
                        action="chat.escalate", decided_by="code",
                        output=f"confidence={confidence:.3f} < threshold={threshold:.3f}"))
    else:
        db.add(AuditLog(tenant_id=ctx.tenant_id, trace_id=trace_id, actor="agent",
                        action="chat.answer", decided_by=answered_by,
                        output=answer[:2000], human_approved=None))

    # Persist the agent turn + meter usage.
    db.add(Message(tenant_id=ctx.tenant_id, conversation_id=conv.id, role=MessageRole.AGENT,
                   content=answer, confidence=confidence, trace_id=trace_id))
    record_usage(db, tenant_id=ctx.tenant_id, kind="chat", tokens=len(answer) // 4,
                 escalated=(decision == "escalate"))
    db.commit()

    return ChatOut(
        conversation_id=conv.id, trace_id=trace_id, decision=decision, answer=answer,
        confidence=round(confidence, 4), answered_by=answered_by, escalation_id=escalation_id,
    )
