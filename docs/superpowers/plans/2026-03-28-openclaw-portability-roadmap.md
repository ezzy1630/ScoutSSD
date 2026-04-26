# OpenClaw Portability And Orchestration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Prepare ScoutScholar for a Windows + OpenClaw deployment where the current repo remains the domain service and OpenClaw becomes the orchestration layer, using cheap cloud models with local fallback only.

**Architecture:** Keep scholarship logic in this repo, isolate platform-specific host behavior behind adapters, and expose a narrow orchestration surface that OpenClaw can call safely from WSL2. Use a cloud-primary provider strategy with spend caps and deterministic fallbacks rather than a local-only agent brain on 16 GB CPU hardware.

**Tech Stack:** Python/FastAPI, PostgreSQL, Playwright, OpenClaw, WSL2, OpenAI-compatible provider APIs

---

### Task 1: Abstract Host-Specific Browser Profile And Secret Backends

**Files:**
- Create: `browser-use/platform_host.py`
- Modify: `browser-use/source_connect.py`
- Modify: `browser-use/session_store.py`
- Modify: `.env.example`
- Test: `browser-use/tests/test_source_connect.py`
- Test: `browser-use/tests/test_session_store.py`

- [ ] **Step 1: Write the failing platform-path test**

```python
def test_detect_chrome_profile_root_for_windows(monkeypatch):
    from platform_host import chrome_profile_root

    monkeypatch.setenv("LOCALAPPDATA", r"C:\\Users\\YOUR_USERNAME\\AppData\\Local")

    assert chrome_profile_root("windows").endswith(r"Google\\Chrome\\User Data")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `./.venv/bin/pytest browser-use/tests/test_source_connect.py::test_detect_chrome_profile_root_for_windows -q`
Expected: FAIL because the code is still macOS-specific.

- [ ] **Step 3: Write the minimal implementation**

```python
def chrome_profile_root(platform_name: str | None = None) -> Path:
    platform_name = (platform_name or sys.platform).lower()
    if platform_name.startswith("win"):
        return Path(os.environ["LOCALAPPDATA"]) / "Google" / "Chrome" / "User Data"
    if platform_name == "darwin":
        return Path.home() / "Library" / "Application Support" / "Google" / "Chrome"
    return Path.home() / ".config" / "google-chrome"
```

Create a parallel key-provider helper so `session_store.py` can use macOS Keychain, Windows Credential Manager, or an explicit `SCOUTSCHOLAR_SESSION_KEY`.

- [ ] **Step 4: Write the failing key-provider test**

```python
def test_load_session_key_prefers_explicit_env(monkeypatch):
    from session_store import load_encryption_key

    monkeypatch.setenv("SCOUTSCHOLAR_SESSION_KEY", "test-key")

    assert load_encryption_key() == "test-key"
```

- [ ] **Step 5: Run tests to verify green**

Run: `./.venv/bin/pytest browser-use/tests/test_source_connect.py browser-use/tests/test_session_store.py -q`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add browser-use/platform_host.py browser-use/source_connect.py browser-use/session_store.py browser-use/tests/test_source_connect.py browser-use/tests/test_session_store.py .env.example
git commit -m "feat: abstract host-specific profile and secret backends"
```

### Task 2: Introduce Cloud-Primary Model Routing With Cheap Defaults

**Files:**
- Create: `browser-use/model_router.py`
- Modify: `browser-use/scraper.py`
- Modify: `browser-use/submitter.py`
- Modify: `.env.example`
- Create: `docs/model-provider-matrix.md`
- Test: `browser-use/tests/test_scraper.py`
- Test: `browser-use/tests/test_submitter.py`

- [ ] **Step 1: Write the failing router test**

```python
def test_choose_primary_background_model_prefers_modelstudio_plus():
    from model_router import choose_model_route

    route = choose_model_route(task="agent", budget_tier="cheap")

    assert route.primary == "modelstudio/qwen3.5-plus"
    assert route.fallbacks[0] == "google/gemini-2.5-flash"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `./.venv/bin/pytest browser-use/tests/test_scraper.py::test_choose_primary_background_model_prefers_modelstudio_plus -q`
Expected: FAIL because no router exists yet.

- [ ] **Step 3: Write the minimal implementation**

```python
@dataclass
class ModelRoute:
    primary: str
    fallbacks: list[str]


def choose_model_route(*, task: str, budget_tier: str) -> ModelRoute:
    if task == "agent" and budget_tier == "cheap":
        return ModelRoute(
            primary="modelstudio/qwen3.5-plus",
            fallbacks=["google/gemini-2.5-flash", "minimax/MiniMax-M2.7"],
        )
    return ModelRoute(
        primary="modelstudio/qwen-turbo",
        fallbacks=["google/gemini-2.5-flash-lite"],
    )
```

Thread `MODEL_PROVIDER`, `MODELSTUDIO_API_KEY`, `GEMINI_API_KEY`, and `MINIMAX_API_KEY` through the scraper and submitter instead of hardwiring MLX as the primary lane.

- [ ] **Step 4: Write the failing submitter fallback test**

```python
def test_get_submitter_llm_uses_cloud_primary_when_local_is_disabled(monkeypatch):
    from submitter import _get_submitter_llm

    monkeypatch.setenv("SCOUTSCHOLAR_LOCAL_LLM_ENABLED", "false")
    monkeypatch.setenv("MODEL_PROVIDER", "modelstudio")

    llm = _get_submitter_llm()
    assert llm is not None
```

- [ ] **Step 5: Run tests to verify green**

Run: `./.venv/bin/pytest browser-use/tests/test_scraper.py browser-use/tests/test_submitter.py -q`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add browser-use/model_router.py browser-use/scraper.py browser-use/submitter.py browser-use/tests/test_scraper.py browser-use/tests/test_submitter.py .env.example docs/model-provider-matrix.md
git commit -m "feat: add cloud-primary model routing for cheap OpenClaw deployment"
```

### Task 3: Add An OpenClaw-Safe Control Surface Instead Of Embedding Logic In OpenClaw

**Files:**
- Create: `browser-use/openclaw_bridge.py`
- Modify: `browser-use/main.py`
- Create: `docs/openclaw/windows-wsl2-setup.md`
- Create: `docs/openclaw/runbooks/build-mode.md`
- Test: `browser-use/tests/test_main.py`

- [ ] **Step 1: Write the failing bridge test**

```python
def test_openclaw_bridge_exposes_read_only_operator_status(client):
    response = client.get("/openclaw/status")

    assert response.status_code == 200
    assert "services" in response.json()
    assert "queues" in response.json()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `./.venv/bin/pytest browser-use/tests/test_main.py::test_openclaw_bridge_exposes_read_only_operator_status -q`
Expected: FAIL because the route does not exist yet.

- [ ] **Step 3: Write the minimal implementation**

```python
@app.get("/openclaw/status")
async def openclaw_status():
    return {
        "services": {
            "supervisor_enabled": supervisor_enabled(),
            "interactive_connect_enabled": interactive_connect_enabled(),
            "final_submit_enabled": final_submit_enabled(),
        },
        "queues": fetch_supervisor_counts(),
    }
```

Add a companion route for bounded actions only: `POST /openclaw/actions/run-supervisor-tick`, `POST /openclaw/actions/refresh-knowledge`, and `POST /openclaw/actions/connect-source`, all protected by build-mode and safe-mode checks.

- [ ] **Step 4: Write the WSL2 deployment docs**

```md
1. Install OpenClaw inside WSL2 Ubuntu, not native Windows.
2. Keep Postgres and the FastAPI service reachable on localhost within WSL2.
3. Put `MODELSTUDIO_API_KEY` or `GEMINI_API_KEY` in `~/.openclaw/.env`.
4. Set ScoutScholar build mode off only after one authenticated lane passes validation.
```

- [ ] **Step 5: Run tests to verify green**

Run: `./.venv/bin/pytest browser-use/tests/test_main.py -q`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add browser-use/openclaw_bridge.py browser-use/main.py browser-use/tests/test_main.py docs/openclaw/windows-wsl2-setup.md docs/openclaw/runbooks/build-mode.md
git commit -m "feat: expose a bounded control surface for OpenClaw orchestration"
```

### Task 4: Add Deployment Profiles For Build Mode Vs Live Mode

**Files:**
- Modify: `docker-compose.yml`
- Modify: `.env.example`
- Modify: `run`
- Create: `scripts/start-build-mode.sh`
- Create: `scripts/start-live-mode.sh`
- Test: `browser-use/tests/test_main.py`

- [ ] **Step 1: Write the failing mode-toggle test**

```python
def test_supervisor_status_reports_disabled_when_build_mode_is_active(monkeypatch):
    from main import supervisor_enabled

    monkeypatch.setenv("SCOUTSCHOLAR_SUPERVISOR_ENABLED", "false")

    assert supervisor_enabled() is False
```

- [ ] **Step 2: Run test to verify it fails or covers missing bootstrap script behavior**

Run: `./.venv/bin/pytest browser-use/tests/test_main.py::test_supervisor_status_reports_disabled_when_build_mode_is_active -q`
Expected: PASS already for the helper, then add shell-script smoke verification next.

- [ ] **Step 3: Write the minimal implementation**

```bash
#!/usr/bin/env bash
set -euo pipefail
export AUTO_SUBMIT_ENABLED=false
export SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED=false
export SCOUTSCHOLAR_ENABLE_INTERACTIVE_CONNECT=false
export SCOUTSCHOLAR_SUPERVISOR_ENABLED=false
docker compose up -d postgres
```

Create the live-mode script as the inverse, but require explicit confirmation flags before bringing up browser automation or n8n.

- [ ] **Step 4: Run verification**

Run: `bash scripts/start-build-mode.sh`
Expected: only `postgres` is started

Run: `docker ps --format 'table {{.Names}}\t{{.Status}}'`
Expected: `scoutssd-postgres-1` only

- [ ] **Step 5: Commit**

```bash
git add docker-compose.yml .env.example run scripts/start-build-mode.sh scripts/start-live-mode.sh
git commit -m "chore: add explicit build and live deployment profiles"
```
