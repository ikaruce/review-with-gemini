# review-with-gemini

Gemini CLI를 활용한 GitHub Actions PR 자동 코드 리뷰 시스템.
PR이 열리면 자동으로 코드 리뷰를 수행하고, 리뷰 댓글에 답글을 달면 AI가 대화형으로 응답합니다.

## 주요 기능

- **자동 코드 리뷰**: PR 생성/업데이트 시 Gemini가 diff를 분석하여 리뷰 댓글 게시
- **대화형 응답**: AI 리뷰 댓글에 답글을 달면 Gemini가 맥락을 파악해 응답
- **수동 실행**: `workflow_dispatch`로 특정 PR 번호를 입력해 리뷰 재실행
- **유연한 인증**: HashiCorp Vault(OIDC), GitHub Secret, 수동 입력 중 선택
- **컴포짓 액션**: 팀 간 공유 및 재사용 가능한 구조
- **단위 테스트**: Python 스크립트 기반으로 로컬에서 빠르게 검증 가능 (커버리지 94%)

## 파일 구조

```
.github/
  actions/
    _scripts/                        # 공유 Python 모듈 (액션 간 재사용)
      build_prompt.py                # PR 메타데이터 + diff → Gemini 프롬프트 조립
      post_comment.py                # 마커 추가, 길이 제한, PR 댓글 게시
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
    sample.diff                      # 테스트용 샘플 diff
    sample_comments.json             # GitHub API 응답 형식 샘플
  mocks/
    gemini                           # Gemini CLI mock (실제 API 없이 고정 응답 반환)
  unit/
    test_build_prompt.py             # 10개 테스트
    test_post_comment.py             # 12개 테스트
    test_find_parent_comment.py      # 14개 테스트
    test_build_reply_prompt.py       # 10개 테스트
pyproject.toml                       # pytest 설정 (커버리지 80% 기준)
plan.md                              # 설계 문서
```

## 시작하기

### 1. 저장소 복사

이 저장소의 `.github/` 디렉터리를 그대로 복사합니다.

### 2. Secrets 설정

저장소의 **Settings → Secrets and variables → Actions**에서 아래 시크릿을 등록합니다.

| Secret | 필수 | 설명 |
|---|---|---|
| `GEMINI_API_KEY` | Vault 미사용 시 필수 | Google AI Studio에서 발급한 Gemini API 키 |
| `VAULT_URL` | Vault 사용 시 | HashiCorp Vault 서버 URL |
| `VAULT_ROLE` | Vault 사용 시 | Vault JWT 인증 역할명 |
| `VAULT_SECRET_PATH` | Vault 사용 시 | KV v2 시크릿 경로 (예: `secret/data/ci/gemini`) |
| `VAULT_SECRET_KEY` | Vault 사용 시 | 시크릿 내 키 이름 (기본값: `api_key`) |

### 3. 워크플로우 권한 설정

저장소의 **Settings → Actions → General → Workflow permissions**에서
**Read and write permissions**를 활성화합니다.

---

## 사용 방법

### 자동 실행 (PR 이벤트)

PR을 열거나 커밋을 푸시하면 자동으로 리뷰가 시작됩니다.

```
PR opened / synchronize / reopened
  └── pr-review.yml 실행
        └── Gemini가 diff 분석 후 PR에 댓글 게시
```

### 수동 실행 (workflow_dispatch)

Actions 탭 → **PR Code Review (Gemini)** → **Run workflow**

| 입력 | 설명 |
|---|---|
| `pr-number` | 리뷰할 PR 번호 (필수) |
| `gemini-api-key-override` | 일회성 API 키 입력 (선택, 빈칸이면 저장된 시크릿 사용) |
| `vault-url` | Vault URL 오버라이드 (선택) |

### 리뷰 답글 응답

Gemini가 게시한 리뷰 댓글에 답글을 달면 자동으로 감지하여 응답합니다.

```
사람이 AI 리뷰 댓글에 답글 작성
  └── review-reply.yml 실행
        └── 대화 맥락 구성 → Gemini 응답 → PR에 댓글 게시
```

---

## 컴포짓 액션 상세

### `setup-gemini`

Gemini CLI를 설치하고 API 키를 해석하여 `GEMINI_API_KEY` 환경 변수로 내보냅니다.

**API 키 우선순위:** Vault(OIDC) → GitHub Secret / dispatch 입력 → 오류

```yaml
- uses: ./.github/actions/setup-gemini
  with:
    gemini-api-key: ${{ secrets.GEMINI_API_KEY }}
    vault-url: ${{ secrets.VAULT_URL }}                    # 선택
    vault-role: ${{ secrets.VAULT_ROLE }}                  # 선택
    vault-secret-path: ${{ secrets.VAULT_SECRET_PATH }}    # 선택
    vault-secret-key: ${{ secrets.VAULT_SECRET_KEY }}      # 선택 (기본값: api_key)
    gemini-version: latest                                  # 선택 (기본값)
```

### `review-pr`

PR diff를 가져와 Gemini에게 코드 리뷰를 요청하고, 결과를 PR 댓글로 게시합니다.
내부적으로 `_scripts/build_prompt.py`와 `_scripts/post_comment.py`를 호출합니다.

```yaml
- uses: ./.github/actions/review-pr
  with:
    pr-number: ${{ github.event.pull_request.number }}
    github-token: ${{ secrets.GITHUB_TOKEN }}
    model: gemini-2.5-pro          # 선택 (기본값)
    max-diff-bytes: '80000'        # 선택 (기본값)
    review-instructions: ''        # 선택: 추가 리뷰 지침
```

### `handle-reply`

새 PR 댓글이 AI가 작성한 댓글의 답글인지 감지하고, Gemini의 응답을 게시합니다.
내부적으로 `_scripts/find_parent_comment.py`와 `_scripts/build_reply_prompt.py`를 호출합니다.

```yaml
- uses: ./.github/actions/handle-reply
  with:
    comment-id: ${{ github.event.comment.id }}
    comment-body: ${{ github.event.comment.body }}
    pr-number: ${{ github.event.issue.number }}
    github-token: ${{ secrets.GITHUB_TOKEN }}
```

---

## 리뷰 결과 형식

Gemini는 아래 형식으로 리뷰를 작성합니다.

```
## Summary
전체적인 코드 품질에 대한 2-4문장 평가.

### CRITICAL
- `src/auth.py:42` — SQL 쿼리에 사용자 입력이 직접 삽입되어 인젝션 위험이 있습니다.

### HIGH
- `src/api.py:17` — 인증 토큰 만료 처리가 누락되어 있습니다.

### MEDIUM / LOW / NOTE
...

---
**Verdict:** ⚠️ Approved with suggestions
<!-- gemini-review -->
```

`<!-- gemini-review -->` 마커는 봇 루프 방지를 위해 모든 AI 댓글에 자동으로 추가됩니다.

---

## 봇 루프 방지

AI 댓글이 또 다른 AI 응답을 무한히 유발하지 않도록 3중 방어합니다.

1. 워크플로우 `if` 조건: `github.event.comment.user.type != 'Bot'`
2. 워크플로우 `if` 조건: `!contains(github.event.comment.body, '<!-- gemini-review -->')`
3. `find_parent_comment.py` 내부: `<!-- gemini-review -->` 마커가 있는 부모 댓글이 없으면 동작하지 않음

---

## 테스트

핵심 Python 로직을 로컬에서 빠르게 단위 테스트할 수 있습니다.

### 의존성 설치

```bash
pip install pytest pytest-cov
```

### 실행

```bash
# 단위 테스트 (46개, ~0.5초)
pytest

# 커버리지 포함
pytest --cov --cov-report=term-missing
```

```
Name                                              Stmts   Miss  Cover
---------------------------------------------------------------------
.github/actions/_scripts/build_prompt.py             41      3    93%
.github/actions/_scripts/build_reply_prompt.py       30      2    93%
.github/actions/_scripts/find_parent_comment.py      46      2    96%
.github/actions/_scripts/post_comment.py             40      1    98%
---------------------------------------------------------------------
TOTAL                                               157      8    95%
```

### mock Gemini CLI를 사용한 통합 테스트 (act)

```bash
# act 설치: https://github.com/nektos/act
PATH="tests/mocks:$PATH" act pull_request \
  --secret GITHUB_TOKEN=$(gh auth token) \
  --eventpath tests/fixtures/events/pull_request_opened.json
```

`tests/mocks/gemini`는 실제 API 없이 고정된 리뷰를 반환하는 shell mock입니다.

---

## Vault OIDC 설정 (선택)

장기 토큰 없이 단기 OIDC 자격증명으로 Vault에서 API 키를 가져옵니다.

1. Vault JWT 인증 방식 및 역할 설정 (GitHub OIDC 엔드포인트 사용)
2. 해당 역할에 Gemini API 키가 저장된 KV v2 경로 읽기 권한 부여
3. 저장소 시크릿에 `VAULT_URL`, `VAULT_ROLE`, `VAULT_SECRET_PATH` 등록
4. 워크플로우 job에 `id-token: write` 권한 필요 (이미 포함되어 있음)

---

## 제한 사항

| 항목 | 제한 | 동작 |
|---|---|---|
| diff 크기 | 80,000 bytes | 초과 시 잘라내고 안내 문구 추가 |
| 댓글 길이 | 60,000 chars | 초과 시 잘라내고 Actions 로그 링크 안내 |
| 동시 실행 | PR당 1개 | 새 커밋이 오면 진행 중 리뷰 취소 후 재실행 |
| `comment-body` 주입 | 환경 변수 경유 | 쉘 특수문자로 인한 인젝션 방지 (`printf '%s'` 사용) |
