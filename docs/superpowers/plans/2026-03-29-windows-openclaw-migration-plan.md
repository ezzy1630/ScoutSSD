# Windows OpenClaw Migration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move ScoutScholar from the Mac development setup to the Windows machine with OpenClaw in WSL2, while preserving the new build-mode safety model and the Qwen-only budget profile.

**Architecture:** Treat Windows as the next host for OpenClaw, LiteLLM-or-direct Model Studio access, and the ScoutScholar API in build mode. Keep the migration bounded: first prove startup, config, and OpenClaw connectivity on Windows, then run one authenticated canary lane there before any live-mode autonomy.

**Tech Stack:** Windows 11, WSL2 Ubuntu, Docker, FastAPI, PostgreSQL, OpenClaw, Alibaba Model Studio

---

### Task 1: Create A Windows-Specific Environment Template For The Qwen Budget Stack

**Files:**
- Create: `docs/openclaw/windows-env-template.md`
- Modify: `.env.example`
- Modify: `docs/openclaw/windows-wsl2-setup.md`

- [ ] **Step 1: Write the failing documentation check**

```bash
test -f docs/openclaw/windows-env-template.md
```

Expected: FAIL because the Windows-specific template file does not exist yet.

- [ ] **Step 2: Create the template**

Write `docs/openclaw/windows-env-template.md` with:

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

Update `.env.example` and `docs/openclaw/windows-wsl2-setup.md` to match this exact migration target.

- [ ] **Step 3: Verify the template exists**

Run: `test -f docs/openclaw/windows-env-template.md`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add docs/openclaw/windows-env-template.md .env.example docs/openclaw/windows-wsl2-setup.md
git commit -m "docs: add Windows WSL2 env template for the Qwen budget stack"
```

### Task 2: Add A Windows/WSL2 Preflight Script

**Files:**
- Create: `scripts/windows-preflight.sh`
- Modify: `docs/openclaw/windows-wsl2-setup.md`
- Modify: `browser-use/tests/test_main.py`

- [ ] **Step 1: Write the failing shell smoke check**

```bash
test -x scripts/windows-preflight.sh
```

Expected: FAIL because the script does not exist yet.

- [ ] **Step 2: Write the minimal implementation**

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

Update the Windows setup doc so this script is the first command run after cloning the repo into WSL2.

- [ ] **Step 3: Add a small test for build-mode assumptions**

```python
def test_openclaw_actions_require_build_mode(monkeypatch):
    import main

    monkeypatch.setattr(main, "apply_schema", lambda: None)
    monkeypatch.setenv("SCOUTSCHOLAR_BUILD_MODE", "false")

    with TestClient(main.app) as client:
        response = client.post("/openclaw/actions/run-supervisor-tick")

    assert response.status_code == 503
```

- [ ] **Step 4: Run verification**

Run: `bash scripts/windows-preflight.sh`
Expected: Docker tools present, env vars present, build/live scripts executable

Run: `./.venv/bin/pytest browser-use/tests/test_main.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add scripts/windows-preflight.sh docs/openclaw/windows-wsl2-setup.md browser-use/tests/test_main.py
git commit -m "chore: add a Windows WSL2 preflight check"
```

### Task 3: Add An OpenClaw Connectivity Smoke Test For Windows Build Mode

**Files:**
- Create: `scripts/check-openclaw-bridge.sh`
- Modify: `docs/openclaw/runbooks/build-mode.md`
- Modify: `docs/openclaw/windows-wsl2-setup.md`

- [ ] **Step 1: Write the failing smoke check**

```bash
test -x scripts/check-openclaw-bridge.sh
```

Expected: FAIL because the script does not exist yet.

- [ ] **Step 2: Write the minimal implementation**

Create `scripts/check-openclaw-bridge.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail

curl -fsS http://localhost:8001/openclaw/status
curl -fsS -X POST http://localhost:8001/openclaw/actions/refresh-knowledge
```

Update both docs so the required Windows bring-up order is:
1. `bash scripts/start-build-mode.sh`
2. start `browser-use`
3. run `bash scripts/check-openclaw-bridge.sh`
4. only then connect a real source

- [ ] **Step 3: Run verification**

Run: `bash scripts/check-openclaw-bridge.sh`
Expected: JSON status payload, then a successful bounded OpenClaw refresh action

- [ ] **Step 4: Commit**

```bash
git add scripts/check-openclaw-bridge.sh docs/openclaw/runbooks/build-mode.md docs/openclaw/windows-wsl2-setup.md
git commit -m "chore: add an OpenClaw bridge smoke test for Windows build mode"
```

### Task 4: Define The Windows Go/No-Go Canary Exit Criteria

**Files:**
- Modify: `docs/openclaw/windows-wsl2-setup.md`
- Modify: `docs/openclaw/runbooks/build-mode.md`
- Create: `docs/openclaw/windows-canary-checklist.md`

- [ ] **Step 1: Write the failing documentation check**

```bash
test -f docs/openclaw/windows-canary-checklist.md
```

Expected: FAIL because the checklist does not exist yet.

- [ ] **Step 2: Write the checklist**

Create `docs/openclaw/windows-canary-checklist.md` with:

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

Update the other Windows docs so this checklist is the explicit gate before:
- enabling the supervisor by default
- enabling final submit
- turning on n8n

- [ ] **Step 3: Verify the checklist exists**

Run: `test -f docs/openclaw/windows-canary-checklist.md`
Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add docs/openclaw/windows-canary-checklist.md docs/openclaw/windows-wsl2-setup.md docs/openclaw/runbooks/build-mode.md
git commit -m "docs: define Windows canary exit criteria before live mode"
```
