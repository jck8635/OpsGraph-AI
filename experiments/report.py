import csv
import html
import json
from pathlib import Path

from experiments.dataset import ROOT

RESULTS = ROOT / "docs/experiment-results"


def chart(rows):
    width, height = 760, len(rows) * 32 + 75
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" role="img" aria-labelledby="title">',
        '<title id="title">Held-out test F1 by model</title>',
        f'<rect width="{width}" height="{height}" fill="#101827"/>',
        '<g fill="#edf3ff" font-family="system-ui, sans-serif" font-size="13">',
        '<text x="18" y="28" font-size="18">Held-out test F1 by model</text>',
    ]
    for index, row in enumerate(rows):
        name = html.escape(f'{row["model"]} / {row["scaler"]}')
        top = 44 + index * 32
        value = float(row["f1"])
        color = "#6ee7c8" if row["selected"] == "True" else "#86a9ff"
        lines.extend([
            f'<text x="18" y="{top + 16}">{name}</text>',
            f'<rect x="315" y="{top}" width="360" height="20" rx="4" fill="#293d59"/>',
            f'<rect x="315" y="{top}" width="{value * 360:.1f}" height="20" rx="4" fill="{color}"/>',
            f'<text x="688" y="{top + 16}">{value:.1%}</text>',
        ])
    return "\n".join([*lines, "</g></svg>"])


def report():
    with (RESULTS / "models.csv").open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    (RESULTS / "model-f1.svg").write_text(chart(rows), encoding="utf-8")
    selected = next(row for row in rows if row["selected"] == "True")
    lines = [
        "# 실험 결과", "",
        f'검증 F1이 가장 높은 **{selected["model"]} / {selected["scaler"]}**를 서비스 모델로 선정했다. '
        f'검증 F1은 {float(selected["validation_f1"]):.3f}, 최종 테스트 F1은 {float(selected["f1"]):.3f}였다.', "",
        "![모델별 테스트 F1](model-f1.svg)", "",
        "| 모델 | 전처리 | 검증 F1 | 정밀도 | 재현율 | 테스트 F1 | PR-AUC | 오탐률 | 학습 ms | 추론 ms |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        metrics = [float(row[key]) for key in ("validation_f1", "precision", "recall", "f1", "pr_auc", "false_positive_rate", "training_ms", "inference_ms")]
        lines.append("| " + " | ".join([row["model"], row["scaler"], *[f"{value:.3f}" for value in metrics]]) + " |")
    lines.extend(["", "행별 탐지율과 PyTorch 손실 및 복원 오차 분위수는 [models.json](models.json)에 있다.",
                  "PR-AUC는 보간 면적, Average Precision은 별도 지표다. 순환 모델은 서비스별 시작 11행이 필요해 평가 행 수가 다르다."])
    for name in ("rag", "rag-answers", "database", "algorithms", "agent", "performance"):
        path: Path = RESULTS / f"{name}.json"
        lines.extend(["", f"## {name.upper()}", ""])
        if not path.exists():
            lines.append("측정 대기.")
            continue
        results = json.loads(path.read_text(encoding="utf-8"))
        lines += [results.get("conditions", "측정 조건은 JSON에 포함되어 있다."), "", f"[원본 결과]({name}.json)"]
        if name == "rag":
            lines += ["", "| 검색 | Recall@4 | MRR | 답 없음 질문에서 빈 결과 비율 |", "|---|---:|---:|---:|"]
            for mode, data in results["modes"].items():
                abstention = data.get("unknown_abstention_rate", float(data.get("unknown_abstained", False)))
                lines.append(f"| {mode} | {data['recall_at_4']:.3f} | {data['mrr']:.3f} | {abstention:.1%} |")
        if name == "database":
            lines += ["", "| 노드 | 깊이 | 노드 수 | PostgreSQL 무인덱스 ms | PostgreSQL 인덱스 ms | Neo4j ms | Python ms |",
                      "|---:|---:|---:|---:|---:|---:|---:|"]
            for row in results["rows"]:
                lines.append("| " + " | ".join(
                    str(row[key]) if index < 3 else f"{row[key]:.4f}" for index, key in enumerate(
                        ("nodes", "depth", "reachable", "postgres_unindexed_ms", "postgres_ms", "neo4j_ms", "python_bfs_ms")
                    )
                ) + " |")
        if name == "rag-answers":
            lines += ["", f"모델 **{results['model']}**", "", "| 검색 | 근거 집합 일치 | 정확 인용 | 근거 없는 답변 | 평균 응답 ms | 입력/출력 토큰 |",
                      "|---|---:|---:|---:|---:|---:|"]
            for mode, data in results["modes"].items():
                faithfulness = data["verbatim_quote_faithfulness"]
                quote_rate = f"{faithfulness:.1%}" if faithfulness is not None else "인용 없음"
                lines.append(f"| {mode} | {data['exact_evidence_correctness']:.1%} | {quote_rate} "
                             f"| {data['unsupported_answer_rate']:.1%} | {data['mean_total_ms']:.0f} "
                             f"| {data['input_tokens']}/{data['output_tokens']} |")
        if name == "algorithms":
            example = results["rows"][-1]
            lines += ["", f"{example['nodes']:,}개 노드, {example['depth']}홉에서 BFS는 {example['bfs_ms']:.3f}ms, "
                      f"DFS는 {example['dfs_ms']:.3f}ms였다. 두 방식의 도달 노드 {example['reachable']}개와 최소 거리가 일치했다."]
        if name == "agent":
            elapsed = results["median_ms"]
            lines += ["", f"Python {elapsed['python']:.3f}ms, LangGraph {elapsed['langgraph']:.3f}ms. "
                      "두 흐름의 보고서가 일치했다."]
        if name == "performance":
            io, numpy = results["simulated_io"], results["numpy"]
            lines += ["", "| 비교 | 기준 ms | 비교 방식 ms |", "|---|---:|---:|",
                      f"| 가상 I/O 순차 → asyncio | {io['sequential_ms']:.3f} | {io['concurrent_ms']:.3f} |",
                      f"| Python 반복문 → NumPy | {numpy['loop_ms']:.3f} | {numpy['vector_ms']:.3f} |"]
    (RESULTS / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    report()
