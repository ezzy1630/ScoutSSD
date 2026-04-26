# Mac Do-Now Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Finish every Mac-completable task needed to prepare ScoutScholar for a Windows migration: lock the system to a Qwen budget profile, add the Mac canary scripts and evidence checks, and tighten the docs to make the Windows move low-risk.

**Architecture:** Keep the current reliability and OpenClaw bridge work, but simplify the provider strategy to Alibaba Model Studio only. Use the Mac as the last staging environment for code, scripts, runbooks, and one bounded live canary lane, while explicitly deferring any true Windows validation to the later migration plan.

**Tech Stack:** Python/FastAPI, PostgreSQL, Playwright/browser-use, Docker, pytest, Vitest, Alibaba Model Studio

---

### Task 1: Lock Model Routing To A Qwen Budget Profile

**Files:**
- Modify: `browser-use/model_router.py`
- Modify: `browser-use/tests/test_scraper.py`
- Modify: `browser-use/tests/test_submitter.py`
- Modify: `.env.example`

- [ ] **Step 1: Write the failing router test**

```python
def test_choose_budget_qwen_route_prefers_flash_and_escalates_to_plus():
    from model_router import choose_model_route

    route = choose_model_route(task="agent", budget_tier="cheap")

    assert route.primary == "modelstudio/qwen-flash"
    assert route.fallbacks == ["modelstudio/qwen3.5-plus"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `./.venv/bin/pytest browser-use/tests/test_scraper.py::test_choose_budget_qwen_route_prefers_flash_and_escalates_to_plus -q`
Expected: FAIL because the current router still prefers `qwen3.5-plus` with Gemini and MiniMax fallbacks.

- [ ] **Step 3: Write the minimal implementation**

```python
def choose_model_route(*, task: str, budget_tier: str) -> ModelRoute:
    if budget_tier == "cheap":
        if task == "agent":
            return ModelRoute(
                primary="modelstudio/qwen-flash",
                fallbacks=["modelstudio/qwen3.5-plus"],
            )
        return ModelRoute(
            primary="modelstudio/qwen-flash",
            fallbacks=[],
        )
    return ModelRoute(
        primary="modelstudio/qwen3.5-plus",
        fallbacks=["modelstudio/qwen-flash"],
    )
```

Update `.env.example` so the documented defaults are `MODEL_PROVIDER=modelstudio` and `SCOUTSCHOLAR_LOCAL_LLM_ENABLED=false`.

- [ ] **Step 4: Run tests to verify green**

Run: `./.venv/bin/pytest browser-use/tests/test_scraper.py browser-use/tests/test_submitter.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add browser-use/model_router.py browser-use/tests/test_scraper.py browser-use/tests/test_submitter.py .env.example
git commit -m "feat: switch cheap routing to a Qwen-only budget profile"
```

### Task 2: Add The Mac Canary Script And Build-Mode Runbook Updates

**Files:**
- Create: `scripts/run-canary-lane.sh`
- Modify: `docs/openclaw/runbooks/build-mode.md`
- Modify: `browser-use/tests/test_main.py`

- [ ] **Step 1: Write the failing status-payload test**

```python
def test_openclaw_status_exposes_build_and_safe_mode_flags(monkeypatch):
    import main

    monkeypatch.setattr(main, "apply_schema", lambda: None)
    monkeypatch.setattr(main, "fetch_supervisor_counts", lambda: {"ready_for_review": 1})
    monkeypatch.setenv("SCOUTSCHOLAR_BUILD_MODE", "true")
    monkeypatch.setenv("SCOUTSCHOLAR_SAFE_MODE", "true")

    with TestClient(main.app) as client:
        payload = client.get("/openclaw/status").json()

    assert payload["build_mode"] is True
    assert payload["safe_mode"] is True
```

- [ ] **Step 2: Run test to verify it fails if the route contract is incomplete**

Run: `./.venv/bin/pytest browser-use/tests/test_main.py::test_openclaw_status_exposes_build_and_safe_mode_flags -q`
Expected: PASS if already implemented, otherwise FAIL for the missing build/safe mode fields.

- [ ] **Step 3: Write the minimal implementation**

Create `scripts/run-canary-lane.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

export MODEL_PROVIDER=modelstudio
export SCOUTSCHOLAR_BUILD_MODE=true
export SCOUTSCHOLAR_SAFE_MODE=true
export SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED=false
export SCOUTSCHOLAR_SUPERVISOR_ENABLED=false

source_name="${1:?usage: ./scripts/run-canary-lane.sh <source_name>}"

curl -fsS http://localhost:8001/openclaw/status
curl -fsS -X POST http://localhost:8001/openclaw/actions/connect-source \
  -H 'Content-Type: application/json' \
  -d "{\"source\":\"${source_name}\"}"
curl -fsS -X POST http://localhost:8001/openclaw/actions/run-supervisor-tick
```

Update the build-mode runbook so the approved Mac canary lane is:
- one source only
- one authenticated item only
- final submit disabled
- audit and browser-run evidence required

- [ ] **Step 4: Run verification**

Run: `./.venv/bin/pytest browser-use/tests/test_main.py -q`
Expected: PASS

Run: `bash scripts/start-build-mode.sh`
Expected: only Postgres starts

Run: `bash scripts/run-canary-lane.sh scholarships360`
Expected: build-mode status returns and one bounded canary action sequence runs

- [ ] **Step 5: Commit**

```bash
git add scripts/run-canary-lane.sh docs/openclaw/runbooks/build-mode.md browser-use/tests/test_main.py
git commit -m "feat: add a bounded Mac canary lane for Qwen budget validation"
```

### Task 3: Add The Mac Evidence Check Script

**Files:**
- Create: `scripts/check-canary-artifacts.sh`
- Modify: `browser-use/tests/test_repositories.py`
- Modify: `docs/openclaw/runbooks/build-mode.md`

- [ ] **Step 1: Write the failing repository verification test**

```python
def test_submission_audit_log_and_browser_run_are_queryable_after_canary():
    from repositories import list_submission_audit_logs, fetch_all

    audit_rows = list_submission_audit_logs()
    browser_rows = fetch_all("SELECT * FROM browser_runs ORDER BY created_at DESC LIMIT 5")

    assert isinstance(audit_rows, list)
    assert isinstance(browser_rows, list)
```

- [ ] **Step 2: Run test to verify behavior**

Run: `./.venv/bin/pytest browser-use/tests/test_repositories.py::test_submission_audit_log_and_browser_run_are_queryable_after_canary -q`
Expected: PASS if helpers already exist, otherwise FAIL with a small repository gap to close.

- [ ] **Step 3: Write the minimal implementation**

Create `scripts/check-canary-artifacts.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail

psql "${DATABASE_URL:-postgresql://scoutscholar:CHANGE_ME@localhost:5432/scoutscholar}" -Atc "
select 'browser_runs=' || count(*) from browser_runs
union all
select 'submission_audit_logs=' || count(*) from submission_audit_logs
union all
select 'review_step_preparations=' || count(*) from application_preparations where platform_step = 'review_step'
union all
select 'submitted_confirmation_preparations=' || count(*) from application_preparations where platform_step = 'submitted_confirmation';
"
```

Update the runbook so Mac canary success requires:
- non-zero `browser_runs`
- at least one `review_step` or `submitted_confirmation`
- audit evidence if confirmation is reached

- [ ] **Step 4: Run verification**

Run: `bash scripts/check-canary-artifacts.sh`
Expected: non-zero browser evidence after a successful canary

- [ ] **Step 5: Commit**

```bash
git add scripts/check-canary-artifacts.sh browser-use/tests/test_repositories.py docs/openclaw/runbooks/build-mode.md
git commit -m "chore: add Mac canary evidence checks"
```

### Task 4: Prepare Windows Docs And Scripts Without Claiming Migration Completion

**Files:**
- Create: `docs/openclaw/windows-env-template.md`
- Create: `docs/openclaw/windows-canary-checklist.md`
- Create: `scripts/windows-preflight.sh`
- Create: `scripts/check-openclaw-bridge.sh`
- Modify: `docs/openclaw/windows-wsl2-setup.md`

- [ ] **Step 1: Write the failing file-existence checks**

```bash
test -f docs/openclaw/windows-env-template.md
test -f docs/openclaw/windows-canary-checklist.md
test -x scripts/windows-preflight.sh
test -x scripts/check-openclaw-bridge.sh
```

Expected: FAIL because these Windows-prep artifacts do not exist yet.

- [ ] **Step 2: Write the minimal implementation**

Create `docs/openclaw/windows-env-template.md`:

```md
# Windows WSL2 Env Template

MODEL_PROVIDER=modelstudio
MODELSTUDIO_API_KEY=replace_me
SCOUTSCHOLAR_LOCAL_LLM_ENABLED=false
SCOUTSCHOLAR_BUILD_MODE=true
SCOUTSCHOLAR_SAFE_MODE=true
SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED=false
SCOUTSCHOLAR_SUPERVISOR_ENABLED=false
SCOUTSCHOLAR_ENABLE_INTERACTIVE_CONNECT=false
SCOUTSCHOLAR_SESSION_KEY=replace_me
```

Create `docs/openclaw/windows-canary-checklist.md`:

```md
# Windows Canary Checklist

- Build mode enabled
- Safe mode enabled
- Qwen provider auth working
- One source connected interactively
- One supervisor tick reaches `review_step` or `submitted_confirmation`
- `browser_runs` evidence present
- `submission_audit_logs` present if confirmation is reached
- Manual operator sign-off before live mode
```

Create `scripts/windows-preflight.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail

echo "Checking Docker..."
docker --version
docker compose version

echo "Checking WSL env..."
test -n "${MODELSTUDIO_API_KEY:-}"
test -n "${SCOUTSCHOLAR_SESSION_KEY:-}"

echo "Checking build-mode scripts..."
test -x scripts/start-build-mode.sh
test -x scripts/start-live-mode.sh
```

Create `scripts/check-openclaw-bridge.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail

curl -fsS http://localhost:8001/openclaw/status
curl -fsS -X POST http://localhost:8001/openclaw/actions/refresh-knowledge
```

Update `docs/openclaw/windows-wsl2-setup.md` so it clearly says these are preparation artifacts to be executed later on the Windows machine, not proof that the migration is done.

- [ ] **Step 3: Verify the artifacts exist**

Run: `test -f docs/openclaw/windows-env-template.md`
Expected: PASS

Run: `test -f docs/openclaw/windows-canary-checklist.md`
Expected: PASS

Run: `test -x scripts/windows-preflight.sh`
Expected: PASS

Run: `test -x scripts/check-openclaw-bridge.sh`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add docs/openclaw/windows-env-template.md docs/openclaw/windows-canary-checklist.md scripts/windows-preflight.sh scripts/check-openclaw-bridge.sh docs/openclaw/windows-wsl2-setup.md
git commit -m "docs: prepare Windows migration artifacts without executing the migration"
```
