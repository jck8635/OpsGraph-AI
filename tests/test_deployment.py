import json

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.production import configure_production
from deploy.gateway import app as gateway


def test_demo_auth_and_cors(monkeypatch):
    monkeypatch.setenv("OPSGRAPH_ENV", "production")
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("OPSGRAPH_DEMO_TOKEN", "a" * 32)
    origin = "https://example.vercel.app"
    monkeypatch.setenv("OPSGRAPH_FRONTEND_ORIGIN", origin)
    app = FastAPI()
    configure_production(app)

    @app.get("/api/health")
    @app.get("/api/history")
    def sample():
        return {"status": "ok"}

    client = TestClient(app)
    assert client.get("/api/health").status_code == 200
    response = client.get("/api/history", headers={"Origin": origin})
    assert response.status_code == 401
    assert response.headers["access-control-allow-origin"] == origin
    preflight = client.options("/api/history", headers={
        "Origin": origin, "Access-Control-Request-Method": "GET", "Access-Control-Request-Headers": "Authorization",
    })
    assert preflight.status_code == 200
    approved = client.get("/api/history", headers={"Authorization": "Bearer " + "a" * 32})
    assert approved.status_code == 200 and approved.headers["cache-control"] == "no-store"
    denied_origin = client.get("/api/health", headers={"Origin": "https://other.example"})
    assert "access-control-allow-origin" not in denied_origin.headers


def test_gateway_restricts_requests_and_forwards_structured_output(monkeypatch):
    monkeypatch.setenv("OPSGRAPH_GATEWAY_KEY", "b" * 32)
    monkeypatch.setenv("OPSGRAPH_GATEWAY_MODEL", "qwen3:1.7b")
    real_client = httpx.AsyncClient
    seen = []

    def model(request):
        seen.append(request)
        assert str(request.url) == "http://127.0.0.1:11434/api/chat"
        body = json.loads(request.content)
        assert body["think"] is False and body["options"]["num_ctx"] == 4096
        assert "X-OpsGraph-Gateway-Key" not in request.headers
        return httpx.Response(200, json={"message": {"content": '{"summary":"ok","candidates":[]}'}})

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: real_client(transport=httpx.MockTransport(model), **kwargs))
    client = TestClient(gateway)
    headers = {"X-OpsGraph-Gateway-Key": "b" * 32}
    body = {"model": "qwen3:1.7b", "messages": [{"role": "user", "content": "test"}], "format": {"type": "object"}}
    assert client.post("/api/chat", json=body).status_code == 401
    assert client.post("/api/chat", headers=headers, json={**body, "model": "gemma4:e2b"}).status_code == 400
    assert client.post("/api/chat", headers=headers, json={**body, "tools": []}).status_code == 422
    assert client.post("/api/chat", headers=headers, json={**body, "think": True}).status_code == 400
    assert client.post("/api/chat", headers=headers, content=b"x" * 24001).status_code == 413
    assert client.post("/api/chat", headers=headers, json=body).json() == {
        "message": {"content": '{"summary":"ok","candidates":[]}'}
    }
    assert len(seen) == 1
