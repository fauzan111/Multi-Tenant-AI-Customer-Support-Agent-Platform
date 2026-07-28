"""The headline guarantee, as an executable test: Tenant B can never retrieve
Tenant A's chunks. This is the concrete answer to OWASP LLM Top-10 #1.

Two layers are tested:
1. The vector store itself scopes every search by tenant_id.
2. The full chat API refuses to answer one tenant using another's documents.
"""
from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.main import app
from app.rag.embeddings import HashEmbedder
from app.rag.vector_store import ChunkRecord, InMemoryVectorStore


def test_vector_store_never_crosses_tenants():
    embedder = HashEmbedder()
    store = InMemoryVectorStore()

    secret = "The launch code for Tenant A is ALPHA-9000."
    store.upsert(
        tenant_id="tenant-a",
        records=[ChunkRecord(document_id="d1", chunk_index=0, content=secret,
                             embedding=embedder.embed(secret))],
    )

    # Tenant B searches for exactly Tenant A's content.
    results = store.search(tenant_id="tenant-b", query=embedder.embed("launch code"), top_k=5)
    assert results == []  # no leakage, even for an identical query

    # Tenant A can still find its own.
    own = store.search(tenant_id="tenant-a", query=embedder.embed("launch code"), top_k=5)
    assert own and "ALPHA-9000" in own[0].content


def _signup(client: TestClient, name: str) -> tuple[str, dict]:
    resp = client.post("/tenants/signup", json={"name": name})
    assert resp.status_code == 200
    body = resp.json()
    return body["tenant_id"], {"Authorization": f"Bearer {body['access_token']}"}


def test_chat_api_isolation_end_to_end():
    with TestClient(app) as client:
        _, a_headers = _signup(client, f"acme-{uuid.uuid4()}")
        _, b_headers = _signup(client, f"globex-{uuid.uuid4()}")

        # Tenant A uploads a unique fact.
        secret = ("Our warranty policy: Acme widgets include a 7-year warranty "
                  "covering manufacturing defects. Claims require the order number.")
        r = client.post("/documents", headers=a_headers,
                        json={"title": "Warranty", "content": secret})
        assert r.status_code == 200 and r.json()["chunk_count"] >= 1

        # Tenant B asks about Acme's 7-year warranty. B has NO documents, so the
        # agent must NOT surface A's content and must escalate instead.
        r = client.post("/chat", headers=b_headers,
                        json={"message": "How long is the widget warranty?",
                              "end_user_ref": "cust-1"})
        assert r.status_code == 200
        out = r.json()
        assert out["decision"] == "escalate"
        assert "7-year" not in out["answer"]
        assert "Acme" not in out["answer"]
