# OpsGraph AI

OpsGraph AI는 가상 서비스 6개의 메트릭으로 이상 신호를 탐지하고, 의존 관계와 대응 매뉴얼을 조회해 장애 가설을 작성하는 로컬 모니터링 프로젝트다. 브라우저의 다섯 화면에서 메트릭, 모델 비교, 서비스 그래프, 분석 이력, 실험 결과를 확인할 수 있다.

## Windows에서 실행

PowerShell을 열고 다음 순서로 실행한다. 이 PC에서는 기존 Python 3.12를 사용한다.

```powershell
cd D:\OpsGraph-AI
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/setup.ps1 -Python 'C:/Python312/python.exe'
.\start.bat
```

- 프런트엔드 [http://127.0.0.1:5173](http://127.0.0.1:5173)
- API 문서 [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- 종료 `.stop.bat`. 이후에는 `.start.bat`로 다시 실행한다.

기본 분석 제공자는 `mock`이며 UI에 표시된다. Docker 없이도 기본 대시보드와 분석을 실행할 수 있다. 환경 변수, DB 연결, 실험, 테스트 명령은 아래 문서에 있다.

| 경로 | 내용 |
|---|---|
| `backend/` | FastAPI, LangGraph, 검색과 저장소, MCP |
| `frontend/` | Vite, React, TypeScript, Recharts, Cytoscape.js와 Playwright |
| `experiments/` | 가상 데이터, ML·DL 학습, DB·RAG·알고리즘·Agent 실험 |
| `data/`, `models/` | 생성된 CSV, SQLite 이력, 학습 모델 |
| `tests/`, `.github/workflows/` | Pytest와 GitHub Actions |
| `scripts/`, `.vscode/` | PowerShell 자동화, VS Code 실행 설정 |
| `docs/` | 아키텍처, ADR, 학습 문서, 실험 결과, 진행 상태 |

## 문서

- [Render·Vercel·Cloudflare 무료 배포](DEPLOYMENT.md) · [기술 비교와 검증 기록](docs/deployment-decisions.md)

- [설치와 환경 변수](docs/installation.md) · [실행 및 재현](docs/execution.md) · [문제 해결](docs/troubleshooting/windows.md)
- [아키텍처](docs/architecture.md) · [기술 비교](docs/technology-comparison.md) · [ADR](docs/adr/decisions.md)
- [실측 결과](docs/experiment-results/README.md) · [진행과 검증 상태](docs/progress.md)
- [코드 학습 순서](docs/learning/guide.md) · [Codex와 Claude Code 개발](docs/learning/ai-coding.md) · [면접 대비](docs/interview/questions.md)
