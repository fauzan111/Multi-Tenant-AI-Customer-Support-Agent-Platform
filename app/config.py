"""Application settings, loaded from environment. Single source of truth."""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- App ---
    app_name: str = "support-agent-platform"
    environment: Literal["dev", "staging", "prod"] = "dev"
    log_level: str = "INFO"

    # --- Database (multi-tenant; every row is tenant-scoped) ---
    database_url: str = "postgresql+psycopg2://agent:agent@localhost:5432/agentdb"

    # --- Async workers ---
    redis_url: str = "redis://localhost:6379/0"

    # --- LLM (provider-agnostic client) ---
    llm_provider: Literal["anthropic", "openai"] = "anthropic"
    llm_model: str = "claude-opus-4-8"
    anthropic_api_key: str = ""
    openai_api_key: str = ""

    # --- Embeddings (own abstraction; Anthropic has no embeddings API) ---
    # "local" = deterministic offline HashEmbedder (no key, great for demos).
    embedding_provider: Literal["local", "openai"] = "local"

    # --- RAG / support agent ---
    # Below this cosine similarity on the best retrieved chunk, escalate to human.
    default_escalation_threshold: float = 0.35
    retrieval_top_k: int = 4

    # --- Auth ---
    jwt_secret: str = "dev-only-change-me"
    jwt_algorithm: str = "HS256"


@lru_cache
def get_settings() -> Settings:
    return Settings()
