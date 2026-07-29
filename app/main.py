"""FastAPI application entry point for the multi-tenant support platform."""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api import chat, documents, health, usage
from app.auth.tenant import TenantContext, get_tenant_context, issue_token
from app.config import get_settings
from app.db.base import Base, engine, get_db
from app.db.models import Tenant
from app.observability.logging import configure_logging, get_logger


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    log = get_logger("startup")
    Base.metadata.create_all(bind=engine)  # dev convenience; prod uses Alembic
    log.info("app.started", app=get_settings().app_name, env=get_settings().environment)
    yield


app = FastAPI(title=get_settings().app_name, version="0.1.0", lifespan=lifespan)
app.include_router(health.router)
app.include_router(documents.router)
app.include_router(chat.router)
app.include_router(usage.router)

# --- Frontend: a single-page console served by the same app (no separate deploy) ---
_STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=_STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(_STATIC_DIR / "index.html")


class SignupIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    escalation_webhook_url: str | None = None
    # Tenants tune their own risk appetite: higher = escalate more, answer less.
    escalation_threshold: float | None = Field(default=None, ge=0.0, le=1.0)


class SignupOut(BaseModel):
    tenant_id: str
    name: str
    # Dev-only convenience token so you can immediately call the API as this tenant.
    access_token: str


@app.post("/tenants/signup", response_model=SignupOut, tags=["tenants"])
def signup(body: SignupIn, db: Session = Depends(get_db)) -> SignupOut:
    tenant = Tenant(name=body.name, escalation_webhook_url=body.escalation_webhook_url)
    if body.escalation_threshold is not None:
        tenant.escalation_threshold = body.escalation_threshold
    db.add(tenant)
    db.commit()
    token = issue_token(tenant_id=tenant.id, user_id="owner")
    return SignupOut(tenant_id=tenant.id, name=tenant.name, access_token=token)


@app.get("/me", tags=["tenants"])
def whoami(ctx: TenantContext = Depends(get_tenant_context)) -> dict:
    return {"tenant_id": ctx.tenant_id, "user_id": ctx.user_id}
