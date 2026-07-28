"""End-to-end happy path: signup -> upload -> confident answer -> usage metered."""
from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.agents.support_graph import build_support_graph
from app.main import app
from app.rag.embeddings import HashEmbedder
from app.rag.vector_store import ChunkRecord, InMemoryVectorStore


def test_graph_answers_when_confident_offline():
    """With no LLM, a strong retrieval match returns an extractive answer."""
    embedder = HashEmbedder()
    store = InMemoryVectorStore()
    fact = "To reset your password, click 'Forgot password' on the login screen."
    store.upsert(
        tenant_id="t1",
        records=[ChunkRecord(document_id="d1", chunk_index=0, content=fact,
                             embedding=embedder.embed(fact))],
    )
    graph = build_support_graph(store=store, embedder=embedder, llm=None)
    # Identical query -> cosine 1.0 -> above threshold -> answer.
    final = graph.invoke({"tenant_id": "t1", "question": fact, "threshold": 0.35, "top_k": 4})
    assert final["decision"] == "answer"
    assert final["answered_by"] == "code"  # offline extractive fallback
    assert "Forgot password" in final["answer"]


def test_api_flow_answer_and_usage():
    with TestClient(app) as client:
        # Low threshold so the offline HashEmbedder match clears the bar.
        r = client.post("/tenants/signup",
                        json={"name": f"shop-{uuid.uuid4()}", "escalation_threshold": 0.05})
        body = r.json()
        headers = {"Authorization": f"Bearer {body['access_token']}"}

        content = ("Shipping: standard orders arrive in 3-5 business days. "
                   "Express shipping arrives next business day.")
        client.post("/documents", headers=headers,
                    json={"title": "Shipping", "content": content})

        chat = client.post("/chat", headers=headers,
                           json={"message": "How many business days is standard shipping?",
                                 "end_user_ref": "buyer-7"})
        assert chat.status_code == 200
        assert chat.json()["decision"] == "answer"

        usage = client.get("/usage", headers=headers).json()
        assert usage["calls"] >= 1  # ingest + chat both metered
        assert usage["tokens"] > 0
