"""LLM layer: routing, retries, structured output, cost, providers."""
from __future__ import annotations

import json

import httpx
import pytest
from conftest import FakeProvider, make_client
from pydantic import BaseModel

from app.config import Settings
from app.llm import ProviderError, build_provider, extract_json
from app.llm.providers import OpenAICompatibleProvider
from app.tracing import LLMTracer


def test_mock_mode_returns_empty_without_tracing():
    tracer = LLMTracer()
    client = make_client(None, tracer=tracer)
    assert not client.available
    assert client.complete("data_agent", "sys", "user") == ""
    assert tracer.spans == []


def test_per_agent_model_routing():
    provider = FakeProvider()
    client = make_client(provider, agent_models={"data_agent": "small-fast"})
    client.complete("data_agent", "s", "u")
    client.complete("synthesis_agent", "s", "u")
    assert [c["model"] for c in provider.calls] == ["small-fast", "model-default"]


def test_retryable_errors_are_retried_with_backoff(retryable_error):
    sleeps: list[float] = []
    tracer = LLMTracer()
    provider = FakeProvider([retryable_error, retryable_error, "ok"])
    client = make_client(provider, tracer=tracer, max_retries=2, backoff_s=0.5, sleep=sleeps.append)
    assert client.complete("data_agent", "s", "u") == "ok"
    assert sleeps == [0.5, 1.0]
    assert tracer.spans[0].attempts == 3 and tracer.spans[0].status == "ok"


def test_retries_are_bounded(retryable_error):
    tracer = LLMTracer()
    client = make_client(FakeProvider([retryable_error] * 5), tracer=tracer, max_retries=2)
    assert client.complete("data_agent", "s", "u") == ""
    assert tracer.spans[0].attempts == 3 and tracer.spans[0].status == "error"


def test_non_retryable_errors_fail_fast():
    provider = FakeProvider([ProviderError("400 bad request", retryable=False), "never"])
    assert make_client(provider).complete("data_agent", "s", "u") == ""
    assert len(provider.calls) == 1


def test_unexpected_exceptions_never_escape():
    tracer = LLMTracer()
    assert make_client(FakeProvider([RuntimeError("sdk bug")]), tracer=tracer).complete("a", "s", "u") == ""
    assert "RuntimeError" in tracer.spans[0].error


class Verdict(BaseModel):
    status: str
    score: int


def test_complete_json_parses_fenced_output():
    provider = FakeProvider(['Sure:\n```json\n{"status": "ok", "score": 4}\n```'])
    result = make_client(provider).complete_json("judge", "s", "u", Verdict)
    assert result == Verdict(status="ok", score=4)
    assert provider.calls[0]["json_mode"] is True


def test_complete_json_repairs_once_then_gives_up():
    provider = FakeProvider(['{"status": "ok"}', '{"status": "ok", "score": 2}'])
    assert make_client(provider).complete_json("judge", "s", "u", Verdict).score == 2
    assert "did not validate" in provider.calls[1]["user"]

    provider = FakeProvider(["not json", "still not json"])
    assert make_client(provider).complete_json("judge", "s", "u", Verdict) is None


def test_extract_json_strips_prose():
    assert json.loads(extract_json('Here you go {"a": 1} thanks')) == {"a": 1}


def test_cost_is_computed_from_pricing():
    tracer = LLMTracer(pricing={"model-default": (3.0, 15.0)})
    make_client(FakeProvider(), tracer=tracer).complete("a", "s", "u")
    # 10 input + 5 output tokens at $3 / $15 per 1M tokens
    assert tracer.summary()["cost_usd"] == pytest.approx((10 * 3 + 5 * 15) / 1_000_000)


def test_trace_log_path_writes_jsonl(tmp_path):
    path = tmp_path / "spans.jsonl"
    make_client(FakeProvider(), tracer=LLMTracer(run_id="r1", log_path=path)).complete("a", "s", "u")
    row = json.loads(path.read_text().strip())
    assert row["run_id"] == "r1" and row["agent"] == "a"


class TestProviderSelection:
    def test_no_credentials_means_mock(self):
        cfg = Settings(_env_file=None, anthropic_api_key=None, llm_base_url=None)
        assert cfg.use_mock_llm and build_provider(cfg) is None

    def test_anthropic_key_keeps_previous_behaviour(self):
        cfg = Settings(_env_file=None, anthropic_api_key="sk-test", anthropic_model="claude-x")
        assert cfg.resolved_provider == "anthropic" and cfg.default_model == "claude-x"

    def test_openai_compatible_for_self_hosted(self):
        cfg = Settings(_env_file=None, anthropic_api_key=None, llm_base_url="http://localhost:8001/v1", llm_model="gemma")
        assert cfg.resolved_provider == "openai_compatible" and cfg.default_model == "gemma"
        assert build_provider(cfg).name == "openai_compatible"

    def test_explicit_provider_without_credentials_is_mock(self):
        cfg = Settings(_env_file=None, anthropic_api_key="sk", llm_provider="openai_compatible", llm_base_url=None)
        assert cfg.use_mock_llm


class TestOpenAICompatibleProvider:
    def _provider(self, handler):
        return OpenAICompatibleProvider("http://llm/v1", "key", 5, transport=httpx.MockTransport(handler))

    def test_request_shape_and_usage(self):
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["url"] = str(request.url)
            seen["auth"] = request.headers["authorization"]
            seen["body"] = json.loads(request.content)
            return httpx.Response(
                200,
                json={
                    "choices": [{"message": {"content": "hello"}}],
                    "usage": {"prompt_tokens": 7, "completion_tokens": 3},
                },
            )

        out = self._provider(handler).complete(model="m", system="s", user="u", max_tokens=50, json_mode=True)
        assert (out.text, out.input_tokens, out.output_tokens) == ("hello", 7, 3)
        assert seen["url"] == "http://llm/v1/chat/completions"
        assert seen["auth"] == "Bearer key"
        assert seen["body"]["response_format"] == {"type": "json_object"}

    @pytest.mark.parametrize(("status", "retryable"), [(429, True), (503, True), (400, False), (401, False)])
    def test_status_codes_map_to_retryability(self, status, retryable):
        provider = self._provider(lambda r: httpx.Response(status, text="err"))
        with pytest.raises(ProviderError) as exc:
            provider.complete(model="m", system="s", user="u", max_tokens=5, json_mode=False)
        assert exc.value.retryable is retryable

    def test_transport_errors_are_retryable(self):
        def handler(request):
            raise httpx.ConnectError("refused")

        with pytest.raises(ProviderError) as exc:
            self._provider(handler).complete(model="m", system="s", user="u", max_tokens=5, json_mode=False)
        assert exc.value.retryable
