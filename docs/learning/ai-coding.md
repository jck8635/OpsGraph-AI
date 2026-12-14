# Codex와 Claude Code로 개발하기

## 저장소 문맥을 준비한다

Codex에 프로젝트 루트를 열고 `AGENTS.md`에 실행 명령, 데이터 분할 계약, 환경 변수와 같은 공통 규칙을 적는다. 이 저장소의 `CLAUDE.md`는 동일한 규칙을 가리킨다. 한 번에 읽어야 하는 내용만 지침에 두고 긴 설계 및 실험 내용은 `docs/`에 둔다. [Codex AGENTS.md 안내](https://developers.openai.com/codex/guides/agents-md/) · [Claude Code 메모리 안내](https://code.claude.com/docs/en/memory)

## 변경을 좁혀 요청한다

예시 프롬프트는 “`experiments/train.py`의 Threshold를 유지하고, LOF의 이웃 수 후보를 검증 F1로 비교해 줘. 테스트 데이터는 평가 한 번에만 쓰고 결과 CSV와 ADR을 갱신해 줘. 실행한 명령과 실패를 남겨 줘”다. 에이전트가 읽어야 하는 파일, 허용한 변경, 완료 조건, 기존 결과 보존 여부를 적는다.

생성 작업은 파일 수정 → 테스트 → 실패 확인 → 수정 → 재검증 순으로 진행한다. 실패 디버깅은 실제 명령, 최초 실패 줄, 기대 결과, 가능한 입력 예시를 제시한다. 리팩터링은 바꾸려는 구조와 보존할 API 동작을 명시한다.

## 코드와 터미널 결과를 검토한다

1. `git status --short`로 생성된 파일과 기존 수정이 섞였는지 본다. 새 파일은 `git diff --no-index -- NUL <파일>` 또는 VS Code에서 검토한다. 이미 추적된 파일은 `git diff`를 쓴다.
2. 변경을 읽으며 “시간 분할, 모델 파일 로딩, 승인 전에 이력이 저장되는지 검토하고 재현 가능한 지적만 작성해 줘”처럼 리뷰 기준을 구체화한다.
3. `scripts/test.ps1 -E2E`를 실행하고 DB가 켜져 있을 땐 DB 통합 테스트도 실행한다. CI 로그와 로컬 로그의 차이를 기록한다.
4. 결과 JSON과 로그의 측정 조건을 확인하고 수치가 본문에 정확히 옮겨졌는지 점검한다. 장기간 작업의 다음 세션은 `docs/progress.md`부터 읽는다.

## MCP와 권한

`backend.mcp_client`를 먼저 직접 실행해 도구 검색과 호출을 확인한다. Codex 또는 Claude Code에 연결하는 경우 MCP 설정의 실행 명령은 프로젝트 가상환경의 Python, 인수는 `-m backend.mcp_server`, 작업 디렉터리는 프로젝트 루트로 둔다. 연결한 에이전트에서는 공개한 기능과 인수의 범위를 확인한다. [Codex MCP](https://developers.openai.com/codex/mcp/) · [Claude Code MCP](https://code.claude.com/docs/en/mcp)

설치나 localhost 연결에 권한이 필요한 환경에서는 작업 대상과 이유가 표시된 요청을 검토한다. 접근 범위는 저장소와 필요한 호스트로 제한하고 키는 환경 변수나 비밀 저장소로 전달한다. [Codex 보안과 승인](https://developers.openai.com/codex/agent-approvals-security/) · [Claude Code 권한](https://code.claude.com/docs/en/permissions)

이번 세션에서 에이전트는 저장소 코드와 문서를 작성하고, 프로젝트 라이브러리를 설치했으며, 모델을 학습하고 DB 비교를 실행했다. 사용자는 자기 환경의 실행, 클라우드 키 발급과 비용, 검증 결과 및 설명 가능한 코드 범위를 확인한다. Claude Code로 동일 작업을 수행했다는 가정은 면접 답변에 넣지 않는다.
