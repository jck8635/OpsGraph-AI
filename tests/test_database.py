import os

import psycopg
import pytest

from backend.knowledge import graph_driver, search


@pytest.mark.skipif(not os.getenv("POSTGRES_DSN") or not os.getenv("NEO4J_URI"), reason="Integration databases are opt-in")
def test_database_connections_and_seeded_retrieval():
    with psycopg.connect(os.environ["POSTGRES_DSN"], connect_timeout=5) as connection:
        assert connection.execute("SELECT 1").fetchone() == (1,)
    graph_driver().verify_connectivity()
    result = search("PostgreSQL connection pool", "frontend", "graph", limit=8)
    assert result["graph_backend"] == "neo4j"
    assert {"db", "db-log"} <= {evidence["id"] for evidence in result["evidence"]}
    assert next(evidence for evidence in result["evidence"] if evidence["id"] == "db")["graph_hops"] == 2
