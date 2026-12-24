[English](README.md) | [한국어](README.ko.md) | [日本語](README.ja.md) | [简体中文](README.zh-CN.md) | [Español](README.es.md)

<h1 align="center">omge</h1>

<p align="center"><strong>oh-my-graph-engineering</strong>: Claude Code 작업을 검증되는 그래프로 실행하고, 매 작업이 다음 작업을 개선하게 합니다.</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue?style=flat-square" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/version-0.1.4-informational?style=flat-square" alt="Version 0.1.4">
  <img src="https://img.shields.io/badge/Claude%20Code-plugin-d97757?style=flat-square" alt="Claude Code plugin">
</p>

![omge demo](docs/demo.gif)

**이제 이렇게 당신의 workflow를 정의하세요.**

> 그래프 만들어 줘: plan → implement → review → tests. 테스트를 쓰기 전에 review를 하고, review는 내가 세팅해놓은 리뷰 에이전트가 하며 그 에이전트는 ponytail review 스킬도 실행해야 해. review가 실패하면 implement가 아니라 plan으로 돌아가. 앞으로 관련 작업에는 이 그래프를 적용해 줘.

그러면 이 그래프가 됩니다.

```yaml
params:
  review: '^/[A-Za-z0-9._/-]+\.md$'
nodes:
  - id: plan
    do: Write the plan to PLAN.md.
    check: test -n "$(find PLAN.md -newermt "$WF_READY_SINCE")"
    on_fail: retry
  - id: implement
    after: [plan]
    do: Implement the plan and commit.
    check: test -n "$(git log --since="$WF_READY_SINCE")" && [ -z "$(git status --porcelain)" ]
    on_fail: retry
  - id: review
    after: [implement]
    agent: my-reviewer  # your own reviewer agent (~/.claude/agents/my-reviewer.md)
    skill: ponytail:ponytail-review
    do: >-
      Launch my-reviewer on HEAD and invoke ponytail:ponytail-review. The review goes to a file
      outside the repo ending in `Verdict: pass` and `Reviewed SHA: <sha>`; wf_set review=<absolute path>.
    check: |
      grep -qx 'Verdict: pass' {review} && grep -qx "Reviewed SHA: $(git rev-parse HEAD)" {review}
    on_fail: plan
  - id: tests
    after: [review]
    do: Write the tests and commit.
    check: uv run pytest -q
    on_fail: retry
  - id: retro
    after: [tests]
    do: Call wf_retro() and record a verdict.
```

![plan → implement → review → tests → retro 워크플로, review 실패 시 plan으로 복귀](docs/workflow.svg)

`agent:`와 `skill:`은 별개의 관문입니다. review는 직접 만든 리뷰 에이전트(my-reviewer) 실행과 ponytail:ponytail-review 호출이 모두 있어야 닫히고, plan과 implement는 노드가 준비된 뒤에 한 작업만, review는 현재 HEAD에 대한 리뷰만 받아들입니다.

"앞으로"는 retro가 맡습니다. retro가 이 그래프를 라이브러리에 새 타입(`new_type`, `match` 문장 포함)으로 저장하고, 이후 그 문장에 맞는 요청은 이 그래프로 시작합니다.

더 긴 프로세스도 같은 방식입니다.

> 그래프 만들어 줘: investigate → plan → implement, 그다음 unit tests와 독립 review를 병렬로. 테스트가 실패하면 implement로, review가 실패하면 plan으로 돌아가. 둘 다 통과하면 integration 테스트를 돌리고, retro 전에 내 명시적인 릴리스 승인을 기다려.

그러면 이 그래프가 됩니다.

```yaml
params:
  review: '^/[A-Za-z0-9._/-]+\.md$'
nodes:
  - id: investigate
    agent: my-researcher  # your own research agent that can write files (~/.claude/agents/my-researcher.md)
    do: my-researcher를 실행해 영향받는 코드를 파악하고, 출처를 단 조사 결과를 FINDINGS.md에 쓴다.
    check: test -n "$(find FINDINGS.md -newermt "$WF_READY_SINCE")"
    on_fail: retry
  - id: plan
    after: [investigate]
    do: FINDINGS.md를 바탕으로 PLAN.md에 계획을 쓴다.
    check: test -n "$(find PLAN.md -newermt "$WF_READY_SINCE")"
    on_fail: retry
  - id: implement
    after: [plan]
    do: 계획을 구현하고 커밋한다.
    check: test -n "$(git log --since="$WF_READY_SINCE")" && [ -z "$(git status --porcelain)" ]
    on_fail: retry
  - id: unit_tests
    after: [implement]
    do: unit 테스트를 실행한다.
    check: uv run pytest -q tests/unit
    on_fail: implement
  - id: review
    after: [implement]
    agent: my-reviewer
    do: >-
      HEAD에 대해 my-reviewer를 실행한다. 리뷰는 repo 밖 파일에 쓰고
      `Verdict: pass`와 `Reviewed SHA: <sha>`로 끝낸다. wf_set review=<절대 경로>.
    check: |
      grep -qx 'Verdict: pass' {review} && grep -qx "Reviewed SHA: $(git rev-parse HEAD)" {review}
    on_fail: plan
  - id: integration
    after: [unit_tests, review]
    do: integration 테스트를 실행한다.
    check: uv run pytest -q tests/integration
    on_fail: implement
  - id: release
    after: [integration]
    kind: human
    do: 나에게 릴리스 승인을 요청하고 내 답을 증거로 기록한다.
  - id: retro
    after: [release]
    do: wf_retro()를 호출하고 verdict를 기록한다.
```

`unit_tests`와 `review`는 둘 다 `implement`만 기다리므로 함께 준비되고, `integration`은 둘 다 기다립니다. `release`는 check 없는 `kind: human` 노드라 기록된 증거, 즉 사용자의 승인으로 닫힙니다.

**사용자는 그래프 엔지니어링만 하면 됩니다.** 단계와 검증을 설계하면 omge가 그것을 강제하고, 일은 이미 가진 에이전트와 스킬(superpowers, ponytail, 직접 만든 것)이 합니다.

- 노드는 설치된 어떤 에이전트(`agent:`)나 스킬(`skill:`)이든 요구할 수 있고, omge는 그 호출이 일어날 때까지 노드를 막습니다.
- YAML을 쓸 필요가 없습니다. `/omge:graph`에 노드가 쓸 에이전트와 스킬을 평범한 말로 알려 주세요.
- 자세히: [설치한 플러그인과 함께 동작](docs/compatibility.ko.md).

omge는 그래프 엔지니어링 도구일 뿐입니다. 필요한 스킬과 에이전트는 사용자 작업에 맞게 직접 설계해서 사용하세요.

![superpowers와 ponytail 스킬이 omge 노드를 닫는 모습](docs/compat-demo.gif)

> 런타임 메시지는 영어(기본) 또는 한국어로 출력됩니다. 한국어로 보려면 `OMGE_LANG=ko`를 설정하세요.

## 왜 필요한가

긴 작업은 흐트러집니다. 테스트 단계가 빠지고, 리뷰어 없이 리뷰가 "완료"되고, 세션이 중간에 멈춥니다.
omge는 작업을 노드 목록으로 바꾸고, 각 노드에는 닫히기 전에 통과해야 하는 셸 `check`가 있습니다.
훅은 Claude가 노드를 건너뛰거나 일찍 멈추지 못하게 막고, 마지막 회고(retro)는 배운 것을 재사용
가능한 워크플로 타입 라이브러리에 되돌려 줍니다.

## 기능

- **검증되는 노드**: 셸 `check`가 있는 노드는 그 check가 0으로 끝나야만 `wf_complete`로 닫히고, check가 없는 `kind: human` 노드는 제출한 근거로 닫힙니다. 실패 시 동작은 `on_fail`이 정합니다.
- **그래프를 강제하는 훅**: SessionStart, UserPromptSubmit, Stop, PreToolUse, PostToolUse 훅이 단계 건너뛰기와 조기 종료를 막습니다.
- **회고 기반 라이브러리**: 작업 끝에 `retro` 노드가 실행되어 개선된 그래프를 git으로 버전 관리되는 라이브러리 타입으로 저장할 수 있으며, 개선할 것이 없으면 건너뛰거나 자동으로 닫힐 수 있습니다.
- **역할 에이전트**: explorer, implementer, reviewer, planner. 각각 바꿀 수 있는 모델 별칭에 고정됩니다.
- **번들 스킬**: `/omge:setup`, `/omge:graph`, `omge:writing-a-plan`, `omge:improving-skills`.
- **영어 또는 한국어** 런타임 메시지 (`OMGE_LANG`).

## Codex

Codex에서도 네이티브 command hook으로 같은 그래프 강제를 사용할 수 있습니다. Codex 통합은
`SessionStart`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `Stop` 이벤트를 지원합니다.
Claude Code 슬래시 명령과 Claude 전용 스킬 호출 기록은 지원 범위에 포함되지 않습니다.
`SubagentStop`은 Codex 서브에이전트의 최종 응답을 리뷰와 `agent:` 게이트에 기록합니다.
해당 게이트에는 Codex에서 사용할 수 있는 역할 이름을 지정하세요.

이 저장소를 체크아웃한 뒤 `hooks/codex-hooks.json` 내용을 프로젝트의 `.codex/hooks.json`에
기존 설정과 병합해 넣으세요. 복사한 항목의 `__OMGE_ROOT__`를 이 저장소의 절대 경로로 바꿉니다.
명령은 잠긴 프로젝트 환경을 사용합니다.

```text
uv run --locked --project /absolute/path/to/oh-my-graph-engineering --quiet omge hook session-start --codex
```

Codex에서 워크플로 MCP 서버도 등록합니다.

```bash
codex mcp add omge --env OMGE_CLIENT=codex -- uv run --locked --project /absolute/path/to/oh-my-graph-engineering --quiet omge-mcp
```

`omge`가 이미 등록되어 있으면 위 명령을 다시 실행해 경로와 클라이언트 설정을 갱신합니다. 훅을 설치한 뒤 새
Codex 세션을 시작하고 Codex가 표시하는 훅 신뢰 확인을 승인하세요. 다른 프로젝트 훅이 계속
실행되도록 기존 `.codex/hooks.json` 항목을 유지하세요. 이 과정에서 추적되지 않는 파일이
생기면 로컬 Git 제외 목록에 `/.codex/hooks.json`을 추가해 변경 검사에서 제외하세요.

연결된 Git worktree에서 프로젝트 훅이 Codex 목록에 나타나지 않으면 같은 항목을 사용자
`hooks.json`(기본 `~/.codex/hooks.json`)에 병합하세요. 각 명령은
`sh "/oh-my-graph-engineering의/절대/경로/hooks/codex-worktree.sh" "/worktree의/절대/경로" <event>`로
바꾸고 기존 이벤트 이름(예: `session-start`)을 전달하세요. 지정한 체크아웃에서만 OMGE가
실행됩니다. 훅이 중복 실행되지 않도록 한 위치에만 등록하세요.

## 빠른 시작

Claude Code 세션 안에서:

```text
/plugin marketplace add dudals3844/oh-my-graph-engineering
/plugin install omge@oh-my-graph-engineering
/omge:setup
```

`/omge:setup`이 아직 목록에 없으면 먼저 `/reload-plugins`를 실행하세요.

또는 셸에서:

```bash
claude plugin marketplace add dudals3844/oh-my-graph-engineering
claude plugin install omge@oh-my-graph-engineering
claude "/omge:setup"
```

`/omge:setup`은 [uv](https://pypi.org/project/uv/) 설치 여부를 확인하고
(훅과 `omge:wf` MCP 서버가 uv로 실행됩니다), 선택 사항인 ponytail 플러그인 설치를 제안합니다.

처음 사용할 때 uv가 커밋된 `uv.lock`에 고정된 omge의 Python 의존성을 PyPI에서 받아옵니다.
Python 3.12 이상이 설치되어 있지 않으면 uv가 그것도 내려받습니다.
그 밖에는 아무것도 내려받지 않으며, omge는 텔레메트리를 보내지 않습니다.
기존 작업을 재개하면(SessionStart) 그 작업의 사람 노드 검사가 자동으로 다시 실행될 수 있으며, 이 검사는 GitHub에서 정보를 읽을 수 있습니다(예: PR의 병합 상태). 이는 텔레메트리가 아니라 워크플로 검사입니다.

> [!WARNING]
> **중복 훅:** 플러그인은 자체 SessionStart, UserPromptSubmit, Stop, PreToolUse, PostToolUse 훅을 등록합니다.
> `settings.json`에 `omge hook ...` 명령도 연결해 두었다면 제거하세요. 그렇지 않으면 모든 훅이 두 번 실행됩니다.
>
> **omge가 시작되지 못하면**(uv 또는 Python 실패) PreToolUse는 도구 호출을 통과시킵니다. 막으면 작업 유무와 관계없이 모든 세션의
> 모든 도구 호출이 거부되기 때문입니다. Stop은 계속 막으므로 고장 난 훅을 지나 작업이 끝나는 일은 없습니다.

## 그래프 예시

```yaml
type: lint-fix
match: fix lint errors and commit
optional_issue: true
nodes:
  - id: fix
    do: Fix every error `ruff check .` reports and commit.
    check: uvx ruff check . && [ -z "$(git status --porcelain)" ]
    on_fail: retry
  - id: review
    after: [fix]
    agent: omge:reviewer
    do: Delegate an independent review of HEAD.
    kind: human
  - id: retro
    after: [review]
    do: Call wf_retro() and record a verdict.
```

Claude는 `wf_start`로 작업을 시작하고(라이브러리 타입, 또는 일회성 그래프와 함께 `type="new"`),
`wf_complete`로 노드를 닫고, `wf_retro`로 마칩니다. `/omge:graph`는 모든 노드 필드, params, check 환경 변수,
그리고 일회성 그래프가 라이브러리 타입이 되는 과정을 설명합니다.

## 기본 제공 템플릿

| 타입 | 용도 |
|---|---|
| `code-implementation` | plan → implement → test → review → push/PR, 이슈 유무와 관계없이 |
| `investigation` | 출처가 있는 근거 수집 → 인용 검증 → 결론 보고 |
| `issue-resolution` | GitHub 이슈를 spec, scope review, plan, implement, test, review, PR, CI, merge, cleanup까지 |

## 에이전트

| 에이전트 | 모델 별칭 | 역할 |
|---|---|---|
| `omge:explorer` | `haiku` | `path:line` 인용을 남기는 읽기 전용 검색 |
| `omge:implementer` | `sonnet` | 계획된 변경을 만들고 커밋 |
| `omge:reviewer` | `opus` | `Verdict: pass` / `Reviewed SHA: <sha>`로 끝나는 독립 리뷰 |
| `omge:planner` | `fable` | 구현 계획 작성 |

다른 모델을 쓰려면 `agents/<name>.md`를 `~/.claude/agents/` 또는 프로젝트의 `.claude/agents/`로 복사하고,
새 `name`과 다른 `model:` 별칭을 지정한 뒤 노드의 `agent:` 필드에서 참조하세요(예: `agent: reviewer-sonnet`).

## 스킬

| 스킬 | 용도 |
|---|---|
| `/omge:setup` | 메시지 언어 선택, uv 확인, 중복 훅 경고, ponytail 제안 |
| `/omge:graph` | 그래프와 라이브러리 타입 작성 레퍼런스 |
| `omge:writing-a-plan` | plan 노드에서 사용 |
| `omge:improving-skills` | 회고 근거로 `~/.claude/skills`의 스킬을 수정 |

## 설정

| 변수 | 효과 |
|---|---|
| `OMGE_LANG` | 메시지 언어: `en`(기본) 또는 `ko`. 없으면 `LC_ALL`, `LC_MESSAGES`, `LANG`에서 로케일을 읽습니다(예: `ko_KR.UTF-8`). `/omge:setup`에서 설정할 수 있습니다 |
| `WF_DB` | 작업 데이터베이스 경로 (기본 `~/.local/share/omge/wf.db`) |
| `WF_LIBRARY` | git 저장소인 타입 라이브러리 경로 (기본 `~/.local/share/omge/library/`) |

## 개발

```bash
uv sync --locked --extra dev && uv run pytest -q
```

## 라이선스

MIT, [LICENSE](LICENSE) 참고.
