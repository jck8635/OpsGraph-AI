# 구현 및 검증 상태

작업 환경은 Windows 11과 PowerShell이다. 프로젝트 가상환경은 기존 Python 3.12를 사용한다. 기본 Python 3.15, Node.js 26.13.1, npm 11.20.0, Git 2.56.0, Docker 29.9.3, Compose 5.7.1, Ollama 0.40.21을 확인했다.

| 작업 | 상태 |
|---|---|
| 가상 데이터 | 14,040행 생성. 시간 분할과 재현성 테스트 작성 |
| 통계·ML·DL | 9개 설정 실험. 검증에서 LOF/RobustScaler 선정. CSV, JSON, 그림, 모델 생성 |
| 그래프·DB | 100·1,000·10,000 노드 × 1·3·5홉 실측. PostgreSQL, Neo4j, BFS 최소 거리 일치. 인덱스와 일괄 조회 비교 |
| RAG | 8개 질문에서 Vector/Neo4j Graph/Hybrid 검색과 로컬 Ollama 답변 24건 실측 |
| Agent | Python 및 LangGraph, mock/실제 제공자, 승인 저장, SSE, stdio MCP 구현 |
| API와 UI | FastAPI, React 5개 화면, 시계열 및 그래프, 결과 파일 연동 |
| 자동화 | 초기 설정, 시작·종료, 실험 및 테스트 스크립트, VS Code 및 CI 설정 |

## 현재 검증

- 대시보드 헤더에 한국어·영어 선택을 추가하고 브라우저에 선택을 저장한다. 새 분석 요청은 선택한 언어를 전송하며, 보고서 생성 문구와 시뮬레이션 근거에 반영한다. 저장된 기존 보고서는 작성 언어로 조회된다. 코어 테스트 17건, 프런트엔드 빌드, Chromium E2E 2건을 통과했다. 실제 Ollama에서 PostgreSQL 보고서의 한국어 요약 및 근거를 확인했다.
- 로컬 CPU에서 실행한 Ollama 장애 분석의 35초 응답 제한을 75초로 늘리고, 응답 시간 초과 메시지를 구분했다. 구조화 출력에 유효한 근거 ID를 전달하고, 확인되지 않은 ID를 포함한 가설을 보고서에서 제외하도록 보완했다.
- 앱 재시작 후 실제 Ollama와 Neo4j를 사용해 `postgres`의 기본 한국어 질문이 보고서 승인 대기까지 도달하는 것을 확인했다. 시간 초과와 잘못된 근거 ID 회귀 테스트를 포함한 코어 테스트 17건이 통과했다.
- 대시보드 5개 화면의 메뉴, 설명, 차트 범례, 표 제목과 분석 진행 상태를 한국어로 변경했다. 프런트엔드 빌드와 한국어 Chromium E2E 1건이 통과했다.
- 최종 `scripts/test.ps1 -E2E`에서 Pytest 15건 통과, DB 테스트 1건 조건부 건너뜀, TypeScript 및 Vite 빌드 성공, Chromium E2E 1건 통과를 확인했다. 빌드의 500 kB 청크 경고가 남아 있다.
- PostgreSQL·Neo4j는 Compose에서 건강 검사와 연동 테스트를 통과했다. 임시 프로젝트의 컨테이너와 볼륨은 실험 후 정리했다.
- Python 네트워크 승인을 받은 뒤 프로젝트 가상환경 설치를 완료했고 `pip check`를 통과했다. npm 등록 서버 접근은 승인된 실행에서 성공했다.
- 테스트 최초 실행에서 Windows 임시 디렉터리 접근 오류를 확인해 테스트 임시 경로를 프로젝트 내부로 지정했다. Playwright에서 서비스 선택기 이름과 RAG 제목 중복을 확인해 선택기 및 테스트 위치 지정을 고쳤다.
- `scripts/setup.ps1` 기존 모델 재사용을 확인했다. PowerShell 5.1에서 저장된 프로세스 배열을 직접 순회하도록 종료를 수정한 뒤 `start.bat`의 API 정상 응답, Vite HTTP 200, `stop.bat`의 두 포트 종료를 검증했다.
- 로컬 Ollama 검색 답변 평가가 완료됐다. 8개 질문의 정확한 근거 집합 일치율이 3개 방식 모두 25%였다. 근거 선택과 생성 품질을 별도로 봐야 한다. [생성 평가 결과](experiment-results/rag-answers.json)
- Ollama 보고서 생성과 MCP 영향 조회를 함께 실행했다. 실모델의 선택 분기 예시에서는 직접 평가로 진행했고, 허용된 도구 호출과 잘못된 인수 거부는 HTTP 스텁 테스트로 검증했다.

## 남은 범위

- OpenAI·Gemini는 어댑터만 구현했다. 실제 클라우드 키 호출은 미검증이며 API 키가 필요하다.
- Prometheus, Grafana, 실제 서버 수집, AWS 배포, 추가 LLM·임베딩 비교와 k6는 미구현이다.
- Dijkstra·PageRank, Polling·WebSocket은 정성 비교 범위다. GitHub Actions는 저장소 설정을 작성했고 GitHub Actions에서 Pytest 17건 통과(로컬 DB 통합 테스트 1건 건너뜀), 프런트엔드 빌드 성공, Playwright E2E 2건 통과를 확인했다.
- 기본 시뮬레이션 전체가 한 날짜의 고정 시드에서 생성된다. 보고서 이력은 SQLite에 남고 승인 대기 상태는 API 프로세스 메모리에만 보존된다.
