"""Evaluate cited extractive answers on the same questions as the retrieval benchmark."""
import argparse
import json
from statistics import mean
from time import perf_counter

import httpx
from dotenv import load_dotenv
from pydantic import BaseModel

from backend.knowledge import search
from experiments.compare import QUESTIONS, write


class Quote(BaseModel):
    id: str
    quote: str


class Answer(BaseModel):
    quotes: list[Quote]


def evaluate(model, url):
    output = {}
    with httpx.Client(timeout=90) as client:
        for mode in ("vector", "graph", "hybrid"):
            rows = []
            for category, question, source, expected in QUESTIONS:
                start = perf_counter()
                retrieved = search(question, source, mode, limit=4)
                evidence = {doc["id"]: doc["text"] for doc in retrieved["evidence"]}
                searched = perf_counter()
                response = client.post(url + "/api/chat", json={
                    "model": model, "stream": False, "think": False,
                    "format": Answer.model_json_schema(), "options": {"temperature": 0, "num_predict": 300},
                    "messages": [
                        {"role": "system", "content": "Answer using verbatim quotes copied from evidence. "
                         "Return a JSON object with a quotes array, each item having id and quote. "
                         "Include all relevant evidence IDs, once each. If the evidence cannot answer the question, return an empty quotes array."},
                        {"role": "user", "content": json.dumps({"question": question, "evidence": evidence})},
                    ],
                })
                response.raise_for_status()
                body = response.json()
                parsed = Answer.model_validate_json(body["message"]["content"])
                cited = {quote.id for quote in parsed.quotes}
                supported = [bool(quote.quote.strip()) and quote.id in evidence and quote.quote in evidence[quote.id]
                             for quote in parsed.quotes]
                row = {
                    "category": category, "expected": sorted(expected), "quoted_evidence": parsed.model_dump()["quotes"],
                    "exact_evidence_correct": cited == expected,
                    "supported_quote_fraction": mean(supported) if supported else None,
                    "unsupported_answer": not all(supported) or (not expected and bool(cited)),
                    "retrieval_ms": (searched - start) * 1000, "total_ms": (perf_counter() - start) * 1000,
                    "input_tokens": body.get("prompt_eval_count", 0), "output_tokens": body.get("eval_count", 0),
                    "graph_backend": retrieved["graph_backend"],
                }
                rows.append(row)
                print(f"{mode} / {category}: {row['total_ms']:.0f} ms", flush=True)
            non_empty = [row["supported_quote_fraction"] for row in rows if row["supported_quote_fraction"] is not None]
            output[mode] = {
                "exact_evidence_correctness": mean(row["exact_evidence_correct"] for row in rows),
                "verbatim_quote_faithfulness": mean(non_empty) if non_empty else None,
                "unsupported_answer_rate": mean(row["unsupported_answer"] for row in rows),
                "mean_total_ms": mean(row["total_ms"] for row in rows),
                "input_tokens": sum(row["input_tokens"] for row in rows),
                "output_tokens": sum(row["output_tokens"] for row in rows),
                "rows": rows,
            }
    return {"model": model, "provider": "ollama", "conditions": "Extractive answers, fixed evidence IDs, exact quotation checks. "
            "Timings include model load if applicable. Exact evidence set and quotation are proxies for answer correctness and faithfulness.",
            "modes": output}


if __name__ == "__main__":
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--url", default="http://127.0.0.1:11434")
    args = parser.parse_args()
    write("rag-answers", evaluate(args.model, args.url))
