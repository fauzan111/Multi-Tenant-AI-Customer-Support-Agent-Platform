"""Usage metering for usage-based billing. Every chat/ingest call records a
tenant-scoped :class:`UsageRecord`; the dashboard aggregates them."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import UsageRecord


def record_usage(
    db: Session, *, tenant_id: str, kind: str, tokens: int = 0, escalated: bool = False
) -> None:
    db.add(UsageRecord(tenant_id=tenant_id, kind=kind, tokens=tokens, escalated=escalated))


def usage_summary(db: Session, *, tenant_id: str) -> dict:
    """Per-tenant usage snapshot for the dashboard / billing view."""
    total_calls = db.scalar(
        select(func.count()).select_from(UsageRecord).where(UsageRecord.tenant_id == tenant_id)
    ) or 0
    total_tokens = db.scalar(
        select(func.coalesce(func.sum(UsageRecord.tokens), 0)).where(
            UsageRecord.tenant_id == tenant_id
        )
    ) or 0
    escalations = db.scalar(
        select(func.count())
        .select_from(UsageRecord)
        .where(UsageRecord.tenant_id == tenant_id, UsageRecord.escalated.is_(True))
    ) or 0

    escalation_rate = (escalations / total_calls) if total_calls else 0.0
    return {
        "tenant_id": tenant_id,
        "calls": int(total_calls),
        "tokens": int(total_tokens),
        "escalations": int(escalations),
        "escalation_rate": round(escalation_rate, 4),
    }
