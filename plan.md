# Plan: GitHub Actions PR Code Review with Gemini CLI

## Context

Greenfield repo. Goal is a shareable, composite-action-based GitHub Actions system that:
- Reviews PR diffs with Gemini CLI (headless/yolo mode) on PR events or manual dispatch
- Handles follow-up replies to AI-generated review comments (interactive conversation)
- Supports three API key sources: Vault (OIDC), GitHub Secret, workflow_dispatch manual input

---

## File Structure

```
.github/
  actions/
    _scripts/                        # 공유 Python 모듈 — 액션 간 재사용, 단위 테스트 가능
      build_prompt.py                # PR 메타데이터 + diff → Gemini 프롬프트 조립
      post_comment.py                # 마커 추가, 길이 제한(60k chars), gh pr comment 호출
      find_parent_comment.py         # GitHub API로 부모 봇 댓글 탐색
      build_reply_prompt.py          # 원본 리뷰 + 사람 답글 → 응답 프롬프트 조립
    setup-gemini/
      action.yml                     # Gemini CLI 설치 및 API 키 해석
    review-pr/
      action.yml                     # PR diff 수집 → Gemini 리뷰 → 댓글 게시
    handle-reply/
      action.yml                     # AI 댓글 답글 감지 → Gemini 응답 → 게시
  workflows/
    pr-review.yml                    # 트리거: pull_request + workflow_dispatch
    review-reply.yml                 # 트리거: issue_comment (PR 댓글만)
tests/
  conftest.py                        # 공유 pytest fixtures
  fixtures/
    sample.diff                      # 테스트용 샘플 diff (SQL injection 포함)
    sample_comments.json             # GitHub API 응답 형식 샘플
  mocks/
    gemini                           # Gemini CLI mock 스크립트 (고정 응답 반환)
  unit/
    test_build_prompt.py
    test_post_comment.py
    test_find_parent_comment.py
    test_build_reply_prompt.py
pyproject.toml                       # pytest 설정 (커버리지 80% 기준)
```

### 설계 결정: Python 스크립트 분리

핵심 로직(프롬프트 조립, 댓글 게시, 부모 댓글 탐색)을 `_scripts/`에 Python 모듈로 분리함.

**이유:**
- action.yml `run:` 블록에 인라인으로 작성하면 GitHub Actions 런타임 없이는 테스트 불가
- Python 분리 시 `pytest`로 Docker/act 없이 로컬 단위 테스트 가능 (~0.5초)
- `subprocess` 경계(gh CLI, gemini CLI 호출)를 `unittest.mock`으로 모킹하여 외부 의존성 제거
- `_scripts/`를 공유 디렉터리로 두어 `review-pr`과 `handle-reply`가 동일 모듈 재사용

---

## Python 스크립트 명세

### `build_prompt.py`

**역할:** PR 메타데이터와 diff를 받아 Gemini에게 보낼 코드 리뷰 프롬프트를 생성.

**핵심 함수:**
```python
def build_prompt(
    *, pr_title, pr_body, base_ref, head_ref,
    diff_content, extra_instructions="", max_diff_bytes=80_000
) -> tuple[str, bool]:  # (prompt_text, was_truncated)
```

**동작:**
- diff가 `max_diff_bytes` 초과 시 UTF-8 바이트 기준으로 잘라내고 `TRUNCATION_NOTICE` 추가
- `extra_instructions`가 비어있으면 "Additional instructions" 섹션 미포함
- 반환값은 항상 새 문자열 — 입력 불변

**CLI 인터페이스:**
```
build_prompt.py --pr-title STR --pr-body STR --base-ref STR --head-ref STR
                --diff-file PATH [--instructions STR] [--max-diff-bytes INT]
                [--output-file PATH]
```

---

### `post_comment.py`

**역할:** 리뷰 텍스트에 봇 마커를 추가하고, GitHub 댓글 길이 제한에 맞게 잘라낸 뒤 `gh pr comment`로 게시.

**핵심 함수:**
```python
def prepare_comment(
    review_text, marker=BOT_MARKER, max_chars=60_000, run_url=""
) -> str
```

**동작:**
- `review_text + "\n" + marker`가 `max_chars` 이하면 그대로 반환
- 초과 시 `TRUNCATION_FOOTER`(Actions 로그 URL 포함) + 마커로 끝맺음
- `post_comment()`: `GITHUB_REPOSITORY` 환경 변수 또는 `--repo` 인자로 저장소 결정

**보안:** `comment-body`(사용자 입력)는 환경 변수로 전달 후 `printf '%s'`로 파일에 기록 — 쉘 인젝션 방지.

---

### `find_parent_comment.py`

**역할:** GitHub Issues API로 PR 댓글 목록을 가져와 현재 댓글보다 이전에 작성된 가장 최근 봇 리뷰 댓글을 탐색.

**핵심 함수:**
```python
def find_parent_comment(
    comments, current_comment_id, bot_marker=BOT_MARKER, bot_login=BOT_LOGIN
) -> dict | None
```

**필터 조건 (AND):**
1. `comment["user"]["login"] == bot_login` (`github-actions[bot]`)
2. `bot_marker in comment["body"]` (`<!-- gemini-review -->`)
3. `comment["id"] < current_comment_id` (현재 댓글보다 이전)

→ 조건을 모두 만족하는 댓글 중 `id`가 가장 큰 것 반환. 없으면 `None` → exit 1 → 액션 skip.

---

### `build_reply_prompt.py`

**역할:** 원본 Gemini 리뷰와 사람의 답글을 받아 대화형 응답 프롬프트 생성.

**핵심 함수:**
```python
def build_reply_prompt(
    original_review, human_reply, extra_instructions=""
) -> str
```

**동작:**
- 원본 리뷰 전체를 반복하지 말고 답글에만 집중하도록 지시
- 사람이 반박하면 재검토 후 인정하거나 논거를 설명하도록 지시

---

## Composite Action: `setup-gemini`

**Inputs:**

| Input | Required | Default | Description |
|---|---|---|---|
| `gemini-api-key` | No | `""` | Pre-resolved key (secret or dispatch input) |
| `vault-url` | No | `""` | HashiCorp Vault server URL |
| `vault-role` | No | `""` | Vault JWT auth role |
| `vault-secret-path` | No | `""` | KV v2 path, e.g. `secret/data/ci/gemini` |
| `vault-secret-key` | No | `api_key` | Key within the KV secret |
| `gemini-version` | No | `latest` | npm version tag for `@google/gemini-cli` |

**Steps:**
1. `actions/setup-node@v4` (Node 20)
2. `npm install -g @google/gemini-cli@${{ inputs.gemini-version }}`
3. `vault-url` 설정 시 → `hashicorp/vault-action@v3` (OIDC, `method: jwt`) → `VAULT_GEMINI_KEY` 출력
4. 우선순위 체인 해석: Vault 값 → `inputs.gemini-api-key` → 오류 종료
5. `echo "::add-mask::$RESOLVED_KEY"` 즉시 실행
6. `GEMINI_API_KEY=$RESOLVED_KEY` → `$GITHUB_ENV`

**Note:** Vault OIDC requires `id-token: write` permission on the calling job.

---

## Composite Action: `review-pr`

**Inputs:** `pr-number`, `github-token`, `model` (default: `gemini-2.5-pro`), `max-diff-bytes` (default: `80000`), `review-instructions`

**Steps:**
1. `GH_TOKEN` 환경 변수 설정 → `gh` CLI 자동 인증 (별도 로그인 불필요)
2. PR 메타데이터 수집: `gh pr view --json title,body,baseRefName,headRefName > /tmp/pr_meta.json`
3. diff 수집: `gh pr diff > /tmp/pr_diff.txt`
4. `build_prompt.py` 호출 → `/tmp/gemini_prompt.txt` 생성
5. `gemini --yolo -m "$MODEL" -p "$(cat /tmp/gemini_prompt.txt)" > /tmp/gemini_review.txt`
6. 비정상 종료 시 → `/tmp/gemini_review.txt`에 오류 메시지 기록 (별도 step 불필요)
7. `post_comment.py` 호출 → 마커 추가 + 길이 제한 후 `gh pr comment` 게시

**Depends on:** `GEMINI_API_KEY` env var exported by `setup-gemini`.

---

## Composite Action: `handle-reply`

**Inputs:** `comment-id`, `comment-body`, `pr-number`, `github-token`, `model` (default: `gemini-2.5-pro`), `bot-marker` (default: `<!-- gemini-review -->`)

**Steps:**
1. `find_parent_comment.py` 호출 → `/tmp/parent_review.txt` 저장 (실패 시 `found=false` → 이후 steps skip)
2. `comment-body`를 환경 변수로 받아 `printf '%s' "$HUMAN_REPLY" > /tmp/human_reply.txt` 기록
3. `build_reply_prompt.py` 호출 → `/tmp/gemini_reply_prompt.txt` 생성
4. `gemini --yolo` 호출 → `/tmp/gemini_reply.txt`
5. `post_comment.py` 호출 → 게시

**Bot-loop prevention (3 layers):**
- Workflow `if`: `github.event.comment.user.type != 'Bot'`
- Workflow `if`: `!contains(github.event.comment.body, '<!-- gemini-review -->')`
- `find_parent_comment.py`: 마커가 있는 부모 봇 댓글이 없으면 exit 1 → 액션 전체 skip

---

## Workflow: `pr-review.yml`

```yaml
on:
  pull_request:
    types: [opened, synchronize, reopened]
  workflow_dispatch:
    inputs:
      pr-number:                    # required, type: string
      gemini-api-key-override:      # optional (masked immediately on receipt)
      vault-url:                    # optional override

permissions:
  contents: read
  pull-requests: write
  id-token: write

concurrency:
  group: pr-review-${{ github.event.pull_request.number || inputs.pr-number }}
  cancel-in-progress: true
```

**Job steps:**
1. `actions/checkout@v4`
2. dispatch API 키 즉시 마스킹 (`if: inputs.gemini-api-key-override != ''`)
3. `./.github/actions/setup-gemini` — `gemini-api-key: ${{ inputs.gemini-api-key-override || secrets.GEMINI_API_KEY }}`
4. `./.github/actions/review-pr` — PR 번호: `${{ github.event.pull_request.number || inputs.pr-number }}`

---

## Workflow: `review-reply.yml`

```yaml
on:
  issue_comment:
    types: [created]

permissions:
  contents: read
  pull-requests: write
  issues: write
  id-token: write
```

**Job-level `if`:**
```yaml
if: |
  github.event.issue.pull_request != null &&
  github.event.comment.user.type != 'Bot' &&
  !contains(github.event.comment.body, '<!-- gemini-review -->')
```

**Job steps:**
1. `actions/checkout@v4` (default branch checkout — 액션 파일 해석용, PR 브랜치 파일 불필요)
2. `./.github/actions/setup-gemini` — Vault + secret (dispatch 입력 없음)
3. `./.github/actions/handle-reply`

---

## Key Implementation Notes

- **Python 스크립트 분리:** 핵심 로직을 `_scripts/`에 분리하여 `pytest`로 로컬 단위 테스트 가능. `subprocess` 경계는 `unittest.mock.patch`로 모킹.
- **Prompt는 파일로 전달:** `/tmp/gemini_prompt.txt`로 작성 후 `$(cat ...)` 방식 사용 — backtick, `$`, 따옴표 등 쉘 특수문자 포함된 diff로 인한 quoting 문제 방지.
- **`GH_TOKEN` 환경 변수:** `gh auth login` 대신 사용 — 컴포짓 액션에서도 동작, 더 간결.
- **`issue_comment`는 default branch에서 실행:** `handle-reply`는 PR 브랜치 파일이 없다고 가정; 모든 컨텍스트는 API에서 수집.
- **`comment-body` 보안:** `${{ inputs.comment-body }}`를 직접 CLI 인자로 전달하지 않고 환경 변수 경유 후 `printf '%s'`로 파일 기록 → 쉘 인젝션 방지.
- **API 키 우선순위:** Vault OIDC (단기 토큰) > GitHub Secret > workflow_dispatch 입력.

---

## 테스트 전략

### 단위 테스트 (pytest)

| 파일 | 테스트 수 | 커버리지 |
|---|---|---|
| `test_build_prompt.py` | 10 | 93% |
| `test_post_comment.py` | 12 | 98% |
| `test_find_parent_comment.py` | 14 | 96% |
| `test_build_reply_prompt.py` | 10 | 93% |
| **합계** | **46** | **95%** |

**실행:**
```bash
pytest                              # 단위 테스트만
pytest --cov --cov-report=term-missing  # 커버리지 포함
```

### 통합 테스트 (act + mock)

`tests/mocks/gemini` shell 스크립트로 실제 API 없이 고정 응답 반환:

```bash
PATH="tests/mocks:$PATH" act pull_request \
  --secret GITHUB_TOKEN=$(gh auth token) \
  --eventpath tests/fixtures/events/pull_request_opened.json
```

### E2E 테스트 (테스트 저장소)

| 시나리오 | 방법 |
|---|---|
| 자동 리뷰 | 테스트 저장소에 PR 생성 |
| 수동 실행 | Actions → Run workflow → PR 번호 입력 |
| 답글 응답 | Gemini 댓글에 직접 답글 |
| 봇 루프 방지 | Bot 계정으로 Gemini 댓글에 답글 → 미실행 확인 |
| 대용량 diff | 80KB 초과 PR → 잘라내기 안내 문구 확인 |
| Vault 인증 | `VAULT_URL` 설정 후 실행 → 키 마스킹 확인 |

---

## Verification Checklist

- [ ] PR 생성 → `pr-review.yml` 실행 → `<!-- gemini-review -->` 마커 포함 댓글 게시
- [ ] 사람이 답글 → `review-reply.yml` 실행 → Gemini 대화형 응답 게시
- [ ] Bot이 답글 → `review-reply.yml` 미실행 (루프 방지)
- [ ] `workflow_dispatch`로 PR 번호 + API 키 오버라이드 입력 → 정상 리뷰
- [ ] Vault OIDC 설정 시 → OIDC 인증 성공 + 키 마스킹 로그 확인
- [ ] 80KB 초과 diff → 리뷰 댓글에 잘라내기 안내 문구 포함
