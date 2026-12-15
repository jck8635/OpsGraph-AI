# OpsGraph AI 무료 배포

Vercel Hobby에 화면, Render Free에 API, Neo4j AuraDB Free에 합성 서비스 그래프를 둔다. 실제 AI 분석은 기존 Cloudflare Tunnel과 Access를 거쳐 집 PC의 Ollama를 호출한다. Render가 발급하는 HTTPS 주소를 API에 그대로 사용한다.

```mermaid
flowchart LR
  Browser["브라우저 · 데모 접근 코드"] --> Vercel["Vercel Hobby"]
  Browser --> Render["Render Free · HTTPS API"]
  Render --> Aura["Neo4j AuraDB Free"]
  Render --> Access["Cloudflare Access · 서비스 토큰"]
  Access --> Tunnel["기존 Windows Tunnel"]
  Tunnel --> Gateway["OpsGraph Gateway · 127.0.0.1:19381"]
  Gateway --> Ollama["기존 로컬 Ollama"]
```

## 1. GitHub와 Vercel 준비

1. `render.yaml`, `Dockerfile`, 프런트엔드 변경을 GitHub `main`에 올린다. 실제 `.env`와 자격 증명은 로컬에 둔다.
2. Vercel에서 **Hobby → Add New → Project**로 GitHub 저장소를 가져온다. Root Directory는 `frontend`, Framework Preset은 **Vite**로 지정한다.
3. 첫 배포로 실제 Vercel 프로덕션 주소를 확인한다. Render를 연결한 뒤 환경변수를 추가하고 다시 배포한다.

## 2. 합성 Neo4j 데이터 준비

Neo4j Aura 콘솔에서 **AuraDB Free** 전용 인스턴스를 만들고 접속 정보를 받는다. 기존 PickME DB에 seed를 실행하면 안 된다. 아래 PowerShell 명령은 프로젝트에서 실행한다. URI와 비밀번호는 전용 Free 인스턴스의 값을 입력하며, 비밀번호는 명령 기록에 남기지 않는다.

```powershell
$env:NEO4J_URI = Read-Host 'OpsGraph AuraDB neo4j+s:// 주소'
$env:NEO4J_DATABASE = Read-Host '접속 파일의 NEO4J_DATABASE'
$env:NEO4J_HTTP_API = '1'
$env:NEO4J_USER = Read-Host '접속 파일의 NEO4J_USERNAME'
$auraPassword = Read-Host 'OpsGraph AuraDB 비밀번호' -AsSecureString
$env:NEO4J_PASSWORD = [System.Net.NetworkCredential]::new('', $auraPassword).Password
try {
    .\.venv312\Scripts\python.exe -m backend.knowledge
    if ($LASTEXITCODE -ne 0) { throw 'Neo4j seed failed.' }
}
finally { Remove-Item Env:NEO4J_URI, Env:NEO4J_DATABASE, Env:NEO4J_HTTP_API, Env:NEO4J_USER, Env:NEO4J_PASSWORD; $auraPassword.Dispose() }
```

시드 명령은 전용 DB에 합성 서비스·장애 근거를 적재한다. 개발 가상환경이 없다면 README의 로컬 설치를 먼저 진행한다. [AuraDB Free 한도](https://neo4j.com/docs/aura/quotas-and-limits/)

## 3. Render 배포와 프런트엔드 연결

1. Render에서 **New → Blueprint**를 선택하고 저장소의 `render.yaml`을 사용한다. 생성 목록에 **Docker Web Service / Free** 한 개만 있는지 확인한다.
2. `OPSGRAPH_FRONTEND_ORIGIN`에 1단계의 실제 `https://…vercel.app` 주소를 입력한다. 끝에 슬래시를 붙이지 않는다. `NEO4J_URI`, `NEO4J_DATABASE`, `NEO4J_PASSWORD`에는 Aura의 접속 파일 값을 입력한다. 접속 파일의 `NEO4J_USERNAME`은 Render에서 `NEO4J_USER`에 넣는다.
3. 생성 후 Render에서 `https://…onrender.com/api/health`와 `/api/ready`가 응답하는지 확인한다. `/api/ready`의 503은 Neo4j 연결이나 시드 상태를 점검한다. Render는 `PORT`를 지정하며 Docker는 해당 포트에서 실행된다.
4. Vercel의 **Settings → Environment Variables → Production**에 `VITE_OPSGRAPH_API_URL=https://…onrender.com`을 등록하고 재배포한다.
5. Vercel 화면에서 Render 환경변수 `OPSGRAPH_DEMO_TOKEN`으로 로그인한다. 이 값은 시연 화면에서 입력하며 Vercel 환경변수에는 넣지 않는다. 대시보드와 그래프부터 확인한다. 기본 분석은 모의 응답이며 아래 연결을 끝낸 뒤 실제 Ollama로 바꾼다.

## 4. 기존 Cloudflare와 Ollama 연결

1. 집 PC에서 `ollama list`로 `qwen3:1.7b`를 확인한다. [Gateway 준비와 기동 명령](docs/deployment-ec2.md#21-windows-gateway-기동)에 따라 OpsGraph 전용 Gateway를 `127.0.0.1:19381`에서 실행한다.
2. 기존 Cloudflare에 **이 Gateway로 연결하는 OpsGraph 전용 주소와 Service Auth 정책**이 이미 있으면 해당 설정을 그대로 사용한다. 현재 계정의 경로와 정책은 미확인 상태다. 주소가 없다면 승인 후 기존 도메인과 Windows Tunnel에 OpsGraph용 호스트를 추가한다. **먼저 Access에서 전용 Service Token만 허용**하고 해당 호스트를 `http://127.0.0.1:19381`에 연결한다. PickME의 호스트, 토큰, 정책은 그대로 유지한다.
3. Render **Environment**에 아래 값을 한 번에 추가하고 재배포한다.

| 변수 | 넣을 값 |
|---|---|
| `LLM_PROVIDER` | `ollama` |
| `LLM_MODEL` | `qwen3:1.7b`. Windows Gateway가 허용하는 모델과 일치해야 한다. |
| `OLLAMA_URL` | OpsGraph 전용 Gateway의 HTTPS 주소. 포트와 경로는 붙이지 않는다. |
| `CF_ACCESS_CLIENT_ID`, `CF_ACCESS_CLIENT_SECRET` | OpsGraph 전용 Access 서비스 토큰 |
| `OPSGRAPH_GATEWAY_KEY` | Windows Gateway에 설정한 동일한 키 |
| `OLLAMA_TOOL_CALLING` | `0` |

4. 인증 없이 Gateway에 접근했을 때 Access에서 차단되는지 확인한다. Vercel에서 PostgreSQL 응답 지연 시나리오를 선택해 한국어 분석과 승인 저장을 확인한다. 집 PC, Gateway, Windows Tunnel이 켜져 있어야 실제 분석이 된다.

[Cloudflare Access 서비스 토큰](https://developers.cloudflare.com/cloudflare-one/access-controls/service-credentials/service-tokens/)

## 무료 플랜에서의 동작

- Render Free는 15분간 요청이 없으면 절전 상태로 들어간다. 시연 직전에 화면을 열어 API 응답을 확인한다. SQLite 승인 이력은 같은 실행 인스턴스 안에서만 보존되며 절전·재시작·재배포 시 사라질 수 있다.
- Neo4j 그래프 데이터는 AuraDB에 보관한다. PostgreSQL은 기존 로컬 실험에 계속 사용한다. Render의 만료형 무료 PostgreSQL은 생성하지 않는다.
- 사용량 한도 안에서 호스팅 추가 비용은 0원 목표다. 기존 도메인 갱신비나 집 PC 전기료는 별도다. AWS 배포 절차는 [이전 EC2 가이드](docs/deployment-ec2.md)에 보관한다.

[Render Free 조건](https://render.com/docs/free) · [Vercel Hobby 조건](https://vercel.com/docs/plans/hobby)
