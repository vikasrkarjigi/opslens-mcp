"""Provider-agnostic LLM client used by every agent.

Responsibilities, in one place so every provider behaves the same:

  * model routing: each agent can run on its own model (cheap and fast for
    fact extraction, stronger for hypothesis and synthesis);
  * retries with exponential backoff on timeouts, 429s and 5xxs;
  * tracing: one span per call with tokens, latency, cost and attempts;
  * structured output: `complete_json` validates against a Pydantic model
    and makes one repair attempt before giving up;
  * graceful degradation: failures return "" / None so agents fall back to
    deterministic reasoning instead of surfacing an error as content.
"""
from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from ..tracing import LLMTracer
from .providers import LLMProvider, ProviderError

T = TypeVar("T", bound=BaseModel)

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def extract_json(text: str) -> str:
    """Strip code fences and surrounding prose from a model's JSON answer."""
    text = _FENCE.sub("", text.strip())
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if start != -1 and end > start else text


class LLMClient:
    def __init__(
        self,
        provider: LLMProvider | None,
        tracer: LLMTracer,
        *,
        default_model: str,
        agent_models: dict[str, str] | None = None,
        max_tokens: int = 600,
        max_retries: int = 2,
        backoff_s: float = 0.5,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.provider = provider
        self.tracer = tracer
        self.default_model = default_model
        self.agent_models = agent_models or {}
        self.max_tokens = max_tokens
        self.max_retries = max_retries
        self.backoff_s = backoff_s
        self._sleep = sleep

    @property
    def available(self) -> bool:
        return self.provider is not None

    def model_for(self, agent: str) -> str:
        return self.agent_models.get(agent, self.default_model)

    def complete(self, agent: str, system: str, user: str, *, json_mode: bool = False) -> str:
        """Single-turn call, traced and retried. Returns "" on mock or failure."""
        if self.provider is None:
            return ""
        model = self.model_for(agent)
        with self.tracer.span(agent=agent, model=model, provider=self.provider.name) as span:
            for attempt in range(self.max_retries + 1):
                span.attempts = attempt + 1
                try:
                    out = self.provider.complete(
                        model=model, system=system, user=user, max_tokens=self.max_tokens, json_mode=json_mode
                    )
                except ProviderError as e:
                    span.error = str(e)[:300]
                    if e.retryable and attempt < self.max_retries:
                        self._sleep(self.backoff_s * 2**attempt)
                        continue
                    span.status = "error"
                    return ""
                except Exception as e:  # unexpected SDK/transport bug: never crash a run
                    span.status = "error"
                    span.error = f"{type(e).__name__}: {e}"[:300]
                    return ""
                span.status = "ok"
                span.error = None
                span.input_tokens += out.input_tokens
                span.output_tokens += out.output_tokens
                return out.text
        return ""  # pragma: no cover - loop always returns

    def complete_json(self, agent: str, system: str, user: str, schema: type[T]) -> T | None:
        """Ask for JSON matching `schema`. One repair attempt, then None."""
        prompt = f"{user}\n\nJSON schema to follow:\n{json.dumps(schema.model_json_schema())}"
        for _ in range(2):
            text = self.complete(agent, system, prompt, json_mode=True)
            if not text:
                return None
            try:
                return schema.model_validate_json(extract_json(text))
            except ValidationError as e:
                prompt = (
                    f"{user}\n\nYour previous answer did not validate:\n{str(e)[:800]}\n"
                    f"Return corrected JSON matching this schema:\n{json.dumps(schema.model_json_schema())}"
                )
        return None
