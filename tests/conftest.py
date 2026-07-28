"""Test configuration. Point the app at a SQLite DB and a dummy secret *before*
any app module (and its cached settings) is imported, so tests run with no
external Postgres/Redis/LLM dependencies.

Deliberately NO ANTHROPIC/OPENAI key: the support agent falls back to its
offline extractive path, so the full request flow is exercised without any
network calls. Embeddings use the local HashEmbedder; the vector store is the
in-memory backend (SQLite DB url).
"""
from __future__ import annotations

import os

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///./test_supportdb.sqlite")
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("ENVIRONMENT", "dev")
os.environ.setdefault("EMBEDDING_PROVIDER", "local")

# Force-clear provider keys so tests are hermetic: the agent uses its offline
# extractive fallback and makes zero network calls, regardless of the developer's
# shell environment.
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["OPENAI_API_KEY"] = ""
