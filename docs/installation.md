# Windows 설치

PowerShell에서 버전을 확인한다.

```powershell
python --version
python -m pip --version
node --version
npm.cmd --version
git --version
docker version
docker compose version
ollama --version
```

| 프로그램 | 용도 | 설치 방법 |
|---|---|---|
| Python 3.12 또는 3.13 | 필수. PyTorch와 API 실행 | Windows 설치 프로그램에서 pip 포함. 사용자 범위 설치 가능. [Python](https://www.python.org/downloads/windows/) |
| Node.js 22.12 이상 | 필수. Vite 빌드 및 npm | Windows 설치 프로그램 사용. [Node.js](https://nodejs.org/en/download) |
| Git | 소스 관리 | Windows 설치 프로그램에서 PowerShell PATH 사용 선택. [Git](https://git-scm.com/download/win) |
| Docker Desktop | PostgreSQL과 Neo4j 실험 및 Neo4j 검색에 선택 | Windows 환경의 WSL 2 요구 사항을 확인하고 Docker Desktop을 실행한다. [Docker Windows 설치](https://docs.docker.com/desktop/setup/install/windows-install/) |
| Ollama | 로컬 LLM 선택 시 필요 | Windows 프로그램 설치 후 `ollama list`를 확인한다. [Ollama](https://ollama.com/download/windows) |
| VS Code | 디버깅용 선택 도구 | Python 및 Python Debugger 확장을 설치한다. [VS Code](https://code.visualstudio.com/download) |

이 PC의 기본 Python은 3.15이므로 `scripts/setup.ps1 -Python 'C:/Python312/python.exe'`로 3.12를 지정한다. 다른 PC에서는 `Get-Command python`과 `py -0p`로 경로를 확인한다.

## 환경 변수와 LLM

최초 설정 스크립트가 `.env.example`을 `.env`로 복사한다. 프로젝트 루트의 `.env`를 수정하고 API를 재시작한다.

- 기본값은 `LLM_PROVIDER=mock`이다. 가입과 키 발급 없이 로컬 분석 흐름을 실행한다.
- OpenAI는 API 키 화면에서 프로젝트 키를 생성한 뒤 `LLM_PROVIDER=openai`, `LLM_MODEL`, `OPENAI_API_KEY`를 지정한다. 계정에서 사용 가능한 JSON 출력 지원 모델 ID를 입력한다. [OpenAI API 키](https://platform.openai.com/api-keys)
- Gemini는 Google AI Studio에서 프로젝트 키를 생성하고 `LLM_PROVIDER=gemini`, `LLM_MODEL`, `GEMINI_API_KEY`를 입력한다. [Gemini API 키](https://ai.google.dev/gemini-api/docs/api-key)
- Ollama는 설치 후 `ollama pull <모델>`을 실행하고 `LLM_PROVIDER=ollama`, `LLM_MODEL=<모델>`을 입력한다. 기본 API 주소는 `http://127.0.0.1:11434`다. [Ollama Chat API](https://docs.ollama.com/api/chat)

성능 검증은 mock으로 실행한다. 실제 제공자에는 질문, 가상 메트릭, 검색 근거가 전송된다. 키는 `.env`에만 보관한다.

`OLLAMA_TOOL_CALLING=1`은 확정 규칙에 걸리지 않은 요청에서 Ollama에 읽기 도구 선택을 맡긴다. `OPSGRAPH_IMPACT_TRANSPORT=mcp`를 설정하면 Agent의 영향 범위 조회를 로컬 MCP로 전달한다. 일반 조회는 직접 함수 호출이 기본이다.
