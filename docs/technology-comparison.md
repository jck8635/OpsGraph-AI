# 기술 비교

| 기술 | 특징과 사용 목적 | 이 프로젝트에서의 검증 |
|---|---|---|
| PostgreSQL | 조인, 제약 조건, 트랜잭션, recursive CTE. edge의 source 인덱스로 다음 단계 탐색을 지원한다. | Neo4j와 9조건 실측. [공식 문서](https://www.postgresql.org/docs/17/queries-with.html) |
| MySQL | 관계형 모델과 재귀 CTE. 운영 조직이 MySQL을 쓴다면 대안이다. | 문서 비교. [공식 문서](https://dev.mysql.com/doc/refman/8.4/en/with.html) |
| MongoDB | 유연한 문서 스키마와 `$graphLookup` 재귀 탐색. 서비스와 로그를 문서로 관리할 수 있다. | 문서 비교. [공식 문서](https://www.mongodb.com/docs/manual/reference/operator/aggregation/graphlookup/) |
| Neo4j | 노드와 관계를 저장하며 Cypher 경로 문법으로 다단계 관계를 표현한다. 고유 ID 제약이 조회와 적재에 쓰인다. | 지식 그래프 및 9조건 실측. [공식 문서](https://neo4j.com/docs/cypher-manual/current/patterns/variable-length-paths/) |
| ChromaDB | 벡터와 메타데이터를 저장하고 유사도 검색을 제공한다. | 문서 비교. [공식 문서](https://docs.trychroma.com/docs/overview/introduction) |
| pgvector | PostgreSQL에서 벡터를 저장하고 exact 및 ANN 검색에 사용한다. | 문서 비교. [공식 저장소](https://github.com/pgvector/pgvector) |
| SQLite | 프로세스 근처에 보고서 이력을 저장하는 파일 DB. 데이터 적재 과정이 단순하다. | API 저장과 조회 검증. |

Microsoft GraphRAG는 비정형 텍스트를 인덱싱하며 엔티티 추출과 커뮤니티 요약을 검색에 활용한다. 이 프로젝트의 Neo4j 그래프는 테스트 가능한 고정 서비스 및 문서 관계를 적재해 질의한다. [Microsoft GraphRAG 문서](https://microsoft.github.io/graphrag/)

## API·에이전트·스트리밍

| 선택지 | 쓰임새와 비용 |
|---|---|
| FastAPI | Python 모델과 같은 런타임에서 Pydantic 검증과 Swagger 문서를 제공한다. |
| Flask | 작은 Python HTTP 앱의 기본 요소가 단순하다. 스키마 및 비동기 운영 설계가 별도로 필요하다. |
| Spring Boot | JVM 기반 엔터프라이즈 백엔드에 맞는다. Python 모델을 별 프로세스로 연동하면 배포와 호출 경로가 늘어난다. |
| 함수 호출 | 프로세스 내 고정 함수, 타입 및 예외 흐름. DB·메트릭 구현의 기본 연결이다. |
| REST | HTTP 자원 계약. 브라우저와 서버 사이의 조회와 승인에 사용한다. |
| Tool Calling | 모델 또는 워크플로에서 도구명과 인수를 고르고 실행기가 검증해 호출한다. |
| MCP | 모델 클라이언트가 표준 메시지로 별도 도구 서버를 탐색하고 조회한다. 이 프로젝트는 로컬 stdio를 사용한다. |
| Polling | 주기적으로 상태를 묻는다. 구현이 쉽고 갱신 지연과 반복 요청 횟수가 주기에 좌우된다. |
| SSE | 서버의 단계 이벤트를 한 HTTP 응답에서 읽는다. UI에는 JSON 이벤트와 별도의 승인 API가 있다. |
| WebSocket | 장시간 양방향 메시지에 적합하다. 연결 수명과 재접속 설계가 필요하다. |

## 생성 제공자

| 제공자 | 비용과 응답 경로 | 구조화 출력 및 도구 |
|---|---|---|
| Mock | 로컬 규칙, 외부 호출 비용 없음 | Pydantic 결과와 고정 워크플로 |
| Ollama | 로컬 실행. 지연은 모델과 장치에 따라 달라진다. | JSON 출력. 모델별 Tool Calling 기능. [Ollama Chat](https://docs.ollama.com/api/chat) |
| OpenAI | API 호출, 사용량에 따른 과금 | 지원 모델의 JSON 모드와 Tool Calling. [OpenAI API](https://platform.openai.com/docs/api-reference/chat) |
| Gemini | API 호출, 모델 및 플랜에 따른 과금 | JSON MIME 설정 및 지원 모델의 도구 기능. [Gemini API](https://ai.google.dev/api/generate-content) |

가격표와 네트워크 지연은 실측 대상에서 제외했다. Provider 코드는 후보 구조를 검증하고 허용된 근거 ID를 확인한다. 모델별 Tool Calling과 워크플로의 조건 분기 성능은 별개다.
