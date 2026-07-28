"""LangGraph support agent.

Flow: **retrieve** (tenant-scoped RAG) -> **decide** (deterministic confidence
gate) -> **answer** (LLM, grounded) *or* **escalate** (human handoff).

Hybrid-execution in action: the *decision to answer or escalate* is made by
deterministic code comparing retrieval confidence to a threshold — never by the
LLM guessing whether it knows. The LLM's only job is to phrase a grounded answer
when the code has already decided retrieval is strong enough. Offline (no LLM
key) the answer node falls back to extracting the best chunk, so the product
still demos end-to-end.
"""
from __future__ import annotations

from typing import Literal, TypedDict

from langgraph.graph import END, StateGraph

from app.llm.client import LLMClient
from app.rag.embeddings import Embedder
from app.rag.vector_store import SearchResult, VectorStore

_SYSTEM = (
    "You are a customer-support assistant. Answer ONLY from the provided context. "
    "If the context does not contain the answer, say you are not sure. Be concise."
)


class SupportState(TypedDict, total=False):
    tenant_id: str
    question: str
    threshold: float
    top_k: int
    retrieved: list[SearchResult]
    confidence: float
    decision: Literal["answer", "escalate"]
    answer: str
    answered_by: Literal["llm", "code"]  # "code" == extractive offline fallback


def _retrieve_node(state: SupportState, store: VectorStore, embedder: Embedder) -> SupportState:
    query_vec = embedder.embed(state["question"])
    results = store.search(
        tenant_id=state["tenant_id"], query=query_vec, top_k=state.get("top_k", 4)
    )
    confidence = results[0].score if results else 0.0
    return {**state, "retrieved": results, "confidence": confidence}


def _decide_node(state: SupportState) -> SupportState:
    # Deterministic gate. The model does not decide whether it's confident.
    decision = "answer" if state.get("confidence", 0.0) >= state["threshold"] else "escalate"
    return {**state, "decision": decision}


def _route(state: SupportState) -> str:
    return state["decision"]


def _answer_node(state: SupportState, llm: LLMClient | None) -> SupportState:
    context = "\n\n---\n\n".join(r.content for r in state.get("retrieved", []))
    if llm is None:
        # Offline fallback: extractive answer from the top chunk.
        top = state["retrieved"][0].content if state.get("retrieved") else ""
        return {**state, "answer": top, "answered_by": "code"}
    resp = llm.complete(
        system=_SYSTEM,
        prompt=f"Context:\n{context}\n\nCustomer question: {state['question']}",
        max_tokens=512,
    )
    return {**state, "answer": resp.text.strip(), "answered_by": "llm"}


def _escalate_node(state: SupportState) -> SupportState:
    # Terminal for the agent; the API creates the human-queue entry + notifies.
    return {**state, "answer": "", "answered_by": "code"}


def build_support_graph(
    *, store: VectorStore, embedder: Embedder, llm: LLMClient | None
):
    graph = StateGraph(SupportState)
    graph.add_node("retrieve", lambda s: _retrieve_node(s, store, embedder))
    graph.add_node("decide", _decide_node)
    # Node name "generate" (not "answer") to avoid colliding with the "answer"
    # state key — LangGraph forbids a node sharing a name with a channel.
    graph.add_node("generate", lambda s: _answer_node(s, llm))
    graph.add_node("escalate", _escalate_node)

    graph.set_entry_point("retrieve")
    graph.add_edge("retrieve", "decide")
    graph.add_conditional_edges("decide", _route, {"answer": "generate", "escalate": "escalate"})
    graph.add_edge("generate", END)
    graph.add_edge("escalate", END)
    return graph.compile()
