"""HTTP contract the Next.js UI depends on, plus the observability endpoints."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app import main
from app.feedback import FeedbackStore


@pytest.fixture
def client(tmp_path, monkeypatch) -> TestClient:
    monkeypatch.setattr(main, "_feedback", FeedbackStore(tmp_path / "feedback.jsonl"))
    monkeypatch.setattr(main, "_metrics", main.RunMetrics(window=50))
    return TestClient(main.app)


def _parse_sse(text: str) -> list[tuple[str, dict]]:
    events = []
    for block in text.replace("\r\n", "\n").split("\n\n"):
        event, data = "message", ""
        for line in block.splitlines():
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data += line[5:].strip()
        if data:
            events.append((event, json.loads(data)))
    return events


def test_health_keeps_existing_fields(client):
    body = client.get("/health").json()
    assert {"status", "app", "mock_llm", "tool_count"} <= body.keys()
    assert body["tool_count"] == 10


def test_incidents_and_assets(client):
    incidents = client.get("/incidents").json()
    assert {i["incident_id"] for i in incidents} == {"INC-1042", "INC-2031", "INC-3005"}
    assert any(a["asset_id"] == "MTR-512" for a in client.get("/assets").json())


def test_rca_returns_report(client):
    r = client.post("/rca", json={"incident_id": "INC-3005", "asset_id": "MTR-512", "description": "burning smell"})
    assert r.status_code == 200
    assert r.json()["safety"]["status"] == "DO_NOT_RESTART"


def test_rca_stream_contract(client):
    payload = {"incident_id": "INC-1042", "asset_id": "PUMP-204", "description": "vibration up", "site": "PLANT-1"}
    with client.stream("POST", "/rca/stream", json=payload) as r:
        assert r.status_code == 200
        events = _parse_sse(r.read().decode())
    types = [e for e, _ in events]
    assert types[0] == "agent_start" and types[-1] == "report_ready"
    assert {"agent_message", "tool_call", "tool_result", "round_complete"} <= set(types)
    report = events[-1][1]
    assert {"top_hypothesis", "safety", "human_review_checklist", "tool_log", "capa_draft"} <= report.keys()


def test_request_validation(client):
    too_long = {"incident_id": "X", "asset_id": "PUMP-204", "description": "x" * 5000}
    assert client.post("/rca", json=too_long).status_code == 422
    assert client.post("/rca", json={"asset_id": "PUMP-204"}).status_code == 422


def test_metrics_aggregate_runs(client):
    for _ in range(2):
        client.post("/rca", json={"incident_id": "INC-3005", "asset_id": "MTR-512", "description": "smoke"})
    m = client.get("/metrics").json()
    assert m["runs_total"] == 2
    assert m["verdicts"] == {"DO_NOT_RESTART": 2}
    assert m["capa_drafted"] == 0 and m["latency_ms"]["p50"] > 0
    assert "feedback" in m and "llm" in m


def test_feedback_loop(client):
    assert client.post("/feedback", json={"incident_id": "INC-1042", "verdict_correct": True}).status_code == 201
    client.post("/feedback", json={"incident_id": "INC-2031", "verdict_correct": False, "hypothesis_correct": True})
    summary = client.get("/feedback/summary").json()
    assert summary == {"count": 2, "verdict_accuracy": 0.5, "hypothesis_accuracy": 1.0}


def test_cors_allows_production_and_preview_origins(client):
    for origin in ("https://opslens-mcp.vercel.app", "https://opslens-mcp-git-feat-x.vercel.app"):
        r = client.options(
            "/rca/stream", headers={"Origin": origin, "Access-Control-Request-Method": "POST"}
        )
        assert r.headers.get("access-control-allow-origin") == origin
