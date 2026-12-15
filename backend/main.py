import asyncio
import json
import logging
import os
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4

from dotenv import load_dotenv
from fastapi import APIRouter, FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse
from langgraph.types import Command
from pydantic import BaseModel, Field

from backend.agent import ProviderTimeout, workflow
from backend.knowledge import graph_driver, search
from backend.production import configure_production
from backend.repository import history, readings
from backend.topology import DEPENDENCIES, SERVICES, impact
from experiments.dataset import ROOT

load_dotenv()
logger = logging.getLogger("opsgraph")
PROVIDER_TIMEOUT_MESSAGE = "AI 모델의 응답 시간이 초과됐습니다. 잠시 후 다시 시도해 주세요."
app = FastAPI(title="OpsGraph AI")
configure_production(app)
api = APIRouter(prefix="/api")
graph = workflow()
Service = Literal["frontend", "api", "postgres", "redis", "ai", "llm"]
Mode = Literal["vector", "graph", "hybrid"]


class AnalysisRequest(BaseModel):
    service: Service
    question: str = Field(min_length=1, max_length=600, pattern=r"\S")
    review: bool = False
    language: Literal["ko", "en"] = "ko"


class Approval(BaseModel):
    approved: bool


class HealthResponse(BaseModel):
    status: Literal["ok"]
    data: Literal["synthetic"]


class MetricRow(BaseModel):
    timestamp: datetime
    cpu: float = Field(ge=0, le=100)
    memory: float = Field(ge=0, le=100)
    latency: float = Field(ge=0)
    error_rate: float = Field(ge=0, le=1)
    requests: float = Field(ge=0)
    score: float
    alert: bool


class ServiceStatus(MetricRow):
    id: Service


class MetricsResponse(BaseModel):
    model: str
    threshold: float
    rows: list[MetricRow]


class AnomalyResponse(BaseModel):
    model: str
    threshold: float
    alerts: list[MetricRow]


class TopologyResponse(BaseModel):
    nodes: list[Service]
    edges: list[tuple[Service, Service]]


class ImpactResponse(BaseModel):
    source: Service
    affected: dict[Service, int]


class Evidence(BaseModel):
    id: str
    service: Service
    kind: str
    title: str
    text: str
    graph_hops: int | None


class SearchResponse(BaseModel):
    mode: Mode
    graph_backend: Literal["neo4j", "in-memory"] | None
    evidence: list[Evidence]


@api.get("/health", response_model=HealthResponse)
def health():
    return {"status": "ok", "data": "synthetic"}


@api.get("/ready")
def ready():
    try:
        graph_db = graph_driver()
        if graph_db:
            graph_db.execute_query("RETURN 1", database_=os.getenv("NEO4J_DATABASE") or None)
        if not readings("postgres", 1)["rows"]:
            raise RuntimeError("No telemetry")
    except Exception as error:
        logger.warning("Readiness failed (%s)", type(error).__name__)
        raise HTTPException(503, "Service is not ready.") from None
    return {"status": "ready"}

@api.get("/services", response_model=list[ServiceStatus])
def services():
    return [{"id": service, **readings(service, 60)["rows"][-1]} for service in SERVICES]


@api.get("/services/{service}/metrics", response_model=MetricsResponse)
def metrics(service: Service, limit: int = Query(60, ge=1, le=700)):
    return readings(service, limit)


@api.get("/services/{service}/anomaly", response_model=AnomalyResponse)
def anomaly(service: Service):
    data = readings(service, 60)
    return {"model": data["model"], "threshold": data["threshold"],
            "alerts": [row for row in data["rows"] if row["alert"]]}


@api.get("/graph", response_model=TopologyResponse)
def topology():
    return {"nodes": SERVICES, "edges": DEPENDENCIES}


@api.get("/graph/{service}/impact", response_model=ImpactResponse)
def inspect_impact(service: Service, depth: int = Query(5, ge=1, le=5)):
    return {"source": service, "affected": impact(service, depth)}


@api.get("/search", response_model=SearchResponse)
def retrieve(query: str = Query(min_length=1, max_length=600), service: Service | None = None, mode: Mode = "hybrid"):
    try:
        return search(query, service, mode)
    except Exception as error:
        logger.warning("Knowledge retrieval failed (%s)", type(error).__name__)
        raise HTTPException(502, "Knowledge retrieval failed. Check graph configuration.") from None


@api.get("/experiments/{name}")
def experiment(name: Literal["models", "rag", "rag-answers", "database", "algorithms", "agent", "performance"]):
    path = ROOT / f"docs/experiment-results/{name}.json"
    return {"status": "measured", "data": json.loads(path.read_text(encoding="utf-8"))} if path.exists() else {
        "status": "pending", "data": None,
    }


@api.get("/history")
def reports():
    return history()


async def execute(value, config):
    try:
        result = await asyncio.wait_for(graph.ainvoke(value, config), 100)
        return await finalize(result, config)
    except HTTPException:
        raise
    except ProviderTimeout:
        logger.warning("Analysis provider timed out")
        raise HTTPException(504, PROVIDER_TIMEOUT_MESSAGE) from None
    except Exception as error:
        logger.warning("Analysis failed (%s)", type(error).__name__)
        raise HTTPException(502, "Analysis failed. Check tool and provider configuration.") from None


async def finalize(result, config):
    run_id = config["configurable"]["thread_id"]
    if result.get("__interrupt__"):
        return {"state": "review", "run_id": run_id, "report": result["report"]}
    if not result.get("approved"):
        return {"state": "rejected", "run_id": run_id}
    report = {**result["report"], "created_at": datetime.now(UTC).isoformat()}
    await asyncio.to_thread(history, report)
    return {"state": "complete", "run_id": run_id, "report": report}


@api.post("/analysis")
async def analyze(value: AnalysisRequest):
    return await execute(value.model_dump(), {"configurable": {"thread_id": str(uuid4())}})


@api.post("/analysis/stream")
async def stream_analysis(value: AnalysisRequest):
    async def events():
        config = {"configurable": {"thread_id": str(uuid4())}}
        result = {}
        try:
            async with asyncio.timeout(100):
                async for patch in graph.astream(value.model_dump(), config, stream_mode="updates"):
                    for node, update in patch.items():
                        if node == "__interrupt__":
                            result[node] = update
                        else:
                            result.update(update)
                        yield f"data: {json.dumps({'node': node}, ensure_ascii=False)}\n\n"
                final = await finalize(result, config)
                yield f"data: {json.dumps({'result': final}, default=str, ensure_ascii=False)}\n\n"
        except ProviderTimeout:
            logger.warning("Streaming analysis provider timed out")
            yield f"data: {json.dumps({'error': PROVIDER_TIMEOUT_MESSAGE}, ensure_ascii=False)}\n\n"
        except Exception as error:
            logger.warning("Streaming analysis failed (%s)", type(error).__name__)
            yield 'data: {"error":"Analysis failed. Check tool and provider configuration."}\n\n'

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


review_lock = asyncio.Lock()


@api.post("/analysis/{run_id}/review")
async def approve(run_id: UUID, value: Approval):
    config = {"configurable": {"thread_id": str(run_id)}}
    async with review_lock:
        snapshot = await graph.aget_state(config)
        if not snapshot.interrupts:
            raise HTTPException(404, "No pending review for this run.")
        return await execute(Command(resume=value.approved), config)


app.include_router(api)
