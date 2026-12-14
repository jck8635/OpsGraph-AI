# 실행과 실험 재현

모든 명령은 PowerShell의 `D:\OpsGraph-AI`에서 실행한다.

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup.ps1 -Python 'C:/Python312/python.exe'
.\start.bat
.\stop.bat
powershell -ExecutionPolicy Bypass -File scripts/experiments.ps1
powershell -ExecutionPolicy Bypass -File scripts/test.ps1
```

학습만 다시 실행하려면 `..venv312\Scripts\python.exe -m experiments.train`을 실행한다. 데이터 생성은 `-m experiments.dataset`, 결과 문서 갱신은 `-m experiments.report`다. 새 모델을 서비스에 적용하려면 정지 후 재시작한다. UI 로그는 `.runtime/ui-error.log`, API 로그는 `.runtime/api-error.log`에서 확인한다.

브라우저 테스트를 실행할 때는 먼저 `.stop.bat`으로 기존 서비스를 종료한다. `npm.cmd --prefix frontend exec -- playwright install chromium`을 한 번 실행한 다음 `powershell -ExecutionPolicy Bypass -File scripts/test.ps1 -E2E`를 실행한다.

VS Code에서는 `Ctrl+Shift+D` → **OpsGraph full stack** → **F5**를 선택한다.

## PostgreSQL과 Neo4j

Docker Desktop을 시작한 뒤 `.env`에서 다음 네 값을 채운다. 비밀번호를 두 개 지정하고 DSN에는 PostgreSQL 비밀번호의 URL 인코딩 값을 넣는다.

```dotenv
POSTGRES_PASSWORD=...
POSTGRES_DSN=postgresql://opsgraph:...@127.0.0.1:5433/opsgraph
NEO4J_URI=bolt://127.0.0.1:7687
NEO4J_PASSWORD=...
```

```powershell
docker compose up -d --wait
.\.venv312\Scripts\python.exe -m backend.knowledge
powershell -ExecutionPolicy Bypass -File scripts/experiments.ps1 -Database
docker compose down
```

PostgreSQL은 호스트 `127.0.0.1:5433`, DB와 사용자는 `opsgraph`다. 컨테이너에서 SQL을 열려면 `docker compose exec postgres psql -U opsgraph -d opsgraph`를 실행한다. Neo4j Browser는 [http://127.0.0.1:7474](http://127.0.0.1:7474)에서 `neo4j` 사용자와 환경 변수에 설정한 비밀번호로 접속한다.

임시 자격 증명과 볼륨을 사용해 DB 통합 테스트와 비교만 실행하려면 기존 DB를 정지하고 `powershell -ExecutionPolicy Bypass -File scripts/database-benchmark.ps1 -TearDown`을 실행한다.

MCP stdio 왕복은 `..venv312\Scripts\python.exe -m backend.mcp_client`로 실행한다. MCP 클라이언트는 현재 인터프리터를 사용해 같은 프로젝트의 조회 서버를 시작한다.

로컬 모델을 이미 내려받았다면 `powershell -ExecutionPolicy Bypass -File scripts/database-benchmark.ps1 -TearDown -AnswersOnly -OllamaModel qwen3:1.7b`로 실제 답변 평가를 다시 실행한다. 정답 근거 ID 일치, 원문 인용 여부, 전체 시간과 토큰을 집계한다.

`.env`에 `LLM_PROVIDER=ollama`, `LLM_MODEL`, `OPSGRAPH_IMPACT_TRANSPORT=mcp`를 설정하고 `..venv312\Scripts\python.exe -m scripts.provider_smoke`를 실행하면 실제 보고서 생성과 MCP 영향 범위 호출을 점검한다.
