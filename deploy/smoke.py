import argparse
import asyncio
import os

import httpx


def api_checks(origin):
    token = os.environ["OPSGRAPH_DEMO_TOKEN"]
    frontend = os.environ["OPSGRAPH_FRONTEND_ORIGIN"]
    with httpx.Client(base_url=origin, timeout=110) as client:
        assert client.get("/api/health").json()["status"] == "ok"
        assert client.get("/api/ready").json()["status"] == "ready"
        assert client.get("/api/history").status_code == 401
        preflight = client.options("/api/analysis/stream", headers={
            "Origin": frontend, "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        })
        assert preflight.is_success and preflight.headers.get("access-control-allow-origin") == frontend
        client.headers["Authorization"] = "Bearer " + token
        metrics = client.get("/api/services/postgres/metrics?limit=2").json()
        assert metrics["model"] == "LOF" and len(metrics["rows"]) == 2
        assert client.get("/api/graph/postgres/impact").json()["affected"] == {"api": 1, "frontend": 2}
        search = client.get("/api/search", params={"query": "connection delay", "service": "postgres", "mode": "graph"})
        assert search.json()["graph_backend"] == "neo4j" and search.json()["evidence"]
    print("API readiness, demo authentication, CORS, model and Neo4j verified.", flush=True)


async def ollama_check():
    from backend.agent import provider_assessment

    with httpx.Client(timeout=15, follow_redirects=False) as client:
        # A valid gateway key with an invalid body would otherwise reach the
        # gateway and return 422. This distinguishes Access from gateway auth.
        response = client.post(os.environ["OLLAMA_URL"] + "/api/chat", json={}, headers={
            "X-OpsGraph-Gateway-Key": os.environ["OPSGRAPH_GATEWAY_KEY"],
        })
        assert response.status_code in {302, 303, 401, 403}, "Cloudflare Access did not block the unauthenticated request"
    result = await provider_assessment("ollama", {
        "question": "한국어로 확인 불가 상태를 한 문장으로 답해 주세요.",
        "language": "ko", "evidence": [],
    })
    assert result.summary and not result.candidates
    print("Protected Ollama gateway and schema-compatible response verified.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--origin", default="http://127.0.0.1:8000")
    parser.add_argument("--ollama", action="store_true")
    args = parser.parse_args()
    api_checks(args.origin)
    if args.ollama:
        asyncio.run(ollama_check())
