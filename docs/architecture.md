# 아키텍처

```mermaid
flowchart LR
  UI["React 대시보드"] -->|"REST · SSE"| API["FastAPI"]
  API --> Detector["메트릭 CSV · 선택 모델"]
  API --> Agent["LangGraph"]
  Agent --> Retriever["TF-IDF · 그래프 검색"]
  Retriever --> Graph["Neo4j 또는 메모리 그래프"]
  Agent --> Provider["mock · Ollama · OpenAI · Gemini"]
  Agent --> Review["승인 체크포인트"]
  Review --> History["SQLite 분석 이력"]
  Experiments["비교 실험"] --> PostgreSQL
  Experiments --> Graph
  Experiments --> Results["CSV · JSON 결과"]
  API --> Results
  Agent -->|"선택 · 영향 범위"| MCP["MCP stdio"]
  MCP --> Detector
```

- `experiments/dataset.py`는 서비스당 2,340개 분 단위 관측치를 만들고 시점 기준으로 분리한다. 정상 트래픽 상승은 음성 사례다. 전체 14,040행이며 CPU와 메모리는 %, 지연은 ms, 오류율은 0~1이다.
- `experiments/train.py`는 훈련 데이터로 변환기와 모델을 적합한다. 검증 F1로 임계값과 모델을 결정한 뒤 테스트를 한 번 평가한다. LSTM은 서비스별 12분 창을 사용한다. 선택된 모델을 로컬 파일에 저장하고 API가 첫 조회 때 읽는다.
- `backend/main.py`는 입력 검증과 요청 흐름을 관리한다. `repository.py`는 모델을 적용하고 승인된 보고서를 SQLite에 저장한다. `knowledge.py`는 정방향으로 근거를 찾고 `topology.py`는 역방향으로 영향 후보를 계산한다. 관계 화살표는 소비자에서 의존 대상으로 향한다. Neo4j로 검색하면 증거가 원래 서비스에서 몇 홉 떨어져 있는지 보고서와 제공자 입력에 포함한다.
- `agent.py`의 상태에는 관측 결과, 도구 내역, 근거, 보고서가 쌓인다. 조회 후 알림이나 검색 의도가 있으면 검색과 영향 계산을 동시에 실행한다. 승인 대기는 인메모리 체크포인트를 사용하므로 API 재시작 시 초기화된다.
- 프로젝트는 로컬 포트에 바인딩한다. 서비스 ID 선택과 검색 깊이를 제한하고, 모델이 제시한 근거 ID는 원본 목록과 대조한다. 장애 가설과 대응 제안을 화면에 표시한다.
