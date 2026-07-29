# Multi-Tenant AI Customer Support Agent Platform

**🚀 Live demo: https://support-agent-mjo2.onrender.com/docs** — interactive API
(try `POST /tenants/signup` → `/documents` → `/chat`). Runs offline, no login
needed. First request may take ~30s to wake the free-tier instance.

A genuinely multi-tenant SaaS support agent. Any business signs up, uploads its
own knowledge base, and gets an agent that answers its customers' questions over
**only that tenant's documents**, escalates to a human when retrieval confidence
is low, and meters usage for billing. This is the product category Milan players
like Indigo.ai and dozens of "AI operations agencies" sell to Italian SMBs.

Built on [`agent-platform-foundation`](../agent-platform-foundation) — same
multi-tenancy, audit-log, provider-agnostic-LLM, and observability spine.

## The hybrid-execution principle

> The LLM handles **language** (phrasing a grounded answer). Deterministic code
> handles the **decision that must be right**: whether retrieval is confident
> enough to answer at all. The agent never *guesses* that it knows — it compares
> a measured retrieval score to a per-tenant threshold and fails safe to a human.
> This gate is an executable test (`tests/unit/test_confidence_escalation.py`).

## Multi-tenancy is the whole point

Every vector search, conversation, message, escalation, usage record, and audit
row is scoped by `tenant_id`. The isolation boundary lives in the **storage
layer**, not the prompt:

- `InMemoryVectorStore` keys chunks by `tenant_id`; a search only ever scans one
  tenant's list.
- `PgVectorStore` filters every query with `WHERE tenant_id = :tid` in SQL, so
  isolation holds even under concurrent load.

**How I prevent Tenant A's agent from retrieving Tenant B's documents** (OWASP
LLM Top-10 #1): the tenant filter is applied at the vector store before the LLM
ever sees context. There is no code path that returns cross-tenant chunks. Two
tests and a concurrent load script prove it:

- `tests/unit/test_tenant_isolation.py` — store-level and full-API isolation.
- `scripts/load_test.py` — 3 tenants querying concurrently, asserts zero leakage.

```
$ python scripts/load_test.py --rounds 30
requests:        90
cross-tenant leaks: 0
throughput:      52.6 req/s
PASS: no cross-tenant leakage under concurrent load
```

## Architecture

```
Tenant signs up ─▶ uploads docs ─▶ chunk ─▶ embed ─▶ per-tenant vector namespace
Customer message ─▶ tenant auth (JWT) ─▶ RAG over THIS tenant's KB only
     ─▶ confidence = top cosine score            [deterministic]
     ─▶ score ≥ threshold ? answer (LLM, grounded) : escalate to human queue
     ─▶ escalate ─▶ Escalation row + webhook notify
     ─▶ every turn ─▶ Message + AuditLog (tenant_id + trace_id)
     ─▶ every call ─▶ UsageRecord (tokens, escalated)  ─▶ /usage dashboard
```

## Runs fully offline (no API key)

The default embedder is a deterministic local `HashEmbedder`, and with no LLM key
the agent returns an **extractive** answer from the top chunk. So `docker compose
up` (or `make run`) works with zero secrets — a recruiter can try it immediately.
Set `EMBEDDING_PROVIDER=openai` + `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` for
production-quality embeddings and generated answers.

## Quickstart

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
pytest tests/unit -q            # 12 tests, no external services

# Offline local run:
make run                        # http://localhost:8000  (SQLite + local embedder)
make demo                       # seeds a tenant, shows answer + escalate + usage

# Full stack with pgvector + Postgres + Redis:
docker compose up --build
```

### API

| Method | Path | Purpose |
|---|---|---|
| POST | `/tenants/signup` | Create a tenant; returns a dev bearer token |
| POST | `/documents` | Upload a KB doc (chunked + embedded, tenant-scoped) |
| POST | `/chat` | Ask a question; answers or escalates |
| GET  | `/usage` | Per-tenant calls / tokens / escalation rate |
| GET  | `/health` | Liveness |

Example:

```bash
TOKEN=$(curl -s -X POST localhost:8000/tenants/signup \
  -H 'Content-Type: application/json' \
  -d '{"name":"Acme","escalation_threshold":0.3}' | jq -r .access_token)

curl -X POST localhost:8000/documents -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"title":"Returns","content":"Items can be returned within 30 days for a full refund."}'

curl -X POST localhost:8000/chat -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"message":"How long do I have to return something?","end_user_ref":"cust-1"}'
```

## Deploy live (Render, one blueprint)

The repo ships a [`render.yaml`](./render.yaml) blueprint. To get a public URL:

1. Push to GitHub (already done).
2. Render dashboard → **New → Blueprint** → connect this repo.
3. Render reads `render.yaml`, provisions the **web service + a pgvector
   Postgres**, generates `JWT_SECRET`, and deploys. Every push to `main`
   auto-redeploys.
4. (Optional) In the service's **Environment** tab, add `ANTHROPIC_API_KEY` for
   LLM-generated answers and set `EMBEDDING_PROVIDER=openai` (+ `OPENAI_API_KEY`)
   for production-quality recall. Without them it runs offline (local embedder +
   extractive answers), so the URL works immediately.

Your live docs land at `https://<service>.onrender.com/docs`.

> Free-tier notes: the web service sleeps after ~15 min idle (first request wakes
> it, ~30s cold start) and free Postgres expires after 90 days. Fine for a
> portfolio demo; move to a paid tier for always-on.

## Production notes

- **Confidence & the offline embedder** — the local `HashEmbedder` compresses
  similarity scores, so the per-tenant threshold is phrasing-sensitive. Production
  uses OpenAI embeddings (1536-dim), which separate confident vs off-topic queries
  far more cleanly. Threshold is per-tenant and tunable at signup.
- **Escalation notify** uses the tenant's `escalation_webhook_url`; swap in email
  via the same `app/escalation.py` seam.
- **Usage-based billing** — `UsageRecord` + `/usage` are the metering substrate;
  usage-based pricing is now the standard model for AI features.

## Tech stack

Python 3.12 · FastAPI · LangGraph · pgvector · SQLAlchemy · Celery/Redis ·
structlog · Docker Compose · GitHub Actions · pytest.
