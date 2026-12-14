# 코드를 따라가는 학습 순서

## 1. 데이터와 비지도 이상 탐지

`experiments/dataset.py`의 `generate`에서 계절 신호, 서비스별 오프셋, 랜덤 잡음, 장애 증분이 합쳐지는 순서를 읽는다. 라벨은 검증 임계값과 테스트 평가에 쓰인다. 정상 구간만 모델 학습에 입력한다. 점진적 이상은 강도가 올라가고 정상 증가도 요청 수를 높이므로 한 지표에서 쉽게 분리되지 않는다.

| 모델 | 작동 원리와 활용 | 한계와 코드 위치 |
|---|---|---|
| Threshold / Z-score / IQR | 운영 상한, 평균에서의 표준 편차, 중앙값 대비 사분위 범위를 이용한다. 빠른 경보와 해석에 적합하다. | 변수 간 연결을 학습하기 어렵다. `Statistical.fit/score` |
| Isolation Forest | 무작위 변수와 분할점으로 표본을 격리한다. 경로 평균이 짧은 점이 이상 후보가 된다. 여러 메트릭에서 드문 조합을 찾는다. | 전체 분포와 무작위 표본에 의존한다. `evaluate`의 모델 후보 |
| LOF | k-최근접 이웃의 도달 거리로 국소 도달 밀도를 계산한다. 이웃보다 밀도가 낮으면 이상 점수가 커진다. | 스케일과 k에 민감하고 이웃 조회 비용이 든다. `novelty=True`로 신규 행을 점수화한다. |
| One-Class SVM | 정상 학습점의 다수를 감싸는 결정 경계를 커널 공간에서 구한다. `nu`와 커널 폭이 경계에 영향을 준다. | 큰 데이터에서 비용이 커질 수 있다. StandardScaler 및 MinMaxScaler를 비교한다. |

```python
from sklearn.neighbors import LocalOutlierFactor

detector = LocalOutlierFactor(novelty=True, n_neighbors=30).fit(train_values)
anomaly_scores = -detector.decision_function(validation_values)
```

StandardScaler는 평균과 분산, MinMaxScaler는 관측 범위, RobustScaler는 분위수를 쓴다. 스케일러는 Train에서 적합해야 검증과 테스트의 분포가 모델 훈련에 유입되지 않는다. 클래스 불균형에서 정밀도는 경보의 실제 장애 비율, 재현율은 장애 포착 비율, F1은 두 지표의 조화평균이다.

## 2. Autoencoder와 LSTM Autoencoder

압축 표현을 학습하려는 Autoencoder는 입력을 Encoder로 latent space에 옮기고 Decoder로 복원한다. `Reconstructor`의 일반 모델은 차원 5를 3으로 압축한다. 재구성 오차가 기준을 넘으면 알림 후보다. LSTM은 상태를 전달해 여러 분의 변화 패턴을 학습할 수 있다. 프로젝트에서는 12분 Sliding Window의 마지막 시각에 점수를 부여한다.

```python
prediction = model(batch)
loss = (prediction - batch).square().mean()
optimizer.zero_grad()
loss.backward()
optimizer.step()
```

`fit_neural`은 MSE를 Adam으로 최적화하고 배치 128개를 사용한다. Epoch는 학습 데이터를 한 번 순회하는 단위다. 정상 검증 샘플의 복원 손실이 4회 연속 개선되지 않으면 정지하고 가장 낮은 검증 손실의 가중치를 복원한다. 마지막 행이 정상으로 라벨되었더라도 창에 이전 장애가 섞일 수 있다. 최종 탐지 임계값은 검증 F1로 선택한다. 모델이 이상도 잘 복원할 수 있고 정상 업무 전환에 취약하다. 센서 데이터와 서비스 관측의 정상 패턴 학습에 적용할 수 있다.

## 3. 그래프, Cypher, Graph RAG

`backend/topology.py`의 `DEPENDENCIES`는 소비자에서 의존 대상으로 향한다. 매우 작은 토폴로지에서는 파이썬 자료 구조로 표현한다. 관계형 시스템에서는 edge의 source와 target을 조인으로 확장할 수 있고, Neo4j는 같은 탐색을 노드와 관계 패턴으로 표현한다.

```cypher
MATCH p=(a:Service {id:'frontend'})-[:DEPENDS_ON*1..5]->(b:Service)
RETURN b.id, min(length(p))
```

BFS는 FIFO에 현재 깊이의 이웃을 넣어 비가중치 경로의 최소 홉을 계산한다. DFS는 LIFO로 깊은 경로부터 방문한다. 깊이 제한 DFS는 이미 본 노드도 더 짧은 경로로 발견하면 재방문해야 도달 범위를 회복한다. 일반 BFS·DFS는 시간 O(V+E), 공간 O(V)이며 이 프로젝트의 거리 개선 DFS는 동일 간선을 다시 확장할 수 있다. Dijkstra는 비음수 가중치의 최소 비용 경로, PageRank는 반복적 중요도 계산에 쓴다. 두 알고리즘은 현재 비가중치 영향 범위 요구로 구현하지 않았다.

Vector RAG의 TF-IDF는 문서와 질의의 토큰 가중치를 비교한다. Graph RAG는 서비스 관계를 여러 단계 건너 증거를 가져온다. Hybrid는 어휘와 관계에서 나온 순위를 합친다. 그래프의 완전성, 방향, 인덱스, 검색 깊이와 질문이 정확한 서비스에 연결되는지가 실제 운영에서 품질을 좌우한다.

## 4. LangGraph, Tool Calling, MCP

LangGraph는 상태를 여러 단계에서 공유하는 반복·중단 가능 워크플로가 필요할 때 쓴다. `backend/agent.py`의 `observe` → 조건 간선 → `retrieve` → `assess` → `review`를 읽는다. `State`는 각 노드의 데이터 계약이다. 체크포인터는 `thread_id`의 실행 상태를 저장하고 `interrupt`가 승인 값을 기다린다. 단순 분석은 Python 함수 연결로도 구현된다.

```python
graph.add_conditional_edges("observe", choose_route, {"retrieve": "retrieve", "assess": "assess"})
graph.add_edge("assess", "review")
```

도구 호출에는 도구명, 검증된 인수, 호출 결과가 필요하다. 프로젝트의 조건 분기는 작업 범위 안에서 조회 도구를 고르고, 제공자 출력은 `Assessment`로 검증한다. MCP는 클라이언트가 별도 프로세스의 조회 도구를 같은 프로토콜로 호출하도록 한다. `backend/mcp_client.py`에서 stdio 전송 → 세션 초기화 → `call_tool` 순서를 확인한다. 운영 환경에서는 도구별 권한, 입력 검증, 응답 크기 제한, 비밀 관리가 중요하다.

## 5. asyncio, SSE, Docker Compose와 ADR

- **asyncio.** I/O를 기다리는 코루틴이 제어권을 내주면 다른 코루틴이 실행된다. `retrieve`는 `gather`로 두 읽기 작업을 병행하고 동기 작업은 `to_thread`로 넘긴다. NumPy 연산의 속도는 별도 비교했고 CPU 계산의 병렬화를 asyncio가 자동으로 제공하지 않는다.
- **SSE.** 서버에서 이벤트가 생길 때마다 `data: …\n\n`을 보낸다. `backend/main.py`에서 노드 이벤트를 쓰고 프런트엔드에서 청크 경계를 버퍼링한다. HTTP가 중간에서 끊길 수 있어 장시간 작업은 재접속과 결과 보존이 필요하다.
- **Docker Compose.** 서비스 이미지, 포트, 데이터 볼륨, 환경, 건강 검사를 한 YAML에 기술한다. `docker compose up -d --wait`로 같은 실험 구성을 재현할 수 있다. 이미지 다운로드와 Docker 엔진 설정은 호스트 환경에 의존한다.
- **ADR.** 기술 결정의 요구, 대안, 실험 조건, 결과, 한계를 미래에 다시 읽게 기록한다. [ADR 001](../adr/decisions.md#001--검증-f1로-감지기-선택)에서 테스트 최고 점수와 실제 선택이 다른 근거를 설명한다.
