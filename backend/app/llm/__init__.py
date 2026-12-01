"""Provider-agnostic LLM layer: adapters, routing, retries, structured output."""
from __future__ import annotations

from ..config import Settings, settings
from ..tracing import LLMTracer
from .client import LLMClient, extract_json
from .providers import Completion, LLMProvider, ProviderError, build_provider

_provider: LLMProvider | None = None
_provider_built = False


def get_provider(cfg: Settings = settings) -> LLMProvider | None:
    """Process-wide provider (holds the HTTP connection pool). Built lazily."""
    global _provider, _provider_built
    if not _provider_built:
        _provider = build_provider(cfg)
        _provider_built = True
    return _provider


def build_llm_client(tracer: LLMTracer, cfg: Settings = settings) -> LLMClient:
    """A per-run client: shared provider, run-scoped tracer."""
    return LLMClient(
        get_provider(cfg),
        tracer,
        default_model=cfg.default_model,
        agent_models=cfg.llm_agent_models,
        max_tokens=cfg.llm_max_tokens,
        max_retries=cfg.llm_max_retries,
    )


__all__ = [
    "Completion",
    "LLMClient",
    "LLMProvider",
    "ProviderError",
    "build_llm_client",
    "build_provider",
    "extract_json",
    "get_provider",
]
