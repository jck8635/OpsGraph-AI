import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


async def call(tool, arguments):
    params = StdioServerParameters(command=sys.executable, args=["-m", "backend.mcp_server"], cwd=str(ROOT))
    async with asyncio.timeout(45), stdio_client(params) as (reader, writer), ClientSession(reader, writer) as session:
        await session.initialize()
        return await session.call_tool(tool, arguments)


async def call_json(tool, arguments):
    result = await call(tool, arguments)
    if result.isError:
        raise RuntimeError("MCP tool returned an error")
    return result.structuredContent or json.loads(result.content[0].text)


if __name__ == "__main__":
    result = asyncio.run(call("analyze_impact", {"service": "postgres"}))
    print(result.model_dump_json(indent=2))
