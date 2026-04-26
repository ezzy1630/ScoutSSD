# Qwen Budget Canary Cutover Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cut ScoutScholar over to a strict Qwen-budget operating profile on the Mac, then prove one live authenticated canary lane before moving the system to Windows.

**Architecture:** Keep the current reliability and OpenClaw surfaces intact, but collapse model routing to Alibaba Model Studio only, with one cheap default model and one stronger escalation model. Use build mode, safe mode, and the new telemetry/audit tables to validate one real scholarship lane without enabling broad autonomy.

**Tech Stack:** Python/FastAPI, PostgreSQL, Playwright/browser-use, Vitest, pytest, Docker, Alibaba Model Studio

---

### Task 1: Replace The Current Multi-Provider Router With A Qwen Budget Profile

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
Expected: FAIL because the current route still prefers `qwen3.5-plus` with Gemini and MiniMax fallbacks.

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

Update `.env.example` so `MODEL_PROVIDER=modelstudio` and `SCOUTSCHOLAR_LOCAL_LLM_ENABLED=false` are the documented default values for the upcoming Windows move.

- [ ] **Step 4: Run tests to verify green**

Run: `./.venv/bin/pytest browser-use/tests/test_scraper.py browser-use/tests/test_submitter.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add browser-use/model_router.py browser-use/tests/test_scraper.py browser-use/tests/test_submitter.py .env.example
git commit -m "feat: switch cheap routing to a Qwen-only budget profile"
```

### Task 2: Add A Canary Mode Runbook And One-Source Execution Script

**Files:**
- Create: `scripts/run-canary-lane.sh`
- Modify: `docs/openclaw/runbooks/build-mode.md`
- Modify: `docs/openclaw/windows-wsl2-setup.md`
- Modify: `browser-use/tests/test_main.py`

- [ ] **Step 1: Write the failing canary access test**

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

- [ ] **Step 2: Run test to verify it fails**

Run: `./.venv/bin/pytest browser-use/tests/test_main.py::test_openclaw_status_exposes_build_and_safe_mode_flags -q`
Expected: FAIL if the route payload does not fully expose the canary-state flags.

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

Update both runbooks so the only approved Mac canary lane is:
- one source
- one authenticated item
- final submit disabled
- audit log and browser run evidence required

- [ ] **Step 4: Run tests and smoke verification**

Run: `./.venv/bin/pytest browser-use/tests/test_main.py -q`
Expected: PASS

Run: `bash scripts/start-build-mode.sh`
Expected: only Postgres starts

Run: `bash scripts/run-canary-lane.sh scholarships360`
Expected: OpenClaw status resolves, interactive connect opens, one supervisor tick executes in build mode

- [ ] **Step 5: Commit**

```bash
git add scripts/run-canary-lane.sh docs/openclaw/runbooks/build-mode.md docs/openclaw/windows-wsl2-setup.md browser-use/tests/test_main.py
git commit -m "feat: add a bounded canary lane runbook for Qwen budget validation"
```

### Task 3: Add A Mac-Side Canary Verification Checklist For Evidence And Budget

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

- [ ] **Step 2: Run test to verify it fails only if repository helpers are missing**

Run: `./.venv/bin/pytest browser-use/tests/test_repositories.py::test_submission_audit_log_and_browser_run_are_queryable_after_canary -q`
Expected: PASS or fail with a small helper gap. If it already passes, continue to the shell verification script.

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
select 'review_step_preparations=' || count(*) from application_preparations where platform_step = 'review_step';
"
```

Update the runbook so canary success requires:
- at least one `browser_runs` row
- at least one `platform_step` value of `review_step` or `submitted_confirmation`
- audit evidence if a confirmation state is reached

- [ ] **Step 4: Run verification**

Run: `bash scripts/check-canary-artifacts.sh`
Expected: non-zero `browser_runs`, and at least one relevant `platform_step` after a successful canary

- [ ] **Step 5: Commit**

```bash
git add scripts/check-canary-artifacts.sh browser-use/tests/test_repositories.py docs/openclaw/runbooks/build-mode.md
git commit -m "chore: add evidence checks for the Mac-side canary lane"
```
