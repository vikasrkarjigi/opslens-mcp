"""LLM provider adapters.

Two adapters cover every model OpsLens can run on:

  AnthropicProvider         Claude via the official SDK.
  OpenAICompatibleProvider  any `/chat/completions` endpoint: OpenAI,
                            OpenRouter, DeepSeek, Moonshot, Gemini's OpenAI
                            endpoint, or a self-hosted model behind vLLM,
                            Ollama or Hugging Face TGI.

Adapters do one thing: send a single-turn request and return text plus
token usage. Retries, tracing and model routing live in `LLMClient`, so
every provider gets identical reliability behaviour.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import httpx

from ..config import Settings

_JSON_INSTRUCTION = "Respond with a single JSON object only. No prose, no code fences."


@dataclass
class Completion:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0


class ProviderError(Exception):
    """A failed provider call. `retryable` marks timeouts, 429s and 5xxs."""

    def __init__(self, message: str, retryable: bool) -> None:
        super().__init__(message)
        self.retryable = retryable


class LLMProvider(Protocol):
    name: str

    def complete(self, *, model: str, system: str, user: str, max_tokens: int, json_mode: bool) -> Completion: ...


def _retryable_status(code: int) -> bool:
    return code == 429 or code >= 500


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, api_key: str, timeout_s: float) -> None:
        import anthropic

        self._anthropic = anthropic
        # SDK retries are disabled so LLMClient owns the retry policy.
        self._client = anthropic.Anthropic(api_key=api_key, timeout=timeout_s, max_retries=0)

    def complete(self, *, model: str, system: str, user: str, max_tokens: int, json_mode: bool) -> Completion:
        if json_mode:
            system = f"{system}\n\n{_JSON_INSTRUCTION}"
        try:
            msg = self._client.messages.create(
                model=model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
        except self._anthropic.APIStatusError as e:
            raise ProviderError(f"anthropic {e.status_code}: {e.message}", _retryable_status(e.status_code)) from e
        except (self._anthropic.APIConnectionError, self._anthropic.APITimeoutError) as e:
            raise ProviderError(f"anthropic connection error: {e}", retryable=True) from e
        usage = getattr(msg, "usage", None)
        return Completion(
            text="".join(getattr(b, "text", "") for b in msg.content),
            input_tokens=int(getattr(usage, "input_tokens", 0) or 0),
            output_tokens=int(getattr(usage, "output_tokens", 0) or 0),
        )


class OpenAICompatibleProvider:
    name = "openai_compatible"

    def __init__(
        self,
        base_url: str,
        api_key: str | None,
        timeout_s: float,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"), headers=headers, timeout=timeout_s, transport=transport
        )

    def complete(self, *, model: str, system: str, user: str, max_tokens: int, json_mode: bool) -> Completion:
        body: dict = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
            body["messages"][0]["content"] = f"{system}\n\n{_JSON_INSTRUCTION}"
        try:
            r = self._client.post("/chat/completions", json=body)
        except httpx.TransportError as e:
            raise ProviderError(f"openai_compatible transport error: {e}", retryable=True) from e
        if r.status_code >= 400:
            raise ProviderError(
                f"openai_compatible {r.status_code}: {r.text[:200]}", _retryable_status(r.status_code)
            )
        data = r.json()
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as e:
            raise ProviderError(f"openai_compatible malformed response: {str(data)[:200]}", False) from e
        usage = data.get("usage") or {}
        return Completion(
            text=text,
            input_tokens=int(usage.get("prompt_tokens", 0) or 0),
            output_tokens=int(usage.get("completion_tokens", 0) or 0),
        )


def build_provider(cfg: Settings) -> LLMProvider | None:
    """Return the configured provider, or None for deterministic mode."""
    provider = cfg.resolved_provider
    try:
        if provider == "anthropic":
            return AnthropicProvider(cfg.anthropic_api_key or "", cfg.llm_timeout_s)
        if provider == "openai_compatible":
            return OpenAICompatibleProvider(cfg.llm_base_url or "", cfg.llm_api_key, cfg.llm_timeout_s)
    except Exception:
        # A broken SDK install must degrade to deterministic mode, not crash boot.
        return None
    return None
