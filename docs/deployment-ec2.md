# OpsGraph AI 배포 가이드

서울 리전 EC2에서 API·그래프·이력을 실행하고, Vercel에 프런트엔드를 배포한다. Ollama는 기존 Windows PC에서 계속 실행한다. 이 문서는 리소스를 생성하기 전에 확인할 값과 설치 순서를 설명한다.

## 1. 배포 대상과 사양

| 항목 | 기본 구성 |
|---|---|
| Vercel | 개인·비상업 포트폴리오용 Hobby, 루트 디렉터리 `frontend`, Vite 정적 빌드 |
| EC2 | 서울 `ap-northeast-2`, Ubuntu 24.04 LTS x86-64, t3.medium, gp3 30GiB, CPU credits Standard |
| API | FastAPI 단일 워커. 학습은 이미지 빌드에서 실행하고 런타임은 LOF 모델과 데이터만 읽는다. |
| DB | SQLite 이력, Neo4j 지식 검색, PostgreSQL은 기존 비교 실험용 선택 프로필 |
| HTTPS | 브라우저에서 Vercel 및 Cloudflare까지 HTTPS. EC2의 Cloudflare 커넥터에서 Nginx까지는 같은 Docker 네트워크의 HTTP를 사용한다. |
| LLM | EC2 FastAPI가 Cloudflare Access를 통과해 Windows의 OpsGraph Gateway를 호출하고, Gateway가 기존 Ollama의 `qwen3:1.7b`를 호출한다. |

t3.medium 4GiB는 상시 모델 학습과 로컬 LLM을 EC2에서 제외했을 때의 시작점이다. API 768MiB, Neo4j 1,400MiB, Nginx 96MiB, 커넥터 160MiB의 상한을 두고 Ubuntu와 Docker에 남은 메모리를 확보한다. PostgreSQL 프로필을 올리면 384MiB 상한이 추가된다. Neo4j 초기화, 컨테이너 이미지 보관, 백업을 고려해 gp3 30GiB부터 시작한다. 로컬 컨테이너 측정과 EC2 실측은 구분하며, 도입 직후 `docker stats`, `free -h`, `df -h`, CloudWatch CPU·credit 지표로 확인한다. [비용과 기술 비교](deployment-decisions.md)

```mermaid
flowchart LR
  B[브라우저] -->|HTTPS UI| V[Vercel 정적 프런트엔드]
  B -->|HTTPS API + 데모 접근 코드| E[Cloudflare API 호스트]
  E -->|EC2 전용 Tunnel| N[Nginx 내부 origin]
  N -->|REST / SSE| A[EC2 FastAPI]
  A --> S[(SQLite 승인 이력)]
  A --> G[(Neo4j 지식 그래프)]
  P[(PostgreSQL)] -. 비교 실험 프로필 .- G
  A -->|HTTPS + Access Service Token| C[Cloudflare Access]
  C -->|Windows PC Tunnel| L[OpsGraph Gateway 127.0.0.1:19381]
  L --> O[공유 Ollama 127.0.0.1:11434]
  K[기존 PickME Gateway] --> O
  GH[GitHub Actions] -->|이미지| R[GHCR]
  GH -->|OIDC 및 고정 SSM 문서| A
  R -->|digest pull| A
```

## 2. 사전 준비와 PickME 분리

- **Windows PC**는 기존 Python 가상환경, Ollama, cloudflared를 사용한다. `ollama list`에서 `qwen3:1.7b`를 확인한다. PC와 모델 제공 프로세스가 켜져 있어야 LLM 분석이 동작한다.
- **EC2**에는 Docker Engine, Compose v2, Git, SSM Agent가 필요하다. Docker는 [초기화 스크립트](../deploy/bootstrap-ec2.sh)가 설치한다. 로컬 운영자 PC의 AWS CLI는 선택이다. AWS 콘솔의 Session Manager로도 진행할 수 있다.
- **계정**은 기존 도메인을 관리하는 Cloudflare, GitHub Packages를 사용할 GitHub, Vercel, AWS가 필요하다. 도메인의 정확한 기존 라우트·Access 정책·토큰 만료일은 로컬에서 확인되지 않았다. Cloudflare 대시보드에서 먼저 확인한다.
- 확인한 PickME Gateway는 `POST /generate`, `gemma4:e2b`, 프롬프트 문자열을 사용한다. OpsGraph는 `POST /api/chat`, `qwen3:1.7b`, JSON Schema를 사용한다. Ollama 데몬을 공유하되 두 Gateway는 별도 프로세스로 운용한다.

### 2.1 Windows Gateway 기동

프로젝트 루트에 `.env.gateway`를 생성한다. PowerShell에서 파일을 열고 아래 두 값을 저장한다.

```dotenv
OPSGRAPH_GATEWAY_KEY=여기에_별도로_생성한_랜덤_비밀
OPSGRAPH_GATEWAY_MODEL=qwen3:1.7b
```

권장 생성 명령은 `.\.venv312\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"`이다. 생성한 값은 EC2의 `OPSGRAPH_GATEWAY_KEY`와 일치시킨다. 브라우저 접근 코드와는 별도로 생성한다.

```powershell
cd D:\OpsGraph-AI
powershell -NoProfile -ExecutionPolicy Bypass -File deploy/start-gateway.ps1
```

이 터미널은 시연 중 유지한다. Gateway는 `127.0.0.1:19381`에서만 듣는다. Windows 부팅 후 자동 시작이 필요할 때는 별도 작업 스케줄러 작업으로 이 명령을 등록한다. PickME 서비스나 공용 Ollama 환경 변수는 변경하지 않는다.

### 2.2 Cloudflare 설정 (운영자 승인 후)

아래 호스트의 `example.com`을 기존 도메인으로 치환한다. 먼저 기존 PickME 호스트와 다른 이름인지 확인한다.

1. **Ollama Gateway용** `opsgraph-llm.example.com`을 만들고 Cloudflare Zero Trust의 Access에서 이 호스트 전용 Self-hosted 앱을 생성한다. OpsGraph 전용 Service Token을 만들고, 이 토큰만 허용하는 **Service Auth** 정책을 추가한다. Bypass 또는 Everyone 허용 정책은 추가하지 않는다. Client ID와 Secret을 EC2의 비밀 파일에 저장한다.
2. 접속이 보호된 뒤 Windows에서 현재 실행 중인 기존 Tunnel에 **새 Published application route**를 추가해 `http://127.0.0.1:19381`로 연결한다. 기존 PickME 호스트·Access 앱·Tunnel 토큰은 보존한다. 관리 권한이 없거나 로컬 관리 방식 변경이 기존 커넥터 재시작을 요구하면 **OpsGraph용 별도 Windows Tunnel**을 만들어 같은 포트에 연결한다.
3. **EC2 API용** `opsgraph-api.example.com`은 새 EC2 전용 Tunnel을 사용한다. EC2와 기존 Windows 커넥터를 하나의 Tunnel 토큰으로 실행하면 요청이 origin이 없는 커넥터로 갈 수 있다. EC2 Tunnel의 HTTP origin은 `http://nginx:8080`이다. Tunnel 토큰을 EC2의 `deploy/.env.tunnel`에만 넣는다.
4. API 호스트에서 HTTPS 강제를 설정하고 API 응답이 캐시되지 않도록 Cache Rule이 있다면 `/api/*`를 Bypass cache로 지정한다. 브라우저 API는 앱의 데모 접근 코드와 정확한 CORS 허용 origin으로 제한한다. Cloudflare **Service Token은 EC2→Ollama 경로 전용**이며 브라우저에 배포하지 않는다.

[Cloudflare Tunnel 라우팅](https://developers.cloudflare.com/tunnel/get-started/) · [Access Service Token](https://developers.cloudflare.com/cloudflare-one/access-controls/service-credentials/service-tokens/) · [Tunnel 토큰](https://developers.cloudflare.com/tunnel/reference/tunnel-tokens/)

## 3. AWS 콘솔에서 EC2 만들기 (운영자 승인 후)

1. 콘솔 상단에서 **Asia Pacific (Seoul)**을 선택한다. EC2의 **Launch instances**에서 이름과 태그를 예를 들어 `OpsGraph-AI`로 설정한다. Canonical Ubuntu Server **24.04 LTS x86-64**를 선택하고 **t3.medium**을 고른다.
2. 인터넷 게이트웨이로 연결된 public subnet과 **자동 공인 IPv4**를 선택한다. Elastic IP는 할당하지 않는다. Security Group을 별도로 만들고 **인바운드 규칙을 비운다**. Session Manager와 Tunnel은 인스턴스에서 외부로 연결한다. 초기 아웃바운드는 패키지/이미지 설치, SSM HTTPS와 Cloudflare 터널의 TCP·UDP 7844를 허용한다. 사내정책상 제한하려면 먼저 설치·업데이트와 SSM/Tunnel 접속을 확인한 다음 범위를 좁힌다.
3. 루트 볼륨은 **30GiB gp3, 암호화 사용, 기본 IOPS·처리량**으로 지정한다. 인스턴스 삭제 시 볼륨을 삭제할지 선택한다. 삭제 전 백업을 내리는 방식이면 Delete on termination을 켜고 관리하는 편이 단순하다. Advanced details에서 **IMDSv2 required**와 **CPU credits Standard**를 선택한다. 모니터링은 기본 CloudWatch로 시작한다.
4. EC2 역할은 신뢰 주체 `ec2.amazonaws.com`과 SSM 관리용 `AmazonSSMManagedInstanceCore`만 가진 별도 Instance Profile을 연결한다. 운영자 IAM에는 해당 인스턴스의 Session Manager 세션과 필요한 EC2 시작·중지 권한을 준다. SSH 대안이 꼭 필요한 경우에만 22번을 자신의 고정 IP `/32`나 VPN 범위로 제한하고 사용 후 닫는다.
5. **Connect → Session Manager**로 진입한다. SSM 노드가 안 보이면 IAM 프로필, SSM Agent, DNS와 outbound 443을 확인한다. SSM 사용자에 sudo 권한이 있어야 하며, 브라우저 세션이 없는 환경에서 AWS CLI로 접속할 경우 Session Manager Plugin도 설치한다.

SSM Agent가 빠진 Ubuntu 이미지라면 인스턴스 생성 시 **Advanced details → User data**에 다음 초기 명령을 넣는다. 표준 이미지에 이미 설치되어 있다면 건너뛴다.

```bash
#!/bin/bash
set -e
snap list amazon-ssm-agent >/dev/null 2>&1 || snap install amazon-ssm-agent --classic
snap start amazon-ssm-agent
```

[EC2 무료 혜택](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-free-tier-usage.html) · [SSM 설정](https://docs.aws.amazon.com/systems-manager/latest/userguide/run-command-setting-up.html) · [Tunnel 연결 요구 사항](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/configure-tunnels/tunnel-with-firewall/)

## 4. EC2 설치와 환경 변수

로컬 변경을 검토하여 GitHub에 커밋한 뒤 진행한다. 비공개 저장소라면 EC2에 승인된 읽기 전용 Git 접근을 준비한다. 설치 후 `/opt/opsgraph`와 배포 스크립트를 일반 사용자나 애플리케이션 컨테이너가 수정할 수 없도록 관리한다. SSM 배포는 이 경로의 명령을 root로 실행한다.

```bash
command -v git >/dev/null || { sudo apt-get update && sudo apt-get install -y git; }
sudo git clone https://github.com/jck8635/OpsGraph-AI.git /opt/opsgraph
cd /opt/opsgraph
sudo bash deploy/bootstrap-ec2.sh
sudo install -m 600 deploy/.env.example deploy/.env.production
sudoedit deploy/.env.production
```

| 위치 | 항목 | 입력 방식 |
|---|---|---|
| EC2 `deploy/.env.production` | `OPSGRAPH_IMAGE` | GHCR 저장소 주소. 프로젝트 기본값 `ghcr.io/jck8635/opsgraph-ai` |
| EC2 동일 파일 | `OPSGRAPH_FRONTEND_ORIGIN` | 실제 Vercel 프로덕션 URL의 origin. 예 `https://opsgraph-example.vercel.app`. 마지막 슬래시와 경로 없이 지정 |
| EC2 동일 파일 | `OPSGRAPH_DEMO_TOKEN` | 랜덤 32바이트 이상. 시연 대상자에게만 전달하고 브라우저 접근 코드로 입력 |
| EC2 동일 파일 | `NEO4J_PASSWORD`, `POSTGRES_PASSWORD` | 각 DB의 별도 비밀번호. PostgreSQL은 `bench` 프로필을 사용할 때만 필요 |
| EC2 동일 파일 | `LLM_PROVIDER`, `LLM_MODEL`, `OLLAMA_URL` | `ollama`, `qwen3:1.7b`, `https://opsgraph-llm.example.com`. Gateway 승인 전 로컬 스모크는 `LLM_PROVIDER=mock` |
| EC2 동일 파일 | `CF_ACCESS_CLIENT_ID`, `CF_ACCESS_CLIENT_SECRET`, `OPSGRAPH_GATEWAY_KEY` | OpsGraph 전용 Access 토큰 및 Windows Gateway와 동일한 키 |
| EC2 동일 파일 | `COMPOSE_PROFILES` | EC2 Tunnel 설정 후 `edge`. PostgreSQL 선택 실행은 `edge,bench`와 별도 DB 비밀번호 |
| EC2 `deploy/.env.tunnel` | `TUNNEL_TOKEN` | EC2 전용 Tunnel의 커넥터 토큰. `sudo install -m 600 /dev/null deploy/.env.tunnel` 후 `sudoedit`로 입력 |
| Vercel | `VITE_OPSGRAPH_API_URL` | `https://opsgraph-api.example.com`. 공개 주소만 넣는다. |

EC2는 Windows 개발용 루트 `.env`를 사용하지 않는다. GitHub에 있는 GHCR 패키지가 비공개라면 EC2에서 범위가 제한된 Packages 읽기 자격 증명을 `sudo docker login ghcr.io --password-stdin`으로 입력한다. 로그인은 root의 Docker 저장소를 사용한다. 공개 이미지로 운영한다면 해당 패키지의 공개 여부는 직접 결정한다.

## 5. 첫 배포와 Vercel

1. GitHub **Actions → OpsGraph Release → Run workflow**를 `main`에서 실행한다. 첫 빌드는 `deploy=false`로 실행한다. 작업 요약에 표시된 이미지 digest를 복사한다. 빌드는 학습된 LOF 아티팩트를 만들고 이미지 내부에서 이를 읽을 수 있는지 확인한다.
2. EC2 Session Manager에서 다음을 실행한다. SHA 자리에 작업 요약의 실제 digest를 넣는다.

```bash
cd /opt/opsgraph
sudo bash deploy/ops.sh deploy sha256:IMAGE_DIGEST
sudo systemctl start opsgraph
sudo bash deploy/ops.sh status
curl -fsS http://127.0.0.1:8080/api/ready
```

3. `edge` 프로필과 EC2 Tunnel 설정이 완료되면 `https://opsgraph-api.example.com/api/health`가 응답하는지 확인한다. Nginx의 로컬 8080만 노출하고 호스트 SG 인바운드는 그대로 닫아 둔다.
4. Vercel에서 GitHub 저장소를 가져와 **Root Directory = frontend**, Framework Vite를 선택한다. `VITE_OPSGRAPH_API_URL`을 Production 환경 변수로 저장하고 배포한다. EC2의 허용 origin이 실제 Vercel 프로덕션 도메인과 다르면 수정 후 API 컨테이너를 다시 시작한다. Vercel 미리보기 도메인은 생산 API CORS 허용 범위에 포함되지 않는다.
5. 브라우저에서 Vercel 화면을 열어 접근 코드를 입력한다. 모델 비교·그래프를 열고 공개해도 되는 합성 시나리오로 승인 흐름을 확인한다. 승인 대기는 프로세스 메모리이므로 재배포 사이에는 남지 않는다. 저장된 보고서는 SQLite 볼륨에 남는다.

프로덕션은 Neo4j 검색과 직접 영향 조회를 사용한다. Windows Gateway는 보고서 생성만 허용하므로 Compose에서 `OLLAMA_TOOL_CALLING=0`을 지정한다. 기존 로컬 앱의 MCP·도구 선택 설정은 개발 환경에서 계속 사용할 수 있다.

[Vercel Hobby 조건](https://vercel.com/docs/plans/hobby)

## 6. CI/CD, 재배포와 중지

기존 CI는 푸시와 PR에서 데이터 생성·모델 학습·Pytest·빌드·E2E를 실행한다. 새 Release 워크플로는 `main`에서 수동으로 실행한다. 빌드만 실행하는 것이 기본이며 `deploy=true`를 선택한 실행만 SSM을 호출한다.

1. AWS IAM에 `token.actions.githubusercontent.com` OIDC 공급자를 추가한다. [OIDC 신뢰 템플릿](../deploy/iam-github-trust.example.json)과 [배포 권한 템플릿](../deploy/iam-github-policy.example.json)의 계정 ID와 EC2 ID를 치환하여 역할을 만든다. 저장소 관리자 외에 이 역할을 변경할 수 있는 권한을 제한한다.
2. Systems Manager **Documents → Create document**에서 Command 문서 `OpsGraphDeploy`를 만든다. [제공 YAML](../deploy/ssm-deploy.yml)을 사용한다. SSM Agent **3.3.2746.0 이상**이 필요하다. GitHub 역할은 해당 문서와 단일 인스턴스에만 명령을 보낼 수 있다.
3. GitHub **Settings → Environments → production**에서 `main`만 배포하도록 제한한다. 요금제에서 지원하면 승인 리뷰어를 지정한다. Environment Variables에 `AWS_DEPLOY_ROLE_ARN`, `EC2_INSTANCE_ID`를 등록한다. AWS 장기 키나 Gateway 비밀은 GitHub에 넣지 않는다.
4. 코드 재배포는 동일 워크플로를 `deploy=true`로 실행한다. 이미지 검증 후 Digest를 SSM으로 넘긴다. 실패하면 서버 스크립트가 이전 성공 digest의 서비스를 다시 시작한다. **Compose·Nginx·SSM 문서 자체의 변경은** EC2에서 검토 후 배포 파일을 `git pull --ff-only`로 갱신한다. DB 변경은 별도 백업 및 복구 검증 후 진행한다.
5. 수동 롤백은 검증된 예전 digest로 `sudo bash deploy/ops.sh deploy sha256:OLD_DIGEST`를 실행한다. 스크립트는 DB 볼륨을 유지한다.

```bash
sudo systemctl start opsgraph
sudo systemctl stop opsgraph
sudo bash deploy/ops.sh status
sudo bash deploy/ops.sh backup
```

서비스 중지 후에도 EC2가 Running이면 EC2 요금이 발생한다. 시연을 마쳤으면 **EC2 콘솔 → Instance state → Stop instance**를 선택한다. EC2를 다시 시작하면 Docker와 systemd가 마지막 성공 릴리스를 실행한다. Cloudflare Tunnel이 연결되면 API 도메인은 이전과 동일하다.

### 시연 종료 시각에 EC2 자동 중지

EC2의 **Instance initiated shutdown behavior**가 **Stop**인지 확인한다. EBS를 보존하며 종료 이후에도 EBS 비용은 발생한다. Session Manager에서 아래 예시의 UTC 날짜를 시연 종료 시각에 맞게 바꿔 실행한다. 예시의 `2026-12-16 08:00:00 UTC`는 한국 시간 12월 16일 오후 5시다.

```bash
sudo bash deploy/schedule-ec2-stop.sh '2026-12-16 08:00:00 UTC'
```

타이머가 표시하는 다음 실행 시각을 확인한다. 17시 이후에는 EC2 콘솔에서 `Stopped` 상태를 확인한다. 자동 중지를 취소하려면 `sudo systemctl disable --now opsgraph-demo-stop.timer`를 실행한다. [EC2 종료 동작 설정](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/Using_ChangingInstanceInitiatedShutdownBehavior.html)

[SSM 환경 변수 보간](https://docs.aws.amazon.com/systems-manager/latest/userguide/parameter-troubleshooting.html) · [GitHub AWS OIDC](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws)

## 7. DB 보존과 백업

| 데이터 | 보관 방법 |
|---|---|
| 승인된 보고서 | `opsgraph-prod_reports` 볼륨의 SQLite. SQLite online backup 및 integrity check 수행 |
| Neo4j | `opsgraph-prod_graph` 볼륨. Neo4j를 잠시 중지한 뒤 cold tar 백업, 목록 읽기로 아카이브 확인, 종료 시 재시작 |
| PostgreSQL | 선택 프로필 `opsgraph-prod_benchmark` 볼륨. 실행 중이면 `pg_dump -Fc`와 `pg_restore -l` 확인 |

`deploy/ops.sh backup`은 `/opt/opsgraph/backups` 아래 UTC 날짜 디렉터리를 만들고 성공 시 `COMPLETE`를 기록한다. 같은 EBS에 둔 백업은 인스턴스 종료·볼륨 삭제에 대비한 외부 사본이 필요하다. 개인 PC의 암호화 저장소로 복사하거나 비용을 확인한 뒤 EBS 스냅샷을 사용한다. 복구할 때는 **새 테스트 볼륨**으로 먼저 검증한다. SQLite 파일은 동일한 UID 10001로 소유권을 맞추고, Neo4j tar는 동일 버전의 중지된 새 볼륨에 풀고, PostgreSQL dump는 새 DB에 `pg_restore`로 읽는다. 운영 볼륨 교체는 승인 및 검증 후 진행한다.

## 8. 검증과 장애 대응

```bash
cd /opt/opsgraph/deploy
sudo docker compose --env-file .env.production --env-file .env.release -f compose.yml exec -T api python -m deploy.smoke --origin http://nginx:8080
# Cloudflare Access와 Windows Gateway가 준비된 뒤 분석 1회
sudo docker compose --env-file .env.production --env-file .env.release -f compose.yml exec -T api python -m deploy.smoke --origin http://nginx:8080 --ollama
sudo docker compose --env-file .env.production --env-file .env.release -f compose.yml logs --tail=100 api nginx neo4j tunnel
sudo docker stats --no-stream
free -h
df -h /
```

- **Health는 성공하고 Ready는 실패**하면 Neo4j 비밀번호와 볼륨의 기존 초기 자격 증명, 시작 지연, 메모리를 확인한다. 첫 설치에서 seed는 배포 명령이 실행한다.
- **Vercel에서 요청 실패**는 브라우저의 요청 주소와 origin 설정을 비교한다. Vercel 빌드 환경 변수를 바꾸면 재빌드한다. Cloudflare API 호스트를 열어 `/api/health`와 직접 응답을 점검한다.
- **Ollama 분석 실패**는 Windows 터널 연결, Gateway 프로세스, Access 토큰 만료, Windows PC 절전, `ollama ps`를 확인한다. Gateway는 동시에 OpsGraph 요청 하나만 실행한다. 두 프로젝트의 모델이 서로 메모리에서 밀려나면 비시연 시간대를 분리한다.
- **분석 스트림이 끝까지 표시되지 않음**은 Nginx 버퍼링, 브라우저 Network의 SSE 이벤트, 100초 앱 제한, 110초 Nginx 읽기 제한을 확인한다. 호출이 Ollama에 전달되면 70초 Gateway, 75초 API 모델 읽기 제한이 적용된다.
- **서버 재부팅 후 접속 실패**면 `systemctl status opsgraph docker`, `journalctl -u opsgraph -n 100`, Compose 상태를 확인한다. 로그는 서비스당 5MiB × 3으로 회전하며 Neo4j 파일 로그와 EBS 사용량도 별도로 확인한다.

로컬 Windows에서는 기존 `start.bat`과 `stop.bat`을 사용한다. AWS·Vercel·Cloudflare 실배포 검증은 로컬 결과와 구분한다. [검증 기록](deployment-decisions.md#검증-기록)

## 9. 비용 알림과 삭제

AWS **Billing and Cost Management → Budgets → Create budget → Cost budget**에서 월 **USD 20**으로 시작하고, 실제 **50%·80%·100%**와 예측 **100%**를 이메일로 받도록 설정한다. 크레딧 차감 전 지출도 보고 싶다면 크레딧·환불을 제외한 비용 범위를 별도 확인한다. 알림은 지출 차단이나 즉시 종료를 의미하지 않는다.

영구 종료는 데이터 보관 여부를 결정한 후 한다. 콘솔에서 승인된 인스턴스를 **Terminate**하고 연결·잔존 EBS와 EBS 스냅샷을 확인한다. 필요한 외부 백업을 검증한 뒤 불필요한 볼륨·스냅샷을 직접 삭제한다. Elastic IP를 별도로 만들었다면 Release한다. OpsGraph용 Tunnel route, Access 토큰, Vercel 프로젝트, GitHub IAM 역할은 각각 전용 항목만 분리해 정리한다. 기본 구성에는 NAT Gateway, Load Balancer, RDS, AWS GPU가 없다.

[AWS Budgets](https://docs.aws.amazon.com/cost-management/latest/userguide/create-cost-budget.html) · [월 예상 비용](deployment-decisions.md#서울-리전-월-예상-비용)
