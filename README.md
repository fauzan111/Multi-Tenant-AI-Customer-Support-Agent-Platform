# Multi-Tenant AI Support Agent

**One support agent, many businesses. Each one gets answers only from its own documents, and a human takes over when the agent isn't sure.**

[![CI](https://github.com/fauzan111/Multi-Tenant-AI-Customer-Support-Agent-Platform/actions/workflows/ci.yml/badge.svg)](https://github.com/fauzan111/Multi-Tenant-AI-Customer-Support-Agent-Platform/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

![Acme gets an answer from its returns policy. Globex asks the same question, has no documents, and is sent to a human](docs/demo.gif)

*Acme uploads its policies and gets an answer about returns. Globex asks the same question, but Acme's documents are invisible to it, so the question goes to a human. Recorded in offline mode, with no API key.*

| Check | Result |
|---|---|
| Cross-tenant leaks, 3 tenants querying at once | **0 in 90 requests** |
| Unit tests | **12 passing**, no external services needed |
| API keys needed to try it | **None** |

## Key features

- **Isolation in the storage layer.** Every vector search is filtered by `tenant_id` before the LLM sees any context, so it doesn't depend on a prompt.
- **Code decides when to answer.** The retrieval score is compared with a threshold each tenant sets. Below it, the question goes to a human queue and an optional webhook.
- **Usage metering.** Calls, tokens and escalation rate are tracked per tenant, ready for usage-based billing.
- **Audit log.** Each chat turn is recorded with a tenant ID and trace ID.
- **Runs offline.** Without an LLM key, it returns the best matching passage instead of a generated answer.

## How it works

```mermaid
flowchart LR
    Q[Customer question] --> A[Tenant auth<br/>JWT]
    A --> R[Search this tenant's<br/>documents only]
    R --> D{Score above<br/>threshold?}
    D -->|yes| L[LLM writes a<br/>grounded answer]
    D -->|no| H[Human queue<br/>+ webhook]
    L --> U[Audit log + usage]
    H --> U
```

## Tech stack

**Agent:** LangGraph, Anthropic or OpenAI · **API:** FastAPI, Pydantic · **Data:** PostgreSQL, pgvector, SQLAlchemy · **Ops:** Docker Compose, GitHub Actions, structlog

## Setup

You need Python 3.12.

```bash
git clone https://github.com/fauzan111/Multi-Tenant-AI-Customer-Support-Agent-Platform.git
cd Multi-Tenant-AI-Customer-Support-Agent-Platform
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
make run
```

Open http://localhost:8000, click **Create tenant & sign in**, then **Seed sample**, and ask about returns. The API docs are at `/docs`.

**With Postgres and pgvector** (also the easiest route on Windows):

```bash
docker compose up --build
```

**Generated answers:** set `ANTHROPIC_API_KEY`. For better retrieval, set `EMBEDDING_PROVIDER=openai` and `OPENAI_API_KEY`. All settings are in [`.env.example`](.env.example).

**Check the results yourself:**

```bash
make test       # 12 unit tests
make loadtest   # isolation under concurrent load, with the server running
```

<details>
<summary><b>API reference</b></summary>

| Method | Path | Purpose |
|---|---|---|
| POST | `/tenants/signup` | Create a tenant and get a development token |
| POST | `/documents` | Add a document to the tenant's knowledge base |
| POST | `/chat` | Ask a question; returns an answer or an escalation |
| GET | `/usage` | Calls, tokens and escalation rate for the tenant |
| GET | `/health` | Health check |

</details>

## Limits

- The leak test ran in offline mode with the in-memory vector store. The pgvector store applies the same filter in SQL.
- The offline embedder matches words more than meaning, so rephrased questions may be escalated. OpenAI embeddings are the option for real use.
- Signup is open and returns a development token. It needs real authentication before production.

## Roadmap

- [x] Tenant isolation, escalation, usage metering, web console
- [ ] Measure answer quality on a fixed question set in CI
- [ ] Run the leak test against pgvector in CI
- [ ] Add real authentication and token expiry
- [ ] Process large document uploads in background workers

## License

[MIT](LICENSE)
