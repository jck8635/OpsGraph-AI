import csv
from collections import deque
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from backend.topology import SERVICES, impact

server = FastMCP("OpsGraph AI")


@server.tool()
def get_server_metrics(service: str, count: int = 20) -> dict:
    """Read evaluated telemetry samples from the generated CSV for a named service."""
    if service not in SERVICES or not 1 <= count <= 120:
        raise ValueError("Unknown service or count outside 1..120")
    path = Path(__file__).resolve().parents[1] / "data/metrics.csv"
    if not path.exists():
        raise ValueError("Generate the synthetic dataset first.")
    keys = ("cpu", "memory", "latency", "error_rate", "requests")
    with path.open(newline="", encoding="utf-8") as stream:
        rows = deque(({"timestamp": row["timestamp"], **{key: float(row[key]) for key in keys}}
                      for row in csv.DictReader(stream) if row["split"] == "test" and row["service"] == service),
                     maxlen=count)
    return {"service": service, "rows": list(rows)}


@server.tool()
def analyze_impact(service: str) -> dict:
    """Find simulated dependents of a named service."""
    if service not in SERVICES:
        raise ValueError("Unknown service")
    return impact(service)


if __name__ == "__main__":
    server.run(transport="stdio")
