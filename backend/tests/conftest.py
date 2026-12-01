"""Shared pytest fixtures. Run from backend/: `python -m pytest`."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.llm import Completion, LLMClient, ProviderError
from app.orchestrator import Orchestrator
from app.schemas import IncidentRequest
from app.tracing import LLMTracer

DATA = Path(__file__).resolve().parent.parent / "data"


class FakeProvider:
    """Scriptable LLM provider: returns queued responses or raises queued errors."""

    name = "fake"

    def __init__(self, responses: list[str | Exception] | None = None, default: str = "- fake bullet") -> None:
        self.responses = list(responses or [])
        self.default = default
        self.calls: list[dict] = []

    def complete(self, *, model, system, user, max_tokens, json_mode) -> Completion:
        self.calls.append({"model": model, "system": system, "user": user, "json_mode": json_mode})
        item = self.responses.pop(0) if self.responses else self.default
        if isinstance(item, Exception):
            raise item
        return Completion(text=item, input_tokens=10, output_tokens=5)


def make_client(provider, **kwargs) -> LLMClient:
    kwargs.setdefault("default_model", "model-default")
    kwargs.setdefault("sleep", lambda _s: None)
    return LLMClient(provider, kwargs.pop("tracer", LLMTracer()), **kwargs)


@pytest.fixture
def fake_provider_cls():
    return FakeProvider


@pytest.fixture
def retryable_error():
    return ProviderError("503 overloaded", retryable=True)


@pytest.fixture
def demo_incidents() -> dict[str, dict]:
    return {i["incident_id"]: i for i in json.loads((DATA / "demo_incidents.json").read_text(encoding="utf-8"))}


@pytest.fixture
def orchestrator() -> Orchestrator:
    return Orchestrator()


@pytest.fixture
def request_for(demo_incidents):
    def _make(incident_id: str, description: str | None = None) -> IncidentRequest:
        inc = demo_incidents[incident_id]
        return IncidentRequest(
            incident_id=incident_id,
            asset_id=inc["asset_id"],
            description=description if description is not None else inc["description"],
        )

    return _make
