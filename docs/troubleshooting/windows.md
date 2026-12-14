# Windows 문제 해결

| 증상 | 확인 및 해결 |
|---|---|
| 기본 `python`이 3.15 | 설치된 3.12의 경로를 `scripts/setup.ps1 -Python`으로 전달한다. 레거시 `py.exe`에는 `install` 하위 명령이 없을 수 있다. |
| `npm.ps1` 실행 정책 오류 | PowerShell에서 `npm.cmd`를 사용한다. |
| pip 또는 npm 연결 제한 | 승인된 셸에서 설치를 다시 실행한다. 이번 작업의 pip는 WinError 10013이 발생한 뒤 네트워크 승인으로 설치됐다. |
| Docker 파이프가 없음 | Docker Desktop을 시작하고 `docker info` 서버 응답을 확인한다. 이 PC는 사용자별 `%LOCALAPPDATA%\Programs\DockerDesktop`에 설치되어 있었다. |
| 포트 충돌 | `Get-NetTCPConnection -LocalPort 8000,5173,5433,7474,7687 -State Listen`으로 충돌 포트를 확인한다. 기존 프로젝트 실행이면 종료 스크립트를 사용한다. |
| 종료 후 포트가 남음 | 예전 스크립트로 시작했다면 `netstat -ano`와 프로세스 명령줄에서 OpsGraph 서버인지 확인한다. 현재 스크립트는 실행 PID별 시작 시간을 확인한 후 프로세스 트리를 종료한다. |
| 모델 파일 누락 | 고정 임계값으로 시작한다. `..venv312\Scripts\python.exe -m experiments.train`을 실행한 뒤 API를 재시작한다. |
| 실험 페이지 pending | `scripts/experiments.ps1`을 실행한다. DB 결과는 Compose 준비 후 `-Database`를 추가한다. |
| Provider 오류 | `LLM_PROVIDER`, `LLM_MODEL`, 선택한 제공자 키 또는 Ollama 주소를 확인한다. `.runtime/api-error.log`에 오류 유형이 기록된다. |
| Neo4j 빈 검색 | `python -m backend.knowledge`로 지식 그래프를 초기화하고 Bolt 주소를 확인한다. |
