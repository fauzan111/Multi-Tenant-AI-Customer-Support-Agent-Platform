"""Per-tenant usage dashboard — calls, tokens, escalation rate. Doubles as the
monetization-readiness view (usage-based billing is the standard AI pricing model)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.tenant import TenantContext, get_tenant_context
from app.billing.usage import usage_summary
from app.db.base import get_db

router = APIRouter(prefix="/usage", tags=["usage"])


@router.get("")
def get_usage(
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> dict:
    return usage_summary(db, tenant_id=ctx.tenant_id)
