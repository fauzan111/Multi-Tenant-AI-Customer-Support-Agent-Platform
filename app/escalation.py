"""Human-escalation handoff: create a queue entry and best-effort notify the
tenant's webhook. Uses stdlib urllib so notifications add no dependency."""
from __future__ import annotations

import json
import urllib.request

from sqlalchemy.orm import Session

from app.db.models import Escalation
from app.observability.logging import get_logger

log = get_logger("escalation")


def create_escalation(
    db: Session,
    *,
    tenant_id: str,
    conversation_id: str,
    question: str,
    confidence: float,
    webhook_url: str | None,
) -> Escalation:
    esc = Escalation(
        tenant_id=tenant_id,
        conversation_id=conversation_id,
        question=question,
        confidence=confidence,
    )
    db.add(esc)
    db.flush()
    if webhook_url:
        _notify(webhook_url, tenant_id=tenant_id, escalation_id=esc.id, question=question)
    return esc


def _notify(webhook_url: str, *, tenant_id: str, escalation_id: str, question: str) -> None:
    """Best-effort POST. Never raises into the request path."""
    payload = json.dumps(
        {"tenant_id": tenant_id, "escalation_id": escalation_id, "question": question}
    ).encode("utf-8")
    try:
        req = urllib.request.Request(
            webhook_url, data=payload, headers={"Content-Type": "application/json"}
        )
        urllib.request.urlopen(req, timeout=3)  # noqa: S310 - tenant-configured URL
    except Exception as exc:  # noqa: BLE001 - notification must not fail the turn
        log.warning("escalation.notify_failed", tenant_id=tenant_id, error=str(exc))
