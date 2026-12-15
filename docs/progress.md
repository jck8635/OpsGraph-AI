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

- AWS EC2·Vercel 배포 설정과 Windows Ollama Gateway를 추가했다. 로컬에서 Python 19건 통과·DB 1건 조건부 건너뜀, Chromium E2E 2건 통과, Linux 이미지·Compose·Nginx 인증 및 SSE·Neo4j·PostgreSQL 검증과 실제 Ollama Gateway 호출을 완료했다. AWS, Vercel, Cloudflare 실배포는 미검증이다. [배포 검증 기록](deployment-decisions.md#검증-기록)
- PPT 시연용으로 기존 PostgreSQL `db_delay` 테스트 구간을 별도 로컬 프로세스에서 재생했다. Playwright Chromium으로 대시보드, 영향 그래프, 실제 Ollama 한국어 보고서, 승인 대기 화면을 캡처했다. 대시보드와 AI 분석의 최고 이상 점수 관측값, 잠재 영향 서비스, 승인 후 별도 이력 저장을 확인했다. [캡처와 실행 조건](screenshots/README.md)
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

- Vercel Hobby의 프런트엔드 배포, Render Free의 API health·CORS·인증, Vercel에서 데모 코드로 대시보드 접속을 확인했다. Render의 Bolt 연결에서 readiness가 503을 반환해 Aura HTTPS Query API를 적용했다. 새 코드로 실제 AuraDB 시드와 PostgreSQL 근거 조회를 검증했다.

- OpsGraph 전용 AuraDB Free에 기존 합성 데이터 시드를 HTTPS Query API로 적재해 서비스 노드 6개와 근거 노드 8개를 확인했다. 이 인스턴스의 다운로드 파일이 별도 DB 이름을 제공하므로 Neo4j 질의와 공개 배포에 `NEO4J_DATABASE`를 연결했다.

- 단기 AWS 시연을 위한 EC2 자동 중지 타이머 스크립트와 사용법을 추가했다. Bash 구문과 잘못된 날짜 형식 거부를 확인했다. AWS 로그인과 인스턴스 생성, 타이머 적용은 미실행이다.
- Windows Docker Desktop의 디스크 이미지를 `D:\DockerDesktop-Data\DockerDesktopWSL`로 이전했다. C 드라이브 여유 공간은 1.57GiB에서 7.91GiB로 늘었다. 기존 PostgreSQL 및 Neo4j 컨테이너를 다시 실행하고 상태 검사, PostgreSQL `SELECT 1`, Neo4j 서비스 노드 6개 조회를 확인했다. 로컬 Vite, API, readiness, PostgreSQL 이상 탐지·영향 범위·검색 요청과 실제 Ollama `qwen3:1.7b` 응답을 확인했다. Cloudflare 프로세스 실행을 확인했으며 외부 요청은 검증하지 않았다.
- 무료 시연 배포 기본 경로를 Vercel Hobby, Render Free, Neo4j AuraDB Free, 기존 Cloudflare·Ollama로 바꿨다. Render Blueprint 파싱, 배포 대상 Pytest 2건, Vite 빌드를 통과했다. 전체 Pytest는 19건이 통과했고 로컬 PostgreSQL 인증이 실패하여 통합 테스트 1건이 실패했다. Render, AuraDB, Vercel, 기존 Tunnel·Access의 원격 연결은 미검증이다.
- AWS 배포 준비를 위한 Linux AMD64 프로덕션 이미지, Vercel 연결, EC2 Compose와 Nginx, 백업 및 재배포, GitHub Actions 릴리스와 OpsGraph Gateway를 작성했다. Pytest 19건 통과·1건 조건부 건너뜀, Chromium E2E 2건 통과, 프런트엔드 빌드 및 Bash 구문 검사를 확인했다.
- 격리한 Compose에서 API 인증·CORS·health, Neo4j 검색, PostgreSQL 연결, Nginx를 통한 모의 LLM 분석 SSE·승인 저장을 검증했다. 중지·재시작 후 SQLite 데이터 보존과 세 저장소의 백업 파일 검사를 완료했다. 실제 Ollama 호출은 별도 로컬 Gateway에서 확인했다.
- EC2 실측, GitHub 원격 릴리스와 SSM/OIDC, Vercel, Cloudflare Access 및 PickME와의 동시 호출은 미검증이다. [배포 검증 기록](deployment-decisions.md#검증-기록)

- OpenAI·Gemini는 어댑터만 구현했다. 실제 클라우드 키 호출은 미검증이며 API 키가 필요하다.
- Prometheus, Grafana, 실제 서버 수집, AWS 배포, 추가 LLM·임베딩 비교와 k6는 미구현이다.
- Dijkstra·PageRank, Polling·WebSocket은 정성 비교 범위다. 초기 커밋 `d2f847c`의 원격 CI는 Pytest 17건과 Playwright 2건 통과 및 프런트엔드 빌드 성공을 기록했다. 신규 배포 워크플로의 원격 실행은 미검증이다. [초기 원격 CI](https://github.com/jck8635/OpsGraph-AI/actions/runs/49201002412)
- 기본 시뮬레이션 전체가 한 날짜의 고정 시드에서 생성된다. 보고서 이력은 SQLite에 남고 승인 대기 상태는 API 프로세스 메모리에만 보존된다.
