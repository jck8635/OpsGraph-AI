# 배포 기술 선택과 비용

기준일 2026-12-15. 배포 절차와 환경 변수는 [배포 가이드](../DEPLOYMENT.md)를 참고한다.

## 프로젝트 구조와 배포 영향

| 경로 | 역할과 배포 영향 |
|---|---|
| `frontend/src/`, `frontend/vite.config.ts` | React 화면과 로컬 Vite 프록시. Vercel은 정적 배포이며 API 요청은 `VITE_OPSGRAPH_API_URL`이 가리키는 HTTPS origin으로 보낸다. |
| `backend/main.py`, `agent.py` | FastAPI와 LangGraph/SSE. 단일 워커가 승인 체크포인트를 공유하고, 프로덕션은 데모 접속 코드와 제한된 CORS를 사용한다. |
| `backend/repository.py`, `knowledge.py`, `topology.py` | LOF 추론, SQLite, Neo4j 검색, 내장 그래프 영향 분석. SQLite/Neo4j는 Docker 볼륨에 저장한다. |
| `experiments/`, `data/`, `models/` | CI/이미지 빌드에서 합성 데이터와 아티팩트를 생성한다. 이미지 빌드에서 LOF 선정 여부를 검증한다. PyTorch는 학습 단계에서만 사용한다. |
| `docs/experiment-results/` | 기존 실험 결과를 API에서 읽는다. 이미지 빌드가 새 실험 기록을 기존 포트폴리오 수치에 덮어쓰지 않는다. |
| `deploy/`, `.github/workflows/` | 서버 초기화, reverse proxy, 백업, 릴리스, 로컬 Gateway, CI/SSM. Windows 개발용 Compose 및 시작 스크립트는 기존 흐름을 유지한다. |

## 플랫폼과 LLM 비교

| 선택지 | 이 프로젝트에서의 판단 |
|---|---|
| **EC2 + Compose** | 앱, 그래프 DB, 영속 디스크와 네트워크를 한 호스트에서 직접 운영할 수 있다. 시간 단위 시연에 적합하다. OS 업데이트, 백업, 재기동을 운영자가 관리하고 단일 호스트 장애를 감수한다. |
| **Render** | CI 연동과 TLS 운영이 간단하다. 무료 웹 서비스의 일시 중지·로컬 디스크 제약 때문에 현재 SQLite·Neo4j를 그대로 유지하려면 별도 영속 구성이 필요하다. [Render 무료 제약](https://render.com/docs/free) |
| **Lightsail** | 월 번들 가격과 트래픽 포함량이 예측하기 쉽다. 계속 켜두는 서비스에 비교할 만하다. 이 배포안은 EC2의 시간 기준 운영과 SSM/IAM 구성을 택했다. [Lightsail 번들](https://aws.amazon.com/lightsail/pricing/) |
| **ECS/Fargate** | 컨테이너 관리와 릴리스를 확장하기 좋다. 상시 태스크 CPU·메모리와 상태 저장, 진입점에 대한 비용·운영 설계가 별도로 필요하다. [Fargate 과금](https://aws.amazon.com/fargate/pricing/) |
| **Lambda** | 요청 단위 과금에 유리한 작업에 맞는다. 현재 API의 승인 체크포인트·SQLite·Neo4j를 유지하려면 외부 상태 저장과 요청 흐름 설계를 다시 해야 한다. [Lambda 실행 제약](https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html) |

Compose는 한 호스트에서 Docker 네트워크, 볼륨, 런타임 의존성, 헬스 체크를 함께 관리한다. EC2 API의 Cloudflare Tunnel은 열린 인바운드 포트 없이 고정 호스트명을 제공한다. 기존 Windows Tunnel은 같은 커넥터에서 새 포트로 분기할 수 있는 경우에 재사용한다. 기존 PickME route와 자격 증명을 재사용 서비스에 공유하지 않는다. [Tunnel 및 공개 호스트](https://developers.cloudflare.com/tunnel/concepts/routing/)

| LLM 선택지 | 비용과 운영 |
|---|---|
| **기존 PC Ollama** | AWS 추론 컴퓨팅·클라우드 모델 요청 과금을 피한다. PC 전력과 가동, Tunnel 접속, CPU 콜드 로드에 의존한다. 다른 사용자가 동시에 같은 데몬을 쓸 때 대기나 모델 교체가 발생할 수 있다. |
| **OpenAI·Gemini API** | 로컬 PC 가동 없이 제공자의 처리 용량을 사용한다. 요청/토큰 과금과 할당량을 관리하며 API 키는 서버에 둔다. 구조화 응답의 품질은 같은 질문 세트로 다시 비교해야 한다. |
| **별도 GPU 서버** | 모델 실행 환경과 메모리를 직접 제어한다. 인스턴스 가동 시간, 모델 다운로드, 드라이버와 관측 등 별도 비용이 생긴다. 포트폴리오 시연에는 기존 PC부터 검증한다. |

PickME의 별도 잠금은 PickME Gateway 프로세스 안에서만 적용되고 OpsGraph의 잠금도 마찬가지다. OpsGraph는 한 요청만 전달하며 같은 모델의 병렬 추론을 늘리지 않는다. 두 모델 파일의 크기는 디스크 기준으로 PickME `gemma4:e2b` 약 4.6GB, OpsGraph `qwen3:1.7b` 약 1.4GB였다. 실제 RAM은 모델 적재, KV 캐시, 컨텍스트, GPU offload에 따라 달라진다. Windows 작업 관리자와 `ollama ps`에서 확인한다. 동시 부하 검증 시 두 Gateway에 요청을 동시에 하나씩 보내 상태코드·지연·모델 적재·메모리를 기록한다. 현재 PickME가 사용 중이면 운영 영향 가능성이 있으므로 시연 창을 합의한 뒤 한다. 기존 Ollama 전체 설정 변경은 이 배포에 포함하지 않았다. [Ollama 동시 처리 FAQ](https://docs.ollama.com/faq)

## 서울 리전 월 예상 비용

30일, Linux 공유 On-Demand, 1달러당 **1,350원 가정**, gp3 **30GiB × $0.0912 ≈ $2.74/월**, 자동 할당 공인 IPv4 **$0.005/가동시간**을 합산한다. EBS는 인스턴스 중지 중에도 한 달 내내 보관한다고 가정했다. 세금, 스냅샷, 도메인 갱신, 로컬 전력, 초과 전송, 별도 지원 플랜, 크레딧은 제외했다. 원화는 카드 환율이나 청구 확정액이 아니다. 생성 직전 AWS Pricing Calculator에서 리전·OS·스토리지 단가를 재확인한다. [서울 EC2 단가](https://instances.usage.ai/aws/ec2/region/ap-northeast-2) · [서울 gp3 요율 대조](https://cloudkeep-io.github.io/ebs-pricing/) · [EBS 과금 방식](https://aws.amazon.com/ebs/pricing/) · [공인 IPv4](https://aws.amazon.com/vpc/pricing/) · [AWS 계산기](https://calculator.aws/)

| 인스턴스 | CPU / RAM | EC2 시간당 | 2시간/일 | 4시간/일 | 8시간/일 | 24시간/일 |
|---|---:|---:|---:|---:|---:|---:|
| t3.micro | x86 2 / 1GiB | $0.0130 | $3.82 | $4.90 | $7.06 | $15.70 |
| t3.small | x86 2 / 2GiB | $0.0260 | $4.60 | $6.46 | $10.18 | $25.06 |
| **t3.medium** | **x86 2 / 4GiB** | **$0.0520** | **$6.16** | **$9.58** | **$16.42** | **$43.78** |
| t4g.small | ARM 2 / 2GiB | $0.0208 | $4.28 | $5.83 | $8.93 | $21.31 |
| t4g.medium | ARM 2 / 4GiB | $0.0416 | $5.53 | $8.33 | $13.92 | $36.29 |

**t3.medium 기준 약 8,300원 / 12,900원 / 22,200원 / 59,100원**이다. 하루 **4–8시간**, 필요할 때만 켜는 방식이 2–3만원 목표에 맞는다. t3.small은 8시간에 약 8,400원을 더 절약할 수 있으나 Neo4j, Python, OS를 2GiB에 같이 올리는 부하 시험이 필요하다. t3.micro는 기본 조합의 후보에서 제외한다. t4g.medium은 8시간 기준 약 3,400원을 절약하나 현재 릴리스 이미지는 **linux/amd64만** 제공한다. ARM64 이미지, 라이브러리·모델 재학습·Compose·통합 테스트까지 재검증한 후 전환한다.

- **한 달 중지:** 자동 할당 IPv4가 해제되고 컴퓨팅 비용이 멈추는 조건에서는 gp3 약 **$2.74(3,700원)**에 별도 스냅샷 요금이 붙는다. Elastic IP를 계속 보유하면 720시간에 **$3.60**이 추가된다. [정지 인스턴스 과금](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/Stop_Start.html) · [Elastic IP](https://docs.aws.amazon.com/vpc/latest/userguide/vpc-eip-overview.html)
- **전송:** Cloudflare를 거쳐 인터넷으로 나가는 EC2 바이트도 AWS 전송량으로 계산될 수 있다. EC2 등 AWS 서비스 합산의 월 100GB 인터넷 송신 기본 무상 범위를 먼저 확인한다. 초과분은 계정·구간 요율을 확인한다. [EC2 On-Demand 전송 요율](https://aws.amazon.com/ec2/pricing/on-demand/)
- **CPU 크레딧:** T3 Unlimited에서 초과 크레딧은 Linux **$0.05/vCPU-hour**, T4g는 **$0.04/vCPU-hour**다. 예를 들어 T3 초과 사용량이 20 vCPU-hour면 $1이 추가된다. Standard 모드에서는 초과 과금 대신 버스트 성능이 제한되므로 모델 학습을 EC2에서 실행하지 않고 CPU credit balance를 확인한다. [CPU 크레딧 요율](https://aws.amazon.com/ec2/pricing/on-demand/#T4g.2FT3.2FT3a.2FT2_Unlimited_Mode_Pricing)
- **신규 계정:** AWS 문서의 신형 Free Tier는 시작 **$100**, 활동에 따라 최대 **추가 $100**, Free 계정 플랜은 최대 **6개월**을 안내한다. 가입일·플랜·잔여 크레딧·인스턴스 적격성은 Billing의 Free Tier/Credits에서 확인한다. t3.medium을 무조건 무료로 계산하지 않았다. [AWS Free Tier](https://docs.aws.amazon.com/us_en/awsaccountbilling/latest/aboutv2/free-tier.html) · [EC2 적격 인스턴스](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-free-tier-usage.html)

## 검증 기록

| 항목 | 상태 |
|---|---|
| Windows 로컬 Ollama 모델과 PickME Gateway 계약 | `ollama list`에서 두 모델 설치 확인. PickME의 `/generate`와 OpsGraph의 `/api/chat` 구조 차이 확인 |
| 기존 Cloudflare DNS, Tunnel ingress, Access 정책 | Windows cloudflared 프로세스 확인. 콘솔 정책·호스트명·토큰 만료는 미검증 |
| Python 테스트 | 19건 통과, DB 통합 테스트 1건 조건부 건너뜀. 배포 인증·CORS·Gateway 제한 테스트 포함 |
| 프런트엔드 빌드 및 Chromium | TypeScript/Vite 빌드 성공, 대시보드·승인·한영 분석 E2E 2건 통과. Vite 번들 크기 경고는 남아 있다. |
| Linux Docker 프로덕션 | amd64 이미지 학습·빌드, Compose 기동, Nginx SSE, 승인·SQLite 저장, Neo4j 검색, PostgreSQL SELECT 1, 인증과 CORS 확인 |
| 영속화 및 백업 | Compose 중지·재시작 후 SQLite 승인 이력이 남아 있었다. SQLite 백업 무결성 검사, PostgreSQL dump 목록, Neo4j cold tar 목록을 확인했다. 새 볼륨으로 전체 복원하는 절차는 미검증이다. |
| 신규 Gateway와 기존 Ollama | 루프백 Gateway에서 무인증 요청이 거부됐고, 키를 사용한 실제 `qwen3:1.7b` 구조화 응답을 32.64초에 확인했다. Cloudflare를 경유하지 않은 단일 로컬 호출이다. |
| PickME 무영향 | 기존 소스·환경 변수·터널·서비스를 변경하지 않았다. 동시 추론 및 기존 시스템 end-to-end는 미검증 |
| AWS 배포·SSM/OIDC·Vercel·Cloudflare 인증 | 계정과 실제 리소스가 필요한 검증이며 실행하지 않았다. |
| 보안 경계 | 공유 데모 코드는 개인 시연 접근 제어다. 공개 다중 사용자 인증, 사용자별 보고서 격리, 다중 인스턴스 체크포인트는 구현 범위 밖이다. |

로컬 Docker Desktop에서 요청 처리 직후 단일 시점 `docker stats`로 API **185.5MiB/0.18%**, Neo4j **705.9MiB/1.09%**, Nginx **8.95MiB/0.00%**, 선택형 PostgreSQL **35.08MiB/0.04%**를 관측했다. 최종 API 이미지 크기는 **806,533,386바이트**였다. 이 수치는 EC2 성능, 메모리 최대치, 동시 사용자 처리량 측정과 범위가 다르다.

### 로컬에서 해결한 문제

- Windows Docker 빌드가 접근 제한된 `.pytest_cache`에 걸렸다. 허용 소스만 복사한 별도 컨텍스트에서 같은 Dockerfile을 빌드했다. 클린 GitHub 러너에는 로컬 캐시가 포함되지 않는다.
- 로컬 PickME 설정 검색에서 실제 Access 정책과 도메인을 확인할 수 없었다. `cloudflared tunnel list`는 현재 환경의 자격 증명으로 조회되지 않았고, 문서에는 사용자 콘솔에서 확인할 항목을 남겼다.
