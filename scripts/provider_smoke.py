import asyncio
import os

from dotenv import load_dotenv

from backend.agent import choose_route, plain


async def main():
    load_dotenv()
    if os.getenv("LLM_PROVIDER") != "ollama":
        raise SystemExit("Set LLM_PROVIDER=ollama and LLM_MODEL to an installed model.")
    branch = await choose_route({
        "question": "Which service depends on this database? Call the evidence tool to find out.",
        "status": {"peak": {"alert": False}},
    })
    result = await plain({"service": "postgres", "question": "Explain dependency impact using evidence."})
    report = result["report"]
    assert report["provider"] == "ollama" and report["evidence"]
    if os.getenv("OPSGRAPH_IMPACT_TRANSPORT") == "mcp":
        assert "mcp:analyze_impact" in report["tools"]
    print(f"Optional tool route: {branch}")
    print(f"Provider: {report['provider']}; tools: {', '.join(report['tools'])}; evidence: {len(report['evidence'])}")


if __name__ == "__main__":
    asyncio.run(main())
