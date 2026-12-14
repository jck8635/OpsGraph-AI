# 실험 결과

검증 F1이 가장 높은 **LOF / RobustScaler**를 서비스 모델로 선정했다. 검증 F1은 0.737, 최종 테스트 F1은 0.740였다.

![모델별 테스트 F1](model-f1.svg)

| 모델 | 전처리 | 검증 F1 | 정밀도 | 재현율 | 테스트 F1 | PR-AUC | 오탐률 | 학습 ms | 추론 ms |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Threshold | none | 0.516 | 0.959 | 0.362 | 0.525 | 0.780 | 0.001 | 1.631 | 0.624 |
| Z-score | none | 0.648 | 0.813 | 0.635 | 0.713 | 0.777 | 0.009 | 0.877 | 0.483 |
| IQR | none | 0.648 | 0.797 | 0.635 | 0.707 | 0.782 | 0.010 | 1.477 | 0.445 |
| Isolation Forest | StandardScaler | 0.531 | 0.660 | 0.658 | 0.659 | 0.697 | 0.020 | 201.539 | 31.976 |
| LOF | RobustScaler | 0.737 | 0.829 | 0.669 | 0.740 | 0.805 | 0.008 | 122.120 | 105.152 |
| One-Class SVM | StandardScaler | 0.717 | 0.876 | 0.677 | 0.764 | 0.812 | 0.006 | 55.373 | 62.051 |
| One-Class SVM | MinMaxScaler | 0.712 | 0.886 | 0.685 | 0.772 | 0.813 | 0.005 | 185.379 | 59.481 |
| Autoencoder | StandardScaler | 0.369 | 0.367 | 0.373 | 0.370 | 0.374 | 0.038 | 11217.379 | 1.593 |
| LSTM Autoencoder | StandardScaler | 0.631 | 0.660 | 0.715 | 0.686 | 0.639 | 0.022 | 10908.219 | 46.870 |

행별 탐지율과 PyTorch 손실 및 복원 오차 분위수는 [models.json](models.json)에 있다.
PR-AUC는 보간 면적, Average Precision은 별도 지표다. 순환 모델은 서비스별 시작 11행이 필요해 평가 행 수가 다르다.

## RAG

8 synthetic documents, service supplied as metadata, 12 repeats, no generation.

[원본 결과](rag.json)

| 검색 | Recall@4 | MRR | 답 없음 질문에서 빈 결과 비율 |
|---|---:|---:|---:|
| vector | 0.833 | 0.833 | 100.0% |
| graph | 0.750 | 0.583 | 50.0% |
| hybrid | 1.000 | 0.681 | 50.0% |

## RAG-ANSWERS

Extractive answers, fixed evidence IDs, exact quotation checks. Timings include model load if applicable. Exact evidence set and quotation are proxies for answer correctness and faithfulness.

[원본 결과](rag-answers.json)

모델 **qwen3:1.7b**

| 검색 | 근거 집합 일치 | 정확 인용 | 근거 없는 답변 | 평균 응답 ms | 입력/출력 토큰 |
|---|---:|---:|---:|---:|---:|
| vector | 25.0% | 100.0% | 0.0% | 13625 | 1098/727 |
| graph | 25.0% | 71.4% | 37.5% | 6885 | 1091/549 |
| hybrid | 25.0% | 100.0% | 12.5% | 9470 | 1194/797 |

## DATABASE

Dedicated disposable benchmark labels. 1 warmup, 12 repeats, client roundtrip included.

[원본 결과](database.json)

| 노드 | 깊이 | 노드 수 | PostgreSQL 무인덱스 ms | PostgreSQL 인덱스 ms | Neo4j ms | Python ms |
|---:|---:|---:|---:|---:|---:|---:|
| 100 | 1 | 3 | 0.7840 | 0.6861 | 18.6059 | 0.0889 |
| 100 | 3 | 32 | 0.8087 | 1.2433 | 15.7587 | 0.0403 |
| 100 | 5 | 88 | 0.9702 | 1.0948 | 20.3604 | 0.0679 |
| 1000 | 1 | 3 | 1.7382 | 0.7130 | 11.6164 | 0.3449 |
| 1000 | 3 | 36 | 1.9357 | 1.0581 | 12.4373 | 0.3363 |
| 1000 | 5 | 251 | 2.3935 | 1.7327 | 20.3437 | 0.4900 |
| 10000 | 1 | 3 | 3.0921 | 0.7571 | 11.7597 | 3.5289 |
| 10000 | 3 | 36 | 7.5616 | 0.8800 | 12.1709 | 4.3656 |
| 10000 | 5 | 289 | 12.5741 | 1.3861 | 19.5404 | 3.2549 |

## ALGORITHMS

Adjacency construction included, 1 warmup and 12 local repetitions (median).

[원본 결과](algorithms.json)

10,000개 노드, 5홉에서 BFS는 3.403ms, DFS는 3.286ms였다. 두 방식의 도달 노드 289개와 최소 거리가 일치했다.

## AGENT

Mock provider, same tools and report, LangGraph checkpoint enabled, median of 12.

[원본 결과](agent.json)

Python 7.628ms, LangGraph 11.362ms. 두 흐름의 보고서가 일치했다.

## PERFORMANCE

측정 조건은 JSON에 포함되어 있다.

[원본 결과](performance.json)

| 비교 | 기준 ms | 비교 방식 ms |
|---|---:|---:|
| 가상 I/O 순차 → asyncio | 260.738 | 17.838 |
| Python 반복문 → NumPy | 8.646 | 0.099 |
