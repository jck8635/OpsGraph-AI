import argparse
import asyncio
import json
import os
from statistics import median
from time import perf_counter
from uuid import uuid4

import numpy as np
import psycopg
from dotenv import load_dotenv
from neo4j import GraphDatabase

from backend.agent import plain, workflow
from backend.knowledge import DOCUMENTS, search
from backend.topology import traverse
from experiments.dataset import ROOT

QUESTIONS = [
    ("manual", "redis memory leak eviction counters", "redis", {"memory"}),
    ("dependency", "What runbook covers the API database dependency?", "api", {"db"}),
    ("impact", "Frontend downstream PostgreSQL connection issues and historical log", "frontend", {"db", "db-log"}),
    ("multi_hop", "Frontend transitively reaches gradual LLM latency evidence", "frontend", {"gradual"}),
    ("history", "Historical LLM latency growing over an hour", "llm", {"gradual"}),
    ("compound", "Compound degradation with downstream timeouts and Redis memory", "ai", {"compound", "memory"}),
    ("unknown", "Quantum photonic transducer", None, set()),
    ("unknown_with_service", "Quantum photonic transducer", "api", set()),
]

CTE = """
WITH RECURSIVE walk(id, hops) AS (
  SELECT %s::integer, 0
  UNION
  SELECT edge.target, walk.hops + 1
  FROM walk JOIN benchmark_edges edge ON edge.source = walk.id
  WHERE walk.hops < %s
)
SELECT id, min(hops) FROM walk WHERE id <> %s GROUP BY id
"""
CYPHER = """
MATCH path=(n:OpsGraphBenchmarkService {benchmark_key:$root_key})-[:BENCH_DEPENDS_ON*1..5]->(m:OpsGraphBenchmarkService)
WHERE length(path) <= $depth AND m <> n
RETURN m.id AS id, min(length(path)) AS hops
"""


def write(name, output):
    directory = ROOT / "docs/experiment-results"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{name}.json").write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(f"{name}: {directory / (name + '.json')}")


def timed(function, repeat=12):
    expected = function()
    durations = []
    for _ in range(repeat):
        start = perf_counter()
        result = function()
        durations.append((perf_counter() - start) * 1000)
        assert result == expected
    return expected, median(durations)


def make_edges(size):
    return [(source, (source * factor + offset) % size) for source in range(size)
            for factor, offset in [(1, 1), (3, 7), (5, 11)]]


def algorithms():
    results = []
    for size in (100, 1000, 10000):
        edges = make_edges(size)
        for depth in (1, 3, 5):
            expected, bfs = timed(lambda: traverse(edges, 0, depth))
            observed, dfs = timed(lambda: traverse(edges, 0, depth, dfs=True))
            assert expected == observed
            results.append({"nodes": size, "depth": depth, "reachable": len(expected), "bfs_ms": bfs, "dfs_ms": dfs})
    return {"conditions": "Adjacency construction included, 1 warmup and 12 local repetitions (median).", "rows": results}


def rag():
    output = {}
    for mode in ("vector", "graph", "hybrid"):
        rows = []
        for category, question, source, gold in QUESTIONS:
            result, elapsed = timed(lambda: search(question, source, mode, limit=4))
            ids = [doc["id"] for doc in result["evidence"]]
            rows.append({"category": category, "question": question, "expected": sorted(gold), "retrieved": ids,
                         "recall_at_4": len(set(ids) & gold) / len(gold) if gold else None,
                         "reciprocal_rank": next((1 / rank for rank, key in enumerate(ids, 1) if key in gold), 0) if gold else None,
                         "abstained": not ids, "search_ms": elapsed, "graph_backend": result["graph_backend"]})
        answerable = [row for row in rows if row["recall_at_4"] is not None]
        output[mode] = {"recall_at_4": sum(row["recall_at_4"] for row in answerable) / len(answerable),
                        "mrr": sum(row["reciprocal_rank"] for row in answerable) / len(answerable),
                        "unknown_abstention_rate": sum(row["abstained"] for row in rows if row["recall_at_4"] is None) / 2,
                        "rows": rows}
    return {"conditions": f"{len(DOCUMENTS)} synthetic documents, service supplied as metadata, 12 repeats, no generation.", "modes": output}


def database():
    results = []
    batch_results = []
    with psycopg.connect(os.environ["POSTGRES_DSN"], connect_timeout=5, autocommit=True) as postgres, GraphDatabase.driver(
        os.environ["NEO4J_URI"], auth=(os.getenv("NEO4J_USER", "neo4j"), os.environ["NEO4J_PASSWORD"]),
        connection_timeout=5,
    ) as neo:
        postgres.execute("CREATE TEMP TABLE benchmark_edges (source int, target int)")
        neo.execute_query("CREATE CONSTRAINT opsgraph_benchmark_key IF NOT EXISTS "
                          "FOR (n:OpsGraphBenchmarkService) REQUIRE n.benchmark_key IS UNIQUE")
        for size in (100, 1000, 10000):
            run_id = uuid4().hex
            try:
                edges = make_edges(size)
                postgres.execute("DROP INDEX IF EXISTS pg_temp.benchmark_source")
                postgres.execute("TRUNCATE benchmark_edges")
                with postgres.cursor().copy("COPY benchmark_edges FROM STDIN") as copy:
                    for edge in edges:
                        copy.write_row(edge)
                postgres.execute("ANALYZE benchmark_edges")
                neo.execute_query(
                    "UNWIND range(0,$last) AS id "
                    "CREATE (:OpsGraphBenchmarkService "
                    "{id:id, run_id:$run_id, benchmark_key:$run_id + ':' + toString(id)})",
                    last=size - 1, run_id=run_id,
                )
                for start in range(0, len(edges), 2000):
                    neo.execute_query(
                        "UNWIND $edges AS edge "
                        "MATCH (a:OpsGraphBenchmarkService {benchmark_key:$run_id + ':' + toString(edge[0])}), "
                        "(b:OpsGraphBenchmarkService {benchmark_key:$run_id + ':' + toString(edge[1])}) "
                        "MERGE (a)-[:BENCH_DEPENDS_ON]->(b)",
                        edges=edges[start:start + 2000], run_id=run_id,
                    )
                unindexed = {
                    depth: timed(lambda: dict(postgres.execute(CTE, (0, depth, 0)).fetchall()))
                    for depth in (1, 3, 5)
                }
                postgres.execute("CREATE INDEX benchmark_source ON benchmark_edges(source)")
                roots = list(range(24))
                def repeated():
                    return sorted(row for root in roots for row in postgres.execute(
                        "SELECT source, target FROM benchmark_edges WHERE source = %s", (root,),
                    ).fetchall())

                def batched():
                    return sorted(postgres.execute(
                        "SELECT source, target FROM benchmark_edges WHERE source = ANY(%s)", (roots,),
                    ).fetchall())

                repeated_rows, repeated_ms = timed(repeated)
                batch_rows, batch_ms = timed(batched)
                assert repeated_rows == batch_rows
                batch_results.append({"nodes": size, "keys": len(roots), "rows": len(batch_rows),
                                      "repeated_ms": repeated_ms, "batch_ms": batch_ms})
                for depth in unindexed:
                    expected, pg_ms = timed(lambda: dict(postgres.execute(CTE, (0, depth, 0)).fetchall()))
                    observed, neo_ms = timed(lambda: {row["id"]: row["hops"] for row in neo.execute_query(
                        CYPHER, root_key=f"{run_id}:0", depth=depth, routing_="r").records})
                    _, python_ms = timed(lambda: traverse(edges, 0, depth))
                    assert expected == observed == unindexed[depth][0] == traverse(edges, 0, depth)
                    results.append({"nodes": size, "depth": depth, "reachable": len(expected),
                                    "postgres_ms": pg_ms, "postgres_unindexed_ms": unindexed[depth][1],
                                    "neo4j_ms": neo_ms, "python_bfs_ms": python_ms})
                    print(f"Database benchmark measured {size} nodes, {depth} hops.", flush=True)
            finally:
                neo.execute_query("MATCH (n:OpsGraphBenchmarkService {run_id:$run_id}) DETACH DELETE n", run_id=run_id)
    return {"conditions": "Dedicated disposable benchmark labels. 1 warmup, 12 repeats, client roundtrip included.",
            "rows": results, "batch_reads": batch_results}


async def performance():
    async def simulated_io():
        await asyncio.sleep(.01)
        return 1

    started = perf_counter()
    sequential = [await simulated_io() for _ in range(12)]
    sequential_ms = (perf_counter() - started) * 1000
    started = perf_counter()
    concurrent = await asyncio.gather(*(simulated_io() for _ in range(12)))
    concurrent_ms = (perf_counter() - started) * 1000
    assert sequential == concurrent
    values = list(range(100000))
    array = np.asarray(values, dtype=np.int64)
    expected, loop = timed(lambda: sum(value * value for value in values))
    observed, numpy = timed(lambda: int((array * array).sum()))
    assert expected == observed
    return {"simulated_io": {"operations": 12, "delay_ms": 10, "sequential_ms": sequential_ms, "concurrent_ms": concurrent_ms},
            "numpy": {"items": len(values), "loop_ms": loop, "vector_ms": numpy, "conditions": "Preallocated array, median of 12"}}


async def agent():
    os.environ["LLM_PROVIDER"] = "mock"
    graph = workflow()
    state = {"service": "api", "question": "inspect impact"}
    expected = await plain(state)
    await graph.ainvoke(state, {"configurable": {"thread_id": "warmup"}})
    timings = {"python": [], "langgraph": []}
    for i in range(12):
        start = perf_counter()
        observed = await plain(state)
        timings["python"].append((perf_counter() - start) * 1000)
        start = perf_counter()
        result = await graph.ainvoke(state, {"configurable": {"thread_id": str(i)}})
        timings["langgraph"].append((perf_counter() - start) * 1000)
        assert expected["report"] == observed["report"] == result["report"]
    return {"conditions": "Mock provider, same tools and report, LangGraph checkpoint enabled, median of 12.",
            "median_ms": {name: median(values) for name, values in timings.items()}}


if __name__ == "__main__":
    load_dotenv()
    functions = {"rag": rag, "algorithms": algorithms, "database": database,
                 "performance": lambda: asyncio.run(performance()), "agent": lambda: asyncio.run(agent())}
    parser = argparse.ArgumentParser()
    parser.add_argument("experiment", choices=functions)
    name = parser.parse_args().experiment
    write(name, functions[name]())
