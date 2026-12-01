"""Application configuration loaded from environment variables / .env file.

Every new setting defaults to the previous behaviour, so an existing
deployment that only sets ANTHROPIC_API_KEY / ANTHROPIC_MODEL runs exactly
as before.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"

ProviderName = Literal["anthropic", "openai_compatible"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "OpsLens MCP"
    environment: str = Field(default="dev")

    # --- LLM provider -------------------------------------------------------
    # Anthropic (default provider when ANTHROPIC_API_KEY is set).
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-sonnet-5-5"

    # Any OpenAI-compatible chat completions endpoint: OpenAI, OpenRouter,
    # DeepSeek, Moonshot, Gemini's OpenAI endpoint, or a self-hosted model
    # served by vLLM / Ollama / Hugging Face TGI.
    llm_provider: ProviderName | None = None  # None = auto-detect
    llm_base_url: str | None = None  # e.g. http://localhost:8001/v1
    llm_api_key: str | None = None
    llm_model: str | None = None

    # Per-agent model routing, e.g. {"data_agent": "claude-haiku-5-5"}.
    # Agents not listed use the provider's default model.
    llm_agent_models: dict[str, str] = {}
    # USD per 1M tokens, e.g. {"claude-sonnet-5-5": [3.0, 15.0]}. Used only to
    # report cost in traces; models without a price report cost 0.
    llm_pricing: dict[str, tuple[float, float]] = {}
    llm_max_tokens: int = 600
    llm_timeout_s: float = 30.0
    llm_max_retries: int = 2

    # --- MCP ----------------------------------------------------------------
    mcp_server_command: str = "python"
    mcp_server_args: list[str] = ["-m", "mcp_server.server"]

    # --- CORS ---------------------------------------------------------------
    # Exact origins (local dev + the production Vercel domain).
    cors_origins: list[str] = [
        "http://localhost:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3000",
        "https://opslens-mcp.vercel.app",
    ]
    # Regex to also allow every Vercel preview deployment URL
    # (e.g. https://opslens-mcp-git-feature-username.vercel.app).
    # Starlette's CORSMiddleware does not glob `allow_origins`, so we hand it
    # this pattern via `allow_origin_regex` instead.
    cors_origin_regex: str = r"https://.*\.vercel\.app"

    # --- Orchestrator -------------------------------------------------------
    max_debate_rounds: int = 2

    # --- Safety Gateway caps on draft purchase requisitions -----------------
    requisition_max_qty_per_line: int = 10
    requisition_cost_cap_usd: float = 5000.0

    # --- Observability ------------------------------------------------------
    metrics_window: int = 200  # recent runs kept in memory for /metrics
    feedback_path: Path = DATA_DIR / "feedback.jsonl"
    trace_log_path: Path | None = None  # append every LLM span as JSONL when set

    @property
    def resolved_provider(self) -> ProviderName | None:
        """The provider to use, or None for deterministic (mock) mode."""
        if self.llm_provider == "anthropic":
            return "anthropic" if self.anthropic_api_key else None
        if self.llm_provider == "openai_compatible":
            return "openai_compatible" if self.llm_base_url else None
        if self.anthropic_api_key:
            return "anthropic"
        if self.llm_base_url:
            return "openai_compatible"
        return None

    @property
    def default_model(self) -> str:
        if self.resolved_provider == "openai_compatible":
            return self.llm_model or "default"
        return self.llm_model or self.anthropic_model

    @property
    def use_mock_llm(self) -> bool:
        return self.resolved_provider is None


settings = Settings()
os.environ.setdefault("OPSLENS_DATA_DIR", str(DATA_DIR))
