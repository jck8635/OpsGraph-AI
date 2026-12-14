import asyncio

import numpy as np
import pandas as pd
import pytest
import torch
from fastapi.testclient import TestClient
from sklearn.preprocessing import StandardScaler

from backend import main, repository
from backend.knowledge import search
from backend.topology import traverse
from experiments.dataset import FEATURES, ROOT, SERVICES, generate
from experiments.train import Reconstructor, Statistical, inputs, score


def test_data_reproducibility_and_chronology():
    data = generate()
    pd.testing.assert_frame_equal(data, generate())
    train, valid, test = (data[data.split == split] for split in ("train", "validation", "test"))
    assert train.timestamp.max() < valid.timestamp.min() < valid.timestamp.max() < test.timestamp.min()
    assert not train.anomaly.any() and valid.anomaly.any() and test.anomaly.any()
    assert not test[test.scenario == "normal_growth"].anomaly.any()
    assert data.groupby(["timestamp", "service"]).size().max() == 1


def test_scaling_and_sequence_alignment():
    data = generate()
    train = data[data.split == "train"]
    scaler = StandardScaler().fit(train[FEATURES].to_numpy())
    assert np.allclose(scaler.transform(train[FEATURES].to_numpy()).mean(0), 0)
    test = data[data.split == "test"]
    windows, ends = inputs(test, scaler, True)
    assert len(windows) == len(test) - len(SERVICES) * 11
    assert np.allclose(windows[:, -1, :], scaler.transform(ends[FEATURES].to_numpy()))


@pytest.mark.parametrize("recurrent", [False, True])
def test_reconstruction_training_step_and_inference(recurrent):
    torch.set_num_threads(2)
    model = Reconstructor(recurrent)
    values = torch.ones((8, 12, 5) if recurrent else (8, 5))
    optimizer = torch.optim.SGD(model.parameters(), lr=.05)
    before = model(values).detach()
    (model(values) - values).square().mean().backward()
    optimizer.step()
    assert not torch.equal(before, model(values).detach())
    assert np.isfinite(score(model, values)).all()


def test_alert_boundary():
    model = Statistical("Threshold")
    assert list(score(model, np.array([[84, 0, 1, 0, 0], [85, 0, 1, 0, 0]])) >= 1) == [False, True]


def test_bounded_graph_revisits_shorter_route_and_handles_cycles():
    edges = [("a", "b"), ("a", "c"), ("c", "d"), ("d", "b"), ("b", "e"), ("e", "a")]
    expected = {"b": 1, "c": 1, "e": 2, "d": 2}
    assert traverse(edges, "a", 3) == expected
    assert traverse(edges, "a", 3, dfs=True) == expected


def test_retrieval():
    assert search("redis memory eviction", mode="vector")["evidence"][0]["id"] == "memory"
    assert search("Quantum photonic transducer", mode="hybrid")["evidence"] == []
    assert "db" in [row["id"] for row in search("database connection", "frontend", "hybrid")["evidence"]]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(repository, "ROOT", tmp_path)
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("OPSGRAPH_IMPACT_TRANSPORT", "direct")
    monkeypatch.setenv("OLLAMA_TOOL_CALLING", "0")
    repository.detector.cache_clear()
    with TestClient(main.app) as session:
        yield session
    repository.detector.cache_clear()
    repository.metrics.cache_clear()


def test_api_validation_and_signal(client):
    assert client.get("/api/health").json()["status"] == "ok"
    assert len(client.get("/api/services").json()) == 6
    assert client.get("/api/services/fake/metrics").status_code == 422
    assert client.get("/api/services/api/metrics?limit=0").status_code == 422
    assert len(client.get("/api/services/api/metrics?limit=5").json()["rows"]) == 5
    assert client.get("/api/graph/postgres/impact").json()["affected"] == {"api": 1, "frontend": 2}
    assert client.post("/api/analysis", json={"service": "api", "question": " \t"}).status_code == 422


def test_agent_branching_review_and_sse(client, monkeypatch):
    import backend.agent

    monkeypatch.setattr(backend.agent, "readings", lambda *args: {"model": "test", "rows": [{"score": .1, "alert": False}]})
    request = {"service": "api", "question": "check"}
    normal = client.post("/api/analysis", json=request).json()
    assert normal["report"]["provider"] == "mock"
    assert normal["report"]["tools"] == ["get_server_metrics", "detect_anomaly"]
    pending = client.post("/api/analysis", json={**request, "question": "impact", "review": True}).json()
    assert pending["state"] == "review"
    assert "analyze_impact" in pending["report"]["tools"]
    assert len(client.get("/api/history").json()) == 1
    endpoint = "/api/analysis/" + pending["run_id"] + "/review"
    assert client.post(endpoint, json={"approved": True}).json()["state"] == "complete"
    assert client.post(endpoint, json={"approved": True}).status_code == 404
    rejected = client.post("/api/analysis", json={**request, "review": True}).json()
    assert client.post("/api/analysis/" + rejected["run_id"] + "/review", json={"approved": False}).json()["state"] == "rejected"
    assert len(client.get("/api/history").json()) == 2
    stream = client.post("/api/analysis/stream", json=request)
    assert stream.headers["content-type"].startswith("text/event-stream")
    assert '"node": "observe"' in stream.text and '"state": "complete"' in stream.text


def test_provider_timeout(client, monkeypatch):
    import httpx

    import backend.agent

    async def timeout(*args):
        raise httpx.ReadTimeout("private provider detail")

    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setattr(backend.agent, "readings", lambda *args: {"model": "test", "rows": [{"score": .1, "alert": False}]})
    monkeypatch.setattr(backend.agent, "provider_assessment", timeout)
    request = {"service": "api", "question": "check"}
    response = client.post("/api/analysis", json=request)
    assert response.status_code == 504
    assert "응답 시간이 초과" in response.json()["detail"]
    stream = client.post("/api/analysis/stream", json=request)
    assert "응답 시간이 초과" in stream.text
    assert "private provider detail" not in stream.text


def test_provider_drops_candidates_with_unknown_evidence(monkeypatch):
    import asyncio
    import json

    import httpx

    from backend.agent import provider_assessment

    monkeypatch.setenv("LLM_MODEL", "test-model")
    real_client = httpx.AsyncClient

    def respond(request):
        schema = json.loads(request.content)["format"]
        assert schema["$defs"]["Candidate"]["properties"]["evidence_ids"]["items"]["enum"] == ["valid"]
        answer = {"summary": "Original summary", "candidates": [
            {"hypothesis": "Candidate", "evidence_ids": [evidence_id], "next_step": "Check metrics"}
            for evidence_id in ("valid", "unknown")
        ]}
        return httpx.Response(200, json={"message": {"content": json.dumps(answer)}})

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: real_client(transport=httpx.MockTransport(respond), **kwargs))
    result = asyncio.run(provider_assessment("ollama", {"evidence": [{"id": "valid"}]}))
    assert [candidate.evidence_ids for candidate in result.candidates] == [["valid"]]
    assert "제외했습니다" in result.summary


def test_tool_failure_is_sanitized(client, monkeypatch):
    import backend.agent

    def fail(*args):
        raise RuntimeError("secret upstream detail")

    monkeypatch.setattr(backend.agent, "readings", fail)
    response = client.post("/api/analysis", json={"service": "api", "question": "check"})
    assert response.status_code == 502
    assert "secret" not in response.text


@pytest.mark.parametrize(("name", "arguments", "expected"), [
    ("retrieve_incident_evidence", {}, "retrieve"),
    ("retrieve_incident_evidence", {"service": "other"}, "assess"),
    ("unknown_tool", {}, "assess"),
])
def test_ollama_tool_allowlist(monkeypatch, name, arguments, expected):
    import httpx

    from backend.agent import choose_route

    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("LLM_MODEL", "test")
    monkeypatch.setenv("OLLAMA_TOOL_CALLING", "1")
    real_client = httpx.AsyncClient

    def respond(request):
        assert request.url.path == "/api/chat"
        return httpx.Response(200, json={"message": {"tool_calls": [
            {"function": {"name": name, "arguments": arguments}},
        ]}})

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: real_client(transport=httpx.MockTransport(respond), **kwargs))
    state = {"question": "What should I check?", "status": {"peak": {"alert": False}}}
    assert asyncio.run(choose_route(state)) == expected


def test_mcp_stdio_round_trip():
    from backend.mcp_client import call_json

    payload = asyncio.run(call_json("analyze_impact", {"service": "postgres"}))
    assert payload == {"api": 1, "frontend": 2}


@pytest.mark.skipif(not (ROOT / "data/metrics.csv").exists(), reason="Run experiments.dataset first")
def test_mcp_metric_samples():
    from backend.mcp_client import call_json

    payload = asyncio.run(call_json("get_server_metrics", {"service": "api", "count": 60}))
    assert payload["service"] == "api" and len(payload["rows"]) == 60
    assert all(0 <= row["error_rate"] <= 1 for row in payload["rows"])
