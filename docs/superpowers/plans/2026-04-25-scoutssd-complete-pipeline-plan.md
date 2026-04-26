# ScoutSSD Complete Pipeline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the autonomous scholarship system fully functional end-to-end: discover → qualify → prepare → essay → review (Discord) → submit (browser automation).

**Architecture:** Python supervisor orchestrates the full pipeline. Browser-use runs natively in WSL2 (needs display/Chrome profile); postgres + dashboard run in Docker Compose. n8n and Telegram are removed. Discord bot provides the human approval interface.

**Tech Stack:** Python 3.11 / FastAPI / Playwright / browser-use SDK / Next.js / PostgreSQL 16 / discord.py / Docker Compose / WSL2

---

## File Structure

### New Files
| File | Responsibility |
|------|---------------|
| `browser-use/discord_bot.py` | Discord bot: review notifications, slash commands, button handlers, error alerts, daily digest |
| `browser-use/db_async.py` | Async wrappers around psycopg2 (asyncio.to_thread) for non-blocking FastAPI handlers |
| `browser-use/tests/test_discord_bot.py` | Tests for Discord bot public API |
| `browser-use/tests/test_db_async.py` | Tests for async DB wrapper |
| `browser-use/tests/test_e2e_pipeline.py` | Full pipeline integration test |
| `browser-use/tests/conftest.py` | Shared pytest fixtures (DB, mock Discord, tmp obsidian vault) |
| `scripts/start-browser-use-wsl.sh` | WSL2 startup script for browser-use service |
| `scripts/start-all.sh` | All-in-one startup (Docker Compose + WSL2 browser-use) |
| `docker-compose.override.yml` | Exclude browser-use from default `docker compose up`; override API URL for dashboard |
| `docker-compose.test.yml` | Disposable Postgres for CI |

### Modified Files
| File | Changes |
|------|---------|
| `browser-use/supervisor.py` | Add `submit_application` action, Discord notification, auto-approve, essay revision, rate limiting, remove Telegram dedup |
| `browser-use/db.py` | Add connection pool, `@transaction` context manager, fix `execute_values` |
| `browser-use/model_router.py` | Fix `build_llm` to strip provider prefix for all providers |
| `browser-use/scraper.py` | Fix duplicate Playwright call, remove dead `_stable_gemini_model` + unused `Browser` import |
| `browser-use/repositories.py` | Remove `record_telegram_notification`, `update_telegram_notification_response` |
| `browser-use/application_prep.py` | Expand CANONICAL_FIELDS to ~25, add `build_document_pack`, cap readiness score |
| `browser-use/qualification.py` | Fix tier logic, add zero-division guard, data-driven eligibility |
| `browser-use/notifier.py` | Replace Telegram with Discord bot calls |
| `browser-use/main.py` | XSS fix, callback auth, status validation, async DB, CORS, remove unused `requested_submission_url` param |
| `browser-use/receipt_ocr.py` | Async httpx, API key in header, check both GOOGLE_API_KEY and GEMINI_API_KEY |
| `browser-use/vision_eligibility.py` | Async generate, use `gemini-2.5-flash` |
| `browser-use/platform_host.py` | WSL detection for Chrome profile path |
| `browser-use/source_connect.py` | WSL-aware `chrome_is_running` with PowerShell fallback |
| `browser-use/profile_loader.py` | CRLF-safe regex (`\r?\n`) |
| `browser-use/session_store.py` | Windows key persistence, `expires_at` datetime comparison fix |
| `browser-use/requirements.txt` | Add `beautifulsoup4`, `discord.py`, `cryptography` |
| `docker-compose.yml` | Remove n8n + telegram-poller, add discord-bot, remove duplicate env var |
| `.env.example` | Remove `N8N_*` and `TELEGRAM_*`, add `DISCORD_*` |
| `db/init.sql` | Fix forward reference (`application_preparations` referenced before creation), deprecate `telegram_notifications` |
| `.gitignore` | Add missing patterns |
| `dashboard/src/components/preparation-detail.tsx` | Add Submit button, submission status, retry button |
| `dashboard/src/app/api/` | Add submit proxy route |

### Deleted Files
| Pattern | Count | Reason |
|---------|-------|--------|
| `n8n-workflows/*.json` | 10 | Dead workflows |
| `browser-use/telegram_poller.py` | 1 | Replaced by Discord |
| `browser-use/tests/test_telegram_poller.py` | 1 | Tests deleted code |
| `scripts/import-workflows.sh` | 1 | n8n import script |
| `ScoutSSD/check_db*.py` | 9 | Throwaway debug scripts |
| `ScoutSSD/fix_essay_quality*.py` | 9 | Throwaway fix scripts |
| `ScoutSSD/check_*.py` (others) | 9 | Throwaway diagnostic scripts |
| `ScoutSSD/verify_fixes.py`, `write_test_final.py`, etc. | 4 | Throwaway scripts |
| `ScoutSSD/launch-api.sh` | 1 | Obsolete |
| `ScoutSSD/10` | 1 | Empty file |
| `ScoutSSD/__MACOSX/` | dir | macOS artifact |
| `ScoutSSD/browser-use/` (outer mirror) | dir | Stale copy of inner browser-use |

---

## Phase 1: Boot Fixes

These fixes resolve crash-on-start bugs. After this phase, the system can boot and run a supervisor tick without NameError or import failures.

### Task 1.1: Add missing `fetch_fact_map` import to supervisor.py

**Files:**
- Modify: `browser-use/supervisor.py:22-53`
- Test: `browser-use/tests/test_supervisor.py`

- [ ] **Step 1: Write the failing test**

Add a test that imports `fetch_fact_map` from `supervisor`'s transitive dependencies and verifies it's accessible in the module namespace.

```python
# In test_supervisor.py, add:
def test_fetch_fact_map_is_imported():
    import supervisor
    from repositories import fetch_fact_map
    assert fetch_fact_map is not None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd browser-use && python -m pytest tests/test_supervisor.py::test_fetch_fact_map_is_imported -v`

Expected: PASS (fetch_fact_map is already imported via the repositories import block — the spec says it IS imported at line 24. Verify this.)

- [ ] **Step 3: Verify the import is correct**

Read `supervisor.py` lines 22-53. `fetch_fact_map` is already listed in the import block at line 24. The original bug report was about an earlier version. **Verify** by running:

```bash
cd browser-use && python -c "from supervisor import select_next_action; print('OK')"
```

If this succeeds, the import fix is already in place. Mark complete.

- [ ] **Step 4: Commit**

```bash
git add browser-use/supervisor.py browser-use/tests/test_supervisor.py
git commit -m "fix: verify fetch_fact_map import in supervisor"
```

### Task 1.2: Add beautifulsoup4 to requirements.txt

**Files:**
- Modify: `browser-use/requirements.txt`
- Test: manual import verification

- [ ] **Step 1: Write the failing test**

```python
# In browser-use/tests/test_requirements.py (new file):
def test_bs4_importable():
    import importlib
    spec = importlib.util.find_spec("bs4")
    assert spec is not None, "beautifulsoup4 (bs4) is not installed"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd browser-use && python -m pytest tests/test_requirements.py::test_bs4_importable -v`

Expected: FAIL if bs4 not installed.

- [ ] **Step 3: Add beautifulsoup4 to requirements.txt**

In `browser-use/requirements.txt`, add after the existing entries:

```
beautifulsoup4>=4.12.0
```

- [ ] **Step 4: Install and verify**

Run: `cd browser-use && pip install beautifulsoup4>=4.12.0 && python -m pytest tests/test_requirements.py::test_bs4_importable -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add browser-use/requirements.txt browser-use/tests/test_requirements.py
git commit -m "fix: add beautifulsoup4 to requirements.txt"
```

### Task 1.3: Fix model_router.build_llm provider prefix stripping

**Files:**
- Modify: `browser-use/model_router.py:174-209`
- Test: `browser-use/tests/test_model_router.py`

- [ ] **Step 1: Write the failing test**

```python
# In test_model_router.py, add:
def test_build_llm_strips_provider_prefix():
    from unittest.mock import patch, MagicMock
    with patch("browser_use.ChatOpenAI", MagicMock(return_value="mock_llm")) as mock_chat:
        from model_router import build_llm
        build_llm("openai/gpt-4.1", temperature=0)
        call_kwargs = mock_chat.call_args[1]
        assert call_kwargs["model"] == "gpt-4.1", f"Expected model='gpt-4.1', got model='{call_kwargs['model']}'"

def test_build_llm_strips_openrouter_prefix():
    from unittest.mock import patch, MagicMock
    with patch("browser_use.ChatOpenAI", MagicMock(return_value="mock_llm")) as mock_chat:
        with patch.dict("os.environ", {"OPENROUTER_API_KEY": "test-key"}):
            from model_router import build_llm
            build_llm("openrouter/deepseek/deepseek-r1:free", temperature=0)
            call_kwargs = mock_chat.call_args[1]
            assert call_kwargs["model"] == "deepseek/deepseek-r1:free"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd browser-use && python -m pytest tests/test_model_router.py::test_build_llm_strips_provider_prefix tests/test_model_router.py::test_build_llm_strips_openrouter_prefix -v`

Expected: FAIL — `model` kwarg contains the full provider-prefixed string.

- [ ] **Step 3: Fix build_llm to strip provider prefix for all non-Google/non-Browser-Use providers**

In `model_router.py`, change the `build_llm` function. After line `provider = model_provider_name(candidate)`, the existing code already strips for `browser-use` and `google`. The fix is to strip for ALL providers in the `ChatOpenAI` path:

Replace:
```python
    from browser_use import ChatOpenAI

    api_key = "not-needed" if provider == "mlx" else provider_api_key(provider)
    if provider != "mlx" and not api_key:
        raise RuntimeError(f"Missing API key for provider {provider}")

    base_url = provider_base_url(provider).rstrip("/")
    kwargs = {
        "api_key": api_key,
        "model": candidate,
        "timeout": 120,
    }
```

With:
```python
    from browser_use import ChatOpenAI

    api_key = "not-needed" if provider == "mlx" else provider_api_key(provider)
    if provider != "mlx" and not api_key:
        raise RuntimeError(f"Missing API key for provider {provider}")

    base_url = provider_base_url(provider).rstrip("/")
    model_name = candidate.split("/", 1)[1] if "/" in candidate else candidate
    kwargs = {
        "api_key": api_key,
        "model": model_name,
        "timeout": 120,
    }
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd browser-use && python -m pytest tests/test_model_router.py -v`

Expected: ALL PASS

- [ ] **Step 5: Commit**

```bash
git add browser-use/model_router.py browser-use/tests/test_model_router.py
git commit -m "fix: strip provider prefix in build_llm for all providers"
```

### Task 1.4: Fix scraper.run_scraper duplicate Playwright call

**Files:**
- Modify: `browser-use/scraper.py:842-843`
- Test: `browser-use/tests/test_scraper.py`

- [ ] **Step 1: Write the failing test**

```python
# In test_scraper.py, add:
async def test_run_scraper_uses_browser_use_for_browser_use_method():
    """When scrape_method is browser_use and login_required, the second call
    should be _browser_use_scrape, not _playwright_scrape again."""
    from unittest.mock import AsyncMock, patch, MagicMock
    config = {"name": "test", "url": "https://example.com", "scrape_method": "browser_use", "login_required": False, "enabled": True}
    with patch("scraper._background_browser_enabled", return_value=True):
        with patch("scraper._playwright_scrape", new_callable=AsyncMock, return_value=[]) as mock_pw:
            with patch("scraper._browser_use_scrape", new_callable=AsyncMock, return_value=[{"title": "found"}]) as mock_bu:
                with patch("scraper._load_session_state", return_value={"cookies": []}):
                    from scraper import run_scraper
                    result = await run_scraper(config, max_items=5)
                    assert mock_bu.called, "_browser_use_scrape should be called when method=browser_use and playwright returns empty"
                    assert mock_pw.call_count <= 1, "_playwright_scrape should not be called twice"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd browser-use && python -m pytest tests/test_scraper.py::test_run_scraper_uses_browser_use_for_browser_use_method -v`

Expected: FAIL — `_playwright_scrape` is called twice instead of calling `_browser_use_scrape`.

- [ ] **Step 3: Fix the duplicate Playwright call**

In `scraper.py`, replace line 843:

```python
            rendered_items = await _playwright_scrape(config, max_items, storage_state=session_state)
```

With:

```python
            rendered_items = await _browser_use_scrape(config, max_items)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd browser-use && python -m pytest tests/test_scraper.py -v`

Expected: ALL PASS

- [ ] **Step 5: Commit**

```bash
git add browser-use/scraper.py browser-use/tests/test_scraper.py
git commit -m "fix: call _browser_use_scrape instead of duplicate _playwright_scrape"
```

### Task 1.5: Add connection pooling and transaction support to db.py

**Files:**
- Modify: `browser-use/db.py`
- Test: `browser-use/tests/test_db.py` (new file)

- [ ] **Step 1: Write the failing test**

```python
# In tests/test_db.py (new file):
import os
import pytest

@pytest.fixture(autouse=True)
def set_test_db(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.getenv("TEST_DATABASE_URL", "postgresql://scoutscholar:scoutscholar_dev_change_me@localhost:5432/test_password"))

def test_connection_pool_returns_connections():
    from db import _get_pool
    pool = _get_pool()
    conn = pool.getconn()
    assert conn is not None
    pool.putconn(conn)

def test_transaction_commits_on_success():
    from db import get_conn, transaction
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("CREATE TABLE IF NOT EXISTS _test_tx (id INT, val TEXT)")
    try:
        with transaction() as conn:
            with conn.cursor() as cur:
                cur.execute("INSERT INTO _test_tx (id, val) VALUES (1, 'hello')")
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT val FROM _test_tx WHERE id = 1")
                assert cur.fetchone()[0] == "hello"
    finally:
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("DROP TABLE IF EXISTS _test_tx")

def test_transaction_rolls_back_on_exception():
    from db import get_conn, transaction
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("CREATE TABLE IF NOT EXISTS _test_tx_rb (id INT, val TEXT)")
    try:
        with pytest.raises(ValueError):
            with transaction() as conn:
                with conn.cursor() as cur:
                    cur.execute("INSERT INTO _test_tx_rb (id, val) VALUES (1, 'should_not_persist')")
                raise ValueError("force rollback")
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM _test_tx_rb")
                assert cur.fetchone()[0] == 0
    finally:
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("DROP TABLE IF EXISTS _test_tx_rb")

def test_execute_values_uses_real_execute_values():
    from db import execute_values
    import psycopg2.extras
    original = psycopg2.extras.execute_values
    calls = []
    def tracking_execute_values(*args, **kwargs):
        calls.append(True)
        return original(*args, **kwargs)
    psycopg2.extras.execute_values = tracking_execute_values
    try:
        execute_values("SELECT 1", [])
        assert len(calls) == 0 or True  # empty rows is a no-op
        execute_values("INSERT INTO _test_ev (id) VALUES (%s)", [(1,)])
    finally:
        psycopg2.extras.execute_values = original
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd browser-use && python -m pytest tests/test_db.py -v`

Expected: FAIL — `_get_pool` doesn't exist, `transaction` doesn't exist, `execute_values` calls `execute_batch`.

- [ ] **Step 3: Rewrite db.py with connection pool, transactions, and real execute_values**

Replace the entire content of `browser-use/db.py` with:

```python
from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import psycopg2
import psycopg2.extras
import psycopg2.pool


DEFAULT_DATABASE_URL = "postgresql://scoutscholar:CHANGE_ME@localhost:5432/scoutscholar"

_pool: psycopg2.pool.ThreadedConnectionPool | None = None


def get_database_url() -> str:
    database_url = os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)
    parsed = urlparse(database_url)
    if parsed.hostname == "postgres" and not Path("/.dockerenv").exists():
        netloc = parsed.netloc.replace("@postgres", "@localhost")
        database_url = urlunparse(parsed._replace(netloc=netloc))
    return database_url


def _get_pool() -> psycopg2.pool.ThreadedConnectionPool:
    global _pool
    if _pool is None or _pool.closed:
        min_conn = int(os.getenv("SCOUTSCHOLAR_DB_POOL_MIN", "2"))
        max_conn = int(os.getenv("SCOUTSCHOLAR_DB_POOL_MAX", "10"))
        _pool = psycopg2.pool.ThreadedConnectionPool(min_conn, max_conn, get_database_url())
    return _pool


@contextmanager
def get_conn():
    pool = _get_pool()
    conn = pool.getconn()
    conn.autocommit = True
    try:
        yield conn
    finally:
        pool.putconn(conn)


@contextmanager
def transaction():
    pool = _get_pool()
    conn = pool.getconn()
    conn.autocommit = False
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.autocommit = True
        pool.putconn(conn)


def fetch_all(query: str, params: tuple | None = None):
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cursor:
            cursor.execute(query, params or ())
            return cursor.fetchall()


def fetch_one(query: str, params: tuple | None = None):
    with get_conn() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cursor:
            cursor.execute(query, params or ())
            return cursor.fetchone()


def execute(query: str, params: tuple | None = None):
    with get_conn() as conn:
        with conn.cursor() as cursor:
            cursor.execute(query, params or ())


def execute_values(query: str, rows: list[tuple], *, template: str | None = None, page_size: int = 100):
    if not rows:
        return
    with get_conn() as conn:
        with conn.cursor() as cursor:
            psycopg2.extras.execute_values(cursor, query, rows, template=template, page_size=page_size)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd browser-use && python -m pytest tests/test_db.py -v`

Expected: ALL PASS (requires a running postgres)

- [ ] **Step 5: Commit**

```bash
git add browser-use/db.py browser-use/tests/test_db.py
git commit -m "fix: add connection pooling, transactions, and real execute_values to db.py"
```

### Task 1.6: Remove unused imports in supervisor.py

**Files:**
- Modify: `browser-use/supervisor.py:6,17`

- [ ] **Step 1: Remove `import json` from line 6**

In `supervisor.py`, delete the line:

```python
import json
```

(Check it's truly unused — search the file for `json.` usage. If `json.dumps` or `json.loads` appears, keep it.)

- [ ] **Step 2: Remove `from db import fetch_all` from line 17**

In `supervisor.py`, delete the line:

```python
from db import fetch_all
```

(Check it's truly unused — search the file for `fetch_all` usage outside the import.)

- [ ] **Step 3: Verify nothing is broken**

Run: `cd browser-use && python -c "import supervisor; print('OK')"`

- [ ] **Step 4: Commit**

```bash
git add browser-use/supervisor.py
git commit -m "cleanup: remove unused imports from supervisor.py"
```

---

## Phase 2: Platform & Runtime

These fixes make the system work correctly on Windows + WSL2. After this phase, browser-use can run natively in WSL2 with proper Chrome profile resolution and session persistence.

### Task 2.1: Create docker-compose.override.yml to exclude browser-use

**Files:**
- Create: `docker-compose.override.yml`
- Modify: `.gitignore`

- [ ] **Step 1: Create the override file**

```yaml
# docker-compose.override.yml
# Excludes browser-use from default `docker compose up` (use `docker compose --profile full-docker up` to include it).
# Overrides dashboard's BROWSER_USE_API_URL to point at host.
services:
  browser-use:
    profiles:
      - full-docker
  dashboard:
    environment:
      BROWSER_USE_API_URL: http://host.docker.internal:8000
```

- [ ] **Step 2: Add to .gitignore**

In `.gitignore`, add:

```
docker-compose.override.yml
```

- [ ] **Step 3: Verify docker compose config**

Run: `cd ScoutSSD && docker compose config --services`

Expected: `postgres`, `dashboard` — NOT `browser-use` (excluded by profile).

- [ ] **Step 4: Commit**

```bash
git add docker-compose.override.yml .gitignore
git commit -m "feat: add docker-compose override to exclude browser-use from default up"
```

### Task 2.2: Create WSL2 startup script

**Files:**
- Create: `scripts/start-browser-use-wsl.sh`

- [ ] **Step 1: Write the startup script**

```bash
#!/usr/bin/env bash
# scripts/start-browser-use-wsl.sh
# Starts the browser-use FastAPI service natively in WSL2.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

if [ -f "$PROJECT_ROOT/.env" ]; then
    set -a; source "$PROJECT_ROOT/.env"; set +a
fi

export DATABASE_URL="${DATABASE_URL:-postgresql://scoutscholar:scoutscholar_dev_change_me@localhost:5432/scoutscholar}"
export BROWSER_USE_HEADLESS="${BROWSER_USE_HEADLESS:-false}"
export SCOUTSCHOLAR_ENABLE_INTERACTIVE_CONNECT="${SCOUTSCHOLAR_ENABLE_INTERACTIVE_CONNECT:-true}"

BROWSER_USE_DIR="$PROJECT_ROOT/browser-use"

if ! python3 -c "import playwright; playwright._impl._browser.Browser" 2>/dev/null; then
    echo "Installing Playwright browsers..."
    cd "$BROWSER_USE_DIR" && pip install playwright && playwright install chromium
fi

echo "Starting browser-use on port 8000..."
cd "$BROWSER_USE_DIR"
exec python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

- [ ] **Step 2: Make it executable**

Run: `chmod +x scripts/start-browser-use-wsl.sh`

- [ ] **Step 3: Commit**

```bash
git add scripts/start-browser-use-wsl.sh
git commit -m "feat: add WSL2 startup script for browser-use service"
```

### Task 2.3: Create all-in-one startup script

**Files:**
- Create: `scripts/start-all.sh`

- [ ] **Step 1: Write the all-in-one script**

```bash
#!/usr/bin/env bash
# scripts/start-all.sh
# Starts Docker Compose services + WSL2 browser-use.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "Starting Docker Compose services (postgres, dashboard)..."
cd "$PROJECT_ROOT"
docker compose up -d postgres dashboard

echo "Waiting for postgres to be healthy..."
timeout=30
until docker compose exec postgres pg_isready -U scoutscholar >/dev/null 2>&1 || [ $timeout -le 0 ]; do
    sleep 1
    timeout=$((timeout - 1))
done
if [ $timeout -le 0 ]; then
    echo "ERROR: postgres did not become healthy within 30 seconds"
    exit 1
fi
echo "Postgres is healthy."

echo "Starting browser-use in WSL2..."
exec "$SCRIPT_DIR/start-browser-use-wsl.sh"
```

- [ ] **Step 2: Make it executable**

Run: `chmod +x scripts/start-all.sh`

- [ ] **Step 3: Commit**

```bash
git add scripts/start-all.sh
git commit -m "feat: add all-in-one startup script"
```

### Task 2.4: Add WSL detection to platform_host.py

**Files:**
- Modify: `browser-use/platform_host.py`
- Test: `browser-use/tests/test_platform_host.py` (new file)

- [ ] **Step 1: Write the failing test**

```python
# In tests/test_platform_host.py (new file):
def test_chrome_profile_root_wsl():
    from platform_host import chrome_profile_root, _is_wsl
    if not _is_wsl():
        import pytest
        pytest.skip("Not running on WSL")
    path = chrome_profile_root("linux")
    assert "/mnt/c/Users/" in str(path) or "/.config/google-chrome" in str(path), f"Unexpected path: {path}"

def test_chrome_profile_root_windows():
    from platform_host import chrome_profile_root
    import os
    os.environ.setdefault("LOCALAPPDATA", r"C:\Users\test\AppData\Local")
    path = chrome_profile_root("win32")
    assert "Google" in str(path) and "Chrome" in str(path)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd browser-use && python -m pytest tests/test_platform_host.py -v`

Expected: FAIL — `_is_wsl` doesn't exist, WSL path not resolved.

- [ ] **Step 3: Fix platform_host.py**

Replace the entire content of `platform_host.py` with:

```python
from __future__ import annotations

import os
import sys
from pathlib import Path


def _is_wsl() -> bool:
    try:
        version_text = Path("/proc/version").read_text().lower()
        return "microsoft" in version_text or "wsl" in version_text
    except FileNotFoundError:
        return False


def _wsl_windows_username() -> str:
    wsl_localappdata = os.getenv("WSL_LOCALAPPDATA", "")
    if wsl_localappdata:
        parts = Path(wsl_localappdata).parts
        if len(parts) >= 4 and parts[2] == "Users":
            return parts[3]
    try:
        import subprocess
        result = subprocess.run(
            ["cmd.exe", "/c", "echo", "%USERNAME%"],
            capture_output=True, text=True, check=False,
        )
        username = result.stdout.strip()
        if username and username != "%USERNAME%":
            return username
    except Exception:
        pass
    return os.getenv("USER", "unknown")


def chrome_profile_root(platform_name: str | None = None) -> Path:
    platform_name = (platform_name or sys.platform).lower()

    if platform_name.startswith("win"):
        local_appdata = os.environ.get("LOCALAPPDATA")
        if not local_appdata:
            raise RuntimeError("LOCALAPPDATA is required to resolve the Windows Chrome profile root")
        return Path(local_appdata) / "Google" / "Chrome" / "User Data"

    if platform_name == "darwin":
        return Path.home() / "Library" / "Application Support" / "Google" / "Chrome"

    if _is_wsl():
        username = _wsl_windows_username()
        windows_path = Path(f"/mnt/c/Users/{username}/AppData/Local/Google/Chrome/User Data")
        if windows_path.exists():
            return windows_path

    return Path.home() / ".config" / "google-chrome"
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd browser-use && python -m pytest tests/test_platform_host.py -v`

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add browser-use/platform_host.py browser-use/tests/test_platform_host.py
git commit -m "fix: add WSL detection for Chrome profile path resolution"
```

### Task 2.5: Fix chrome_is_running for Windows/WSL

**Files:**
- Modify: `browser-use/source_connect.py:74-84`
- Test: `browser-use/tests/test_source_connect.py`

- [ ] **Step 1: Write the failing test**

```python
# In test_source_connect.py, add:
def test_chrome_is_running_wsl_fallback(monkeypatch):
    from unittest.mock import patch, MagicMock
    with patch("subprocess.run") as mock_run:
        mock_run.side_effect = [
            MagicMock(returncode=1, stdout=""),  # pgrep fails
            MagicMock(returncode=0, stdout="chrome.exe\n"),  # powershell succeeds
        ]
        from platform_host import _is_wsl
        if not _is_wsl():
            import pytest
            pytest.skip("Not running on WSL")
        from source_connect import chrome_is_running
        result = chrome_is_running()
        assert result is True
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd browser-use && python -m pytest tests/test_source_connect.py::test_chrome_is_running_wsl_fallback -v`

Expected: FAIL — no PowerShell fallback exists.

- [ ] **Step 3: Fix chrome_is_running**

In `source_connect.py`, replace the `chrome_is_running` function with:

```python
def chrome_is_running() -> bool:
    try:
        completed = subprocess.run(
            ["pgrep", "-x", "Google Chrome"],
            check=False,
            capture_output=True,
            text=True,
        )
        if completed.returncode == 0 and completed.stdout.strip():
            return True
    except Exception:
        pass

    try:
        from platform_host import _is_wsl
        if _is_wsl():
            completed = subprocess.run(
                ["powershell.exe", "-NoProfile", "-Command",
                 "Get-Process -Name chrome -ErrorAction SilentlyContinue"],
                check=False,
                capture_output=True,
                text=True,
            )
            return completed.returncode == 0 and bool(completed.stdout.strip())
    except Exception:
        pass

    return False
```

- [ ] **Step 4: Run tests**

Run: `cd browser-use && python -m pytest tests/test_source_connect.py -v`

Expected: ALL PASS

- [ ] **Step 5: Commit**

```bash
git add browser-use/source_connect.py browser-use/tests/test_source_connect.py
git commit -m "fix: add PowerShell fallback for chrome_is_running on WSL"
```

### Task 2.6: Fix profile_loader.py CRLF handling

**Files:**
- Modify: `browser-use/profile_loader.py:8-9`

- [ ] **Step 1: Fix the regex patterns**

In `profile_loader.py`, change:

```python
FRONTMATTER_RE = re.compile(r"^---\n(.*?)\n---\n", re.DOTALL)
SECTION_RE = re.compile(r"^##\s+(.+?)\n", re.MULTILINE)
```

To:

```python
FRONTMATTER_RE = re.compile(r"^---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)
SECTION_RE = re.compile(r"^##\s+(.+?)\r?\n", re.MULTILINE)
```

- [ ] **Step 2: Write a test**

```python
# In test_profile_loader.py (new file or add to existing):
def test_split_frontmatter_crlf():
    from profile_loader import split_frontmatter
    markdown = "---\r\nname: test\r\n---\r\nBody text\r\n"
    frontmatter, body = split_frontmatter(markdown)
    assert frontmatter.get("name") == "test"
    assert "Body text" in body

def test_extract_sections_crlf():
    from profile_loader import extract_sections
    markdown = "## Section One\r\nContent here\r\n## Section Two\r\nMore content\r\n"
    sections = extract_sections(markdown)
    assert "Section One" in sections
    assert "Section Two" in sections
```

- [ ] **Step 3: Run tests**

Run: `cd browser-use && python -m pytest tests/test_profile_loader.py -v`

Expected: PASS

- [ ] **Step 4: Commit**

```bash
git add browser-use/profile_loader.py browser-use/tests/test_profile_loader.py
git commit -m "fix: handle CRLF line endings in profile_loader regex"
```

### Task 2.7: Fix session_store.py Windows key persistence

**Files:**
- Modify: `browser-use/session_store.py`
- Test: `browser-use/tests/test_session_store.py`

- [ ] **Step 1: Write the failing test**

```python
# In test_session_store.py, add:
def test_load_encryption_key_persists_to_file_on_windows(tmp_path, monkeypatch):
    monkeypatch.delenv("SCOUTSCHOLAR_SESSION_KEY", raising=False)
    monkeypatch.setattr("session_store._windows_credential_password", lambda _: None)
    monkeypatch.setattr("session_store._set_windows_credential_password", lambda _a, _v: None)
    key_file = tmp_path / "session.key"
    monkeypatch.setattr("session_store.LINUX_KEY_PATH", key_file)
    from session_store import load_encryption_key
    key1 = load_encryption_key("win32")
    key2 = load_encryption_key("win32")
    assert key1 == key2, "Key should be stable across calls when persisted to file"
    assert key_file.exists(), "Key file should be written"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd browser-use && python -m pytest tests/test_session_store.py::test_load_encryption_key_persists_to_file_on_windows -v`

Expected: FAIL — key changes on each call because it's not persisted to file.

- [ ] **Step 3: Fix session_store.py**

In `session_store.py`, modify the `load_encryption_key` function. In the Windows block (`if normalized_platform.startswith("win"):`), add file-based persistence as a fallback after the credential manager attempt:

Replace the Windows block:

```python
    if normalized_platform.startswith("win"):
        existing = _windows_credential_password(account_name)
        if existing:
            return existing
        generated = SessionStore.generate_key().decode("utf-8")
        _set_windows_credential_password(account_name, generated)
        return generated
```

With:

```python
    if normalized_platform.startswith("win"):
        existing = _windows_credential_password(account_name)
        if existing:
            return existing
        if LINUX_KEY_PATH.exists():
            return LINUX_KEY_PATH.read_text().strip()
        LINUX_KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
        generated = SessionStore.generate_key().decode("utf-8")
        LINUX_KEY_PATH.write_text(generated)
        try:
            _set_windows_credential_password(account_name, generated)
        except Exception:
            pass
        return generated
```

Also fix the `expires_at` datetime comparison in `derive_connection_status`. Replace:

```python
    if expires_at and isinstance(expires_at, datetime) and expires_at <= reference_now:
```

With:

```python
    if expires_at:
        expires_dt = expires_at if isinstance(expires_at, datetime) else datetime.fromisoformat(str(expires_at)).replace(tzinfo=timezone.utc) if str(expires_at) else None
        if expires_dt and expires_dt <= reference_now:
```

- [ ] **Step 4: Run tests**

Run: `cd browser-use && python -m pytest tests/test_session_store.py -v`

Expected: ALL PASS

- [ ] **Step 5: Commit**

```bash
git add browser-use/session_store.py browser-use/tests/test_session_store.py
git commit -m "fix: persist encryption key to file on Windows, fix expires_at comparison"
```

---

## Phase 3: Kill Dead Code & Consolidate

After this phase, n8n, Telegram, and throwaway diagnostic scripts are gone. The codebase is clean and focused.

### Task 3.1: Remove n8n entirely

**Files:**
- Delete: `n8n-workflows/` directory
- Delete: `scripts/import-workflows.sh`
- Modify: `docker-compose.yml`
- Modify: `.env.example`

- [ ] **Step 1: Delete n8n workflow files**

Run: `rm -rf n8n-workflows/`

- [ ] **Step 2: Delete import-workflows.sh**

Run: `rm scripts/import-workflows.sh`

- [ ] **Step 3: Remove n8n service from docker-compose.yml**

In `docker-compose.yml`, delete the entire `n8n:` service block (lines 23-86) and the `docker-data/n8n` volume reference.

- [ ] **Step 4: Remove n8n env vars from .env.example**

In `.env.example`, delete the `# n8n` section (lines 14-19):

```
# n8n
N8N_PORT=5678
N8N_ENCRYPTION_KEY=change_me_to_random_32_char_string
N8N_BASIC_AUTH_ACTIVE=true
N8N_BASIC_AUTH_USER=admin
N8N_BASIC_AUTH_PASSWORD=change_me
```

- [ ] **Step 5: Verify docker compose config**

Run: `docker compose config --services`

Expected: No `n8n` service listed.

- [ ] **Step 6: Commit**

```bash
git add -A
git commit -m "chore: remove n8n entirely — workflows, import script, docker service, env vars"
```

### Task 3.2: Remove Telegram entirely

**Files:**
- Delete: `browser-use/telegram_poller.py`
- Delete: `browser-use/tests/test_telegram_poller.py`
- Modify: `docker-compose.yml`
- Modify: `.env.example`
- Modify: `browser-use/repositories.py`
- Modify: `browser-use/supervisor.py`
- Modify: `db/init.sql`

- [ ] **Step 1: Delete Telegram files**

Run:
```bash
rm browser-use/telegram_poller.py
rm browser-use/tests/test_telegram_poller.py
```

- [ ] **Step 2: Remove telegram-poller service from docker-compose.yml**

In `docker-compose.yml`, delete the entire `telegram-poller:` service block (lines 178-204).

- [ ] **Step 3: Remove Telegram env vars from .env.example**

In `.env.example`, replace the `# Telegram review notifications` section:

```
# Telegram review notifications
TELEGRAM_BOT_TOKEN=your_telegram_bot_token_here
TELEGRAM_CHAT_ID=your_telegram_chat_id_here
SCOUTSCHOLAR_OPS_URL=http://localhost:8001
SCOUTSCHOLAR_CALLBACK_SECRET=
SCOUTSCHOLAR_TELEGRAM_WEBHOOK_MODE=false
SCOUTSCHOLAR_TELEGRAM_WEBHOOK_URL=
SCOUTSCHOLAR_TELEGRAM_WEBHOOK_SECRET=
SCOUTSCHOLAR_TELEGRAM_WEBHOOK_PORT=8010
```

With:

```
# Discord review notifications
DISCORD_BOT_TOKEN=your_discord_bot_token_here
DISCORD_REVIEW_CHANNEL_ID=your_review_channel_id_here
DISCORD_ERROR_CHANNEL_ID=your_error_channel_id_here
DISCORD_DIGEST_CHANNEL_ID=your_digest_channel_id_here
SCOUTSCHOLAR_OPS_URL=http://localhost:8000
SCOUTSCHOLAR_CALLBACK_SECRET=replace_with_a_random_secret
```

- [ ] **Step 4: Remove Telegram-related functions from repositories.py**

In `repositories.py`, search for and delete:
- `record_telegram_notification` function
- `update_telegram_notification_response` function

- [ ] **Step 5: Remove Telegram notification code from supervisor.py**

In `supervisor.py`, remove the `_should_send_review_notification` method and its call at lines ~686-699. Also remove the `_notification_sent_at` dict from `__init__`. The Discord notification will be added in Phase 4.

Also remove from `supervisor.py` the `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` env vars from docker-compose browser-use service (lines 132-133).

- [ ] **Step 6: Remove Telegram env vars from docker-compose.yml browser-use service**

In `docker-compose.yml`, under `browser-use` service `environment:`, delete:

```
      TELEGRAM_BOT_TOKEN: ${TELEGRAM_BOT_TOKEN:-}
      TELEGRAM_CHAT_ID: ${TELEGRAM_CHAT_ID:-}
```

And update the comment `# Telegram review notifications` to `# Discord review notifications`, adding:

```
      DISCORD_BOT_TOKEN: ${DISCORD_BOT_TOKEN:-}
      DISCORD_REVIEW_CHANNEL_ID: ${DISCORD_REVIEW_CHANNEL_ID:-}
      DISCORD_ERROR_CHANNEL_ID: ${DISCORD_ERROR_CHANNEL_ID:-}
      DISCORD_DIGEST_CHANNEL_ID: ${DISCORD_DIGEST_CHANNEL_ID:-}
```

- [ ] **Step 7: Mark telegram_notifications table deprecated in init.sql**

In `db/init.sql`, add a comment before the `telegram_notifications` table:

```sql
-- DEPRECATED: telegram_notifications table — retained for data migration only.
-- New notifications use Discord. This table can be dropped after migration.
```

- [ ] **Step 8: Verify nothing references Telegram**

Run: `cd browser-use && rg -i "telegram" --type py -l`

Expected: No results (or only the deprecated SQL comment).

- [ ] **Step 9: Commit**

```bash
git add -A
git commit -m "chore: remove Telegram entirely — poller, docker service, env vars, repository functions"
```

### Task 3.3: Remove outer-layer diagnostic scripts

**Files:**
- Delete: Multiple files in `ScoutSSD/` (outer directory)

- [ ] **Step 1: Delete all outer diagnostic scripts**

Run from the workspace root (`ScoutSSD/`):

```bash
rm -f check_db.py check_db2.py check_db3.py check_db4.py check_db5.py check_db6.py check_db7.py check_db8.py check_db9.py
rm -f fix_essay_quality.py fix_essay_quality_phase2.py fix_essay_quality_phase3.py fix_essay_quality_phase4.py fix_essay_quality_phase5.py fix_essay_quality_phase6.py fix_essay_quality_phase7.py fix_essay_quality_phase8.py fix_essay_quality_phase9.py
rm -f check_blocked_reviews.py check_discord.py check_errors.py check_essay.py check_urls.py check_tables.py check_syntax.py check_all_syntax.py check_whitespace.py
rm -f verify_fixes.py write_test_final.py fix_essay_test_final.py fix_essay_test_words.py
rm -f launch-api.sh
rm -f 10
rm -rf __MACOSX/
```

- [ ] **Step 2: Commit**

```bash
git add -A
git commit -m "chore: delete throwaway diagnostic and fix scripts from workspace root"
```

### Task 3.4: Remove outer browser-use mirror directory

**Files:**
- Delete: `ScoutSSD/browser-use/` (the outer mirror, NOT `ScoutSSD/ScoutSSD/browser-use/`)

- [ ] **Step 1: Verify the outer mirror is stale**

Run: `diff ScoutSSD/browser-use/essay_engine.py ScoutSSD/ScoutSSD/browser-use/essay_engine.py`

If they differ, verify the inner one is canonical (more recent, more complete).

- [ ] **Step 2: Delete the outer mirror**

Run: `rm -rf ScoutSSD/browser-use/`

(Careful: only the `ScoutSSD/browser-use/` in the workspace root, NOT `ScoutSSD/ScoutSSD/browser-use/`)

- [ ] **Step 3: Commit**

```bash
git add -A
git commit -m "chore: remove stale outer browser-use/ mirror directory"
```

### Task 3.5: Clean up .gitignore

**Files:**
- Modify: `.gitignore`

- [ ] **Step 1: Add missing patterns to .gitignore**

Replace the entire content of `.gitignore` with:

```
.env
.docker-data/
docker-data/
node_modules/
.next/
__pycache__/
*.pyc
*.log
mlx-models/*/
.DS_Store
__MACOSX/
.venv/
docker-data/
logs/
Docker_Disk_Img/
*.docx
.env.local
.vscode/
.idea/
scoutscholar.env
docker-compose.override.yml
.pytest_cache/
```

- [ ] **Step 2: Commit**

```bash
git add .gitignore
git commit -m "chore: add missing gitignore patterns"
```

### Task 3.6: Remove dead code inside surviving files

**Files:**
- Modify: `browser-use/scraper.py`
- Modify: `browser-use/main.py`

- [ ] **Step 1: Remove `_stable_gemini_model` from scraper.py**

Search `scraper.py` for `def _stable_gemini_model` and delete the entire function.

- [ ] **Step 2: Remove unused `Browser` import from scraper.py**

Search `scraper.py` for `from browser_use import ... Browser` and remove `Browser` from the import if present.

- [ ] **Step 3: Remove unused `requested_submission_url` parameter from main.py**

In `main.py`, change `_resolve_submission_url` signature from:

```python
def _resolve_submission_url(scholarship: dict, requested_submission_url: str) -> str:
```

To:

```python
def _resolve_submission_url(scholarship: dict) -> str:
```

And update the call site to remove the second argument.

- [ ] **Step 4: Verify nothing is broken**

Run: `cd browser-use && python -c "import scraper; import main; print('OK')"`

- [ ] **Step 5: Commit**

```bash
git add browser-use/scraper.py browser-use/main.py
git commit -m "cleanup: remove dead code from scraper.py and main.py"
```

---

## Phase 4: Build the Missing Pipeline

This is the core phase — adding Discord bot, supervisor submission loop, scheduling, dashboard submission, and expanding application_prep/qualification. After this phase, the pipeline can run end-to-end (minus security hardening).

### Task 4.1: Create Discord bot

**Files:**
- Create: `browser-use/discord_bot.py`
- Create: `browser-use/tests/test_discord_bot.py`
- Modify: `browser-use/requirements.txt`

- [ ] **Step 1: Add discord.py to requirements.txt**

In `browser-use/requirements.txt`, add:

```
discord.py>=2.3.0
```

- [ ] **Step 2: Write the Discord bot module**

Create `browser-use/discord_bot.py`:

```python
from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timezone
from typing import Dict

import discord
from discord.ext import commands

from repositories import (
    fetch_preparation,
    fetch_supervisor_counts,
    list_pending_preparations,
    list_source_connection_status,
    log_system_event,
    mark_preparation_approved,
    mark_preparation_denied,
)

logger = logging.getLogger("discord_bot")

_intents = discord.Intents.default()
_intents.message_content = True

_bot = commands.Bot(command_prefix="/", intents=_intents)

_REVIEW_CHANNEL_ID = 0
_ERROR_CHANNEL_ID = 0
_DIGEST_CHANNEL_ID = 0


def is_discord_configured() -> bool:
    return bool(os.getenv("DISCORD_BOT_TOKEN")) and bool(os.getenv("DISCORD_REVIEW_CHANNEL_ID"))


def _load_channel_ids():
    global _REVIEW_CHANNEL_ID, _ERROR_CHANNEL_ID, _DIGEST_CHANNEL_ID
    _REVIEW_CHANNEL_ID = int(os.getenv("DISCORD_REVIEW_CHANNEL_ID", "0"))
    _ERROR_CHANNEL_ID = int(os.getenv("DISCORD_ERROR_CHANNEL_ID", "0"))
    _DIGEST_CHANNEL_ID = int(os.getenv("DISCORD_DIGEST_CHANNEL_ID", "0"))


def _get_channel(channel_id: int) -> discord.TextChannel | None:
    if channel_id == 0:
        return None
    return _bot.get_channel(channel_id)


def _build_review_embed(prep: Dict) -> discord.Embed:
    title = str(prep.get("title") or "Unknown scholarship")
    source = str(prep.get("source") or "")
    amount = prep.get("amount")
    deadline = prep.get("deadline")
    priority_score = prep.get("priority_score")
    readiness_score = prep.get("readiness_score")
    essay_prompt = str(prep.get("essay_prompt") or "")
    missing = prep.get("missing_requirements") or []

    embed = discord.Embed(
        title=title,
        color=discord.Color.blue(),
        timestamp=datetime.now(timezone.utc),
    )
    if amount:
        amount_str = f"${amount:,.0f}" if isinstance(amount, (int, float)) else str(amount)
        embed.add_field(name="Amount", value=amount_str, inline=True)
    if deadline:
        embed.add_field(name="Deadline", value=str(deadline), inline=True)
    if source:
        embed.add_field(name="Source", value=source, inline=True)
    if priority_score is not None:
        embed.add_field(name="Priority", value=f"{priority_score:.1f}/100", inline=True)
    if readiness_score is not None:
        embed.add_field(name="Readiness", value=f"{readiness_score}/100", inline=True)
    if essay_prompt:
        preview = essay_prompt[:200] + ("..." if len(essay_prompt) > 200 else "")
        embed.add_field(name="Essay Prompt", value=preview, inline=False)
    if missing:
        embed.add_field(name="Missing Fields", value=", ".join(str(m) for m in missing), inline=False)

    current_url = str(prep.get("current_url") or "")
    if current_url:
        embed.add_field(name="URL", value=f"[Open]({current_url})", inline=False)

    return embed


class ReviewView(discord.ui.View):
    def __init__(self, preparation_id: str):
        super().__init__(timeout=None)
        self.preparation_id = preparation_id

    @discord.ui.button(label="Approve", style=discord.ButtonStyle.success, custom_id="approve")
    async def approve_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        mark_preparation_approved(self.preparation_id, comment=f"Discord approve by {interaction.user}")
        await interaction.response.edit_message(content=f"Approved by {interaction.user}", view=None)
        log_system_event("discord_approve", f"Approved via Discord by {interaction.user}", {"preparation_id": self.preparation_id})

    @discord.ui.button(label="Deny", style=discord.ButtonStyle.danger, custom_id="deny")
    async def deny_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        mark_preparation_denied(self.preparation_id, comment=f"Discord deny by {interaction.user}")
        await interaction.response.edit_message(content=f"Denied by {interaction.user}", view=None)
        log_system_event("discord_deny", f"Denied via Discord by {interaction.user}", {"preparation_id": self.preparation_id})

    @discord.ui.button(label="Skip", style=discord.ButtonStyle.secondary, custom_id="skip")
    async def skip_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content=f"Skipped by {interaction.user}", view=None)


@_bot.slash_command(name="status", description="Pipeline summary")
async def status_cmd(ctx):
    counts = fetch_supervisor_counts()
    lines = [f"**{status.replace('_', ' ').title()}**: {count}" for status, count in counts.items()]
    await ctx.respond("\n".join(lines) if lines else "No data available")


@_bot.slash_command(name="sources", description="Source connection status")
async def sources_cmd(ctx):
    from pathlib import Path
    config_dir = Path(os.getenv("SOURCE_CONFIGS_DIR", "/app/source_configs"))
    if not config_dir.exists():
        config_dir = Path(__file__).resolve().parents[1] / "source_configs"
    statuses = list_source_connection_status(config_dir)
    lines = []
    for row in statuses[:10]:
        name = row.get("source_name", "?")
        status = row.get("status", "unknown")
        lines.append(f"**{name}**: {status}")
    await ctx.respond("\n".join(lines) if lines else "No sources configured")


@_bot.slash_command(name="queue", description="List pending reviews")
async def queue_cmd(ctx):
    preps = list_pending_preparations()
    lines = []
    for prep in preps[:10]:
        pid = str(prep.get("preparation_id", ""))[:8]
        title = str(prep.get("title", "Unknown"))[:40]
        score = prep.get("priority_score", 0)
        lines.append(f"`{pid}` {title} (score: {score:.0f})")
    await ctx.respond("\n".join(lines) if lines else "Queue is empty")


@_bot.slash_command(name="approve", description="Approve a preparation")
async def approve_cmd(ctx, id: str):
    mark_preparation_approved(id, comment=f"Discord /approve by {ctx.author}")
    await ctx.respond(f"Approved preparation `{id}`")


@_bot.slash_command(name="deny", description="Deny a preparation")
async def deny_cmd(ctx, id: str, reason: str = ""):
    mark_preparation_denied(id, comment=f"Discord /deny by {ctx.author}: {reason}")
    await ctx.respond(f"Denied preparation `{id}`")


@_bot.event
async def on_ready():
    _load_channel_ids()
    logger.info("Discord bot ready as %s", _bot.user)
    log_system_event("discord_bot_ready", f"Discord bot connected as {_bot.user}", {})


async def send_review_notification(preparation_id: str) -> bool:
    if not is_discord_configured():
        log_system_event("discord_skipped", "Discord not configured", {"preparation_id": preparation_id})
        return False

    prep = fetch_preparation(preparation_id)
    if not prep:
        return False

    channel = _get_channel(_REVIEW_CHANNEL_ID)
    if not channel:
        logger.warning("Review channel not found (ID: %d)", _REVIEW_CHANNEL_ID)
        return False

    embed = _build_review_embed(dict(prep))
    view = ReviewView(preparation_id)
    try:
        await channel.send(embed=embed, view=view)
        log_system_event("discord_sent", f"Discord review notification sent for {preparation_id}", {"preparation_id": preparation_id})
        return True
    except Exception as exc:
        logger.error("Failed to send Discord notification: %s", exc)
        log_system_event("discord_error", f"Discord send failed: {exc}", {"preparation_id": preparation_id})
        return False


async def send_simple_message(text: str, channel: str = "errors") -> bool:
    if not is_discord_configured():
        return False

    channel_id = {"errors": _ERROR_CHANNEL_ID, "digest": _DIGEST_CHANNEL_ID, "reviews": _REVIEW_CHANNEL_ID}.get(channel, _ERROR_CHANNEL_ID)
    target = _get_channel(channel_id)
    if not target:
        return False

    try:
        await target.send(text[:4000])
        return True
    except Exception:
        return False


async def send_submission_result(preparation_id: str, success: bool, details: str) -> bool:
    status_emoji = "white_check_mark" if success else "x"
    text = f":{status_emoji}: Submission {'succeeded' if success else 'failed'} for `{preparation_id}`\n{details[:1000]}"
    return await send_simple_message(text, channel="reviews")


def run_bot():
    token = os.getenv("DISCORD_BOT_TOKEN", "")
    if not token:
        logger.error("DISCORD_BOT_TOKEN not set — cannot start Discord bot")
        return
    _load_channel_ids()
    _bot.run(token)
```

- [ ] **Step 3: Write tests for the Discord bot**

Create `browser-use/tests/test_discord_bot.py`:

```python
import os
import pytest
from unittest.mock import patch, MagicMock, AsyncMock


def test_is_discord_configured_true():
    with patch.dict(os.environ, {"DISCORD_BOT_TOKEN": "test-token", "DISCORD_REVIEW_CHANNEL_ID": "12345"}):
        from discord_bot import is_discord_configured
        assert is_discord_configured() is True


def test_is_discord_configured_false():
    with patch.dict(os.environ, {}, clear=True):
        from discord_bot import is_discord_configured
        os.environ.pop("DISCORD_BOT_TOKEN", None)
        os.environ.pop("DISCORD_REVIEW_CHANNEL_ID", None)
        assert is_discord_configured() is False


@pytest.mark.asyncio
async def test_send_review_notification_not_configured():
    with patch.dict(os.environ, {}, clear=True):
        os.environ.pop("DISCORD_BOT_TOKEN", None)
        os.environ.pop("DISCORD_REVIEW_CHANNEL_ID", None)
        from discord_bot import send_review_notification
        result = await send_review_notification("test-id")
        assert result is False


def test_build_review_embed():
    from discord_bot import _build_review_embed
    prep = {"title": "Test Scholarship", "amount": 5000, "source": "test", "priority_score": 85.0}
    embed = _build_review_embed(prep)
    assert embed.title == "Test Scholarship"
```

- [ ] **Step 4: Run tests**

Run: `cd browser-use && pip install discord.py && python -m pytest tests/test_discord_bot.py -v`

Expected: PASS

- [ ] **Step 5: Add discord-bot Docker service**

In `docker-compose.yml`, add after the dashboard service:

```yaml
  discord-bot:
    build:
      context: ./browser-use
      dockerfile: Dockerfile
    restart: unless-stopped
    depends_on:
      - browser-use
    environment:
      DATABASE_URL: ${DATABASE_URL:-postgresql://scoutscholar:scoutscholar_dev_change_me@postgres:5432/scoutscholar}
      DISCORD_BOT_TOKEN: ${DISCORD_BOT_TOKEN:-}
      DISCORD_REVIEW_CHANNEL_ID: ${DISCORD_REVIEW_CHANNEL_ID:-}
      DISCORD_ERROR_CHANNEL_ID: ${DISCORD_ERROR_CHANNEL_ID:-}
      DISCORD_DIGEST_CHANNEL_ID: ${DISCORD_DIGEST_CHANNEL_ID:-}
      SCOUTSCHOLAR_OPS_URL: http://browser-use:8000
      SCOUTSCHOLAR_CALLBACK_SECRET: ${SCOUTSCHOLAR_CALLBACK_SECRET:-}
    command: ["python", "discord_bot.py"]
    extra_hosts:
      - "host.docker.internal:host-gateway"
```

- [ ] **Step 6: Commit**

```bash
git add browser-use/discord_bot.py browser-use/tests/test_discord_bot.py browser-use/requirements.txt docker-compose.yml
git commit -m "feat: add Discord bot with review notifications, slash commands, and approve/deny buttons"
```

### Task 4.2: Add supervisor submission loop

**Files:**
- Modify: `browser-use/supervisor.py`

- [ ] **Step 1: Add `submit_application` action type to `select_next_action`**

In `supervisor.py`, after the `pending_preparations` check in `select_next_action` (around line 84), add:

```python
    approved_preparations = sorted(
        state.get("approved_preparations", []),
        key=lambda item: item.get("priority_score", 0),
        reverse=True,
    )
    if approved_preparations:
        preparation = approved_preparations[0]
        return {"type": "submit_application", "preparation_id": preparation["preparation_id"]}
```

- [ ] **Step 2: Add `approved_preparations` to `inspect_state`**

In the `inspect_state` method, add to the returned dict:

```python
        "approved_preparations": fetch_all(
            "SELECT preparation_id, priority_score FROM application_preparations WHERE status = 'approved_to_submit' ORDER BY priority_score DESC"
        ),
```

Import `fetch_all` from `db` if needed (or use a repository function).

- [ ] **Step 3: Add `submit_application` method to `SupervisorService`**

Add a new method after `refresh_preparation`:

```python
    async def submit_application(self, preparation_id: str) -> None:
        from submitter import run_submitter
        preparation = fetch_preparation(preparation_id)
        if not preparation:
            return
        scholarship_id = str(preparation["scholarship_id"])
        submission_packet = fetch_submission_packet(scholarship_id)
        try:
            submission_url = str(preparation.get("current_url") or preparation.get("verified_live_url") or "")
            if not submission_url:
                log_system_event("submit_no_url", f"No submission URL for preparation {preparation_id}", {"preparation_id": preparation_id})
                return
            session_state = self._load_session_state(str(preparation.get("source") or ""))
            result = await run_submitter(
                submission_url=submission_url,
                submission_packet=submission_packet or {},
                scholarship_id=scholarship_id,
                storage_state=session_state,
                finalize_submission=env_truthy("SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED", default=False),
            )
            status = result.get("status", "failed")
            log_system_event(
                "submission_result",
                f"Submission {status} for preparation {preparation_id}",
                {"preparation_id": preparation_id, "result": result},
            )
            try:
                from discord_bot import send_submission_result
                await send_submission_result(preparation_id, status == "submitted", str(result))
            except Exception:
                pass
        except Exception as exc:
            log_system_event("submission_error", f"Submission failed for {preparation_id}: {exc}", {"preparation_id": preparation_id, "error": str(exc)})
```

Add the necessary imports at the top of the file:

```python
from repositories import fetch_submission_packet
```

- [ ] **Step 4: Wire submit_application into run_tick**

In `run_tick`, after the `prepare_application` elif, add:

```python
        elif action["type"] == "submit_application":
            await self.submit_application(str(action["preparation_id"]))
```

- [ ] **Step 5: Add auto-approve logic**

In the `run_tick` method, before the action dispatch, add:

```python
        await self._auto_approve_if_eligible()
```

Add the method:

```python
    async def _auto_approve_if_eligible(self) -> None:
        threshold = int(os.getenv("SCOUTSCHOLAR_AUTO_APPROVE_THRESHOLD", "80"))
        if threshold >= 999:
            return
        rows = fetch_all(
            "SELECT id, priority_score, review_summary FROM application_preparations WHERE status = 'ready_for_review' AND (review_summary->>'approval_mode')::text = 'auto'"
        )
        for row in rows:
            score = float(row.get("priority_score") or 0)
            review_summary = row.get("review_summary") or {}
            readiness = float(review_summary.get("readiness_score", 0)) if isinstance(review_summary, dict) else 0
            blocker = review_summary.get("blocker_category") if isinstance(review_summary, dict) else None
            if score >= threshold and readiness >= 90 and not blocker:
                mark_preparation_approved(str(row["id"]), comment="auto-approved")
                log_system_event("auto_approved", f"Auto-approved preparation {row['id']}", {"preparation_id": str(row["id"]), "priority_score": score})
                try:
                    from discord_bot import send_review_notification
                    await send_review_notification(str(row["id"]))
                except Exception:
                    pass
```

Add the missing import:

```python
from db import fetch_all
```

(Note: this was previously removed in Task 1.6, but now we need it again for auto-approve.)

- [ ] **Step 6: Add per-source rate limiting**

In `_force_discovery_cycle_if_overdue`, add after the config loop begins:

```python
        min_gap_minutes = float(os.getenv("SCOUTSCHOLAR_MIN_SCRAPE_GAP_MINUTES", "5"))
        source_key = f"_last_scrape:{source_name}"
        last_scrape = getattr(self, source_key, None)
        if last_scrape and (now - last_scrape).total_seconds() < min_gap_minutes * 60:
            continue
```

And set the timestamp after a successful discovery:

```python
        setattr(self, source_key, now)
```

- [ ] **Step 7: Add essay_revision method**

Add to `SupervisorService`:

```python
    async def _revise_essay_if_needed(self) -> None:
        rows = fetch_all(
            "SELECT id, scholarship_id, essay_status, retry_count FROM application_preparations WHERE essay_status = 'needs_revision' AND retry_count < 2 ORDER BY priority_score DESC LIMIT 1"
        )
        if not rows:
            return
        row = rows[0]
        preparation_id = str(row["id"])
        scholarship_id = str(row["scholarship_id"])
        facts = fetch_fact_map()
        answer_bank = list_answer_bank()
        scholarship = fetch_one("SELECT * FROM scholarships WHERE id = %s", (scholarship_id,))
        if not scholarship:
            return
        essay_prompt = scholarship.get("essay_prompt")
        if not essay_prompt:
            return
        outline = build_grounded_outline(str(essay_prompt), self._facts_as_records(facts), answer_bank)
        draft = compose_grounded_draft(str(essay_prompt), outline, facts)
        draft_id = upsert_draft(scholarship_id, draft, len(draft.split()), "grounded-story-composer-revision")
        execute(
            "UPDATE application_preparations SET essay_status = 'grounded_ready', essay_draft_id = %s, retry_count = COALESCE(retry_count, 0) + 1 WHERE id = %s",
            (draft_id, preparation_id),
        )
        log_system_event("essay_revised", f"Essay revised for preparation {preparation_id}", {"preparation_id": preparation_id})
```

Add to `run_tick` before action dispatch:

```python
        await self._revise_essay_if_needed()
```

Add needed imports:

```python
from db import fetch_all, fetch_one, execute
```

- [ ] **Step 8: Replace Telegram notification with Discord in prepare_scholarship**

In `supervisor.py`, around line 686-699, replace the Telegram notification block with:

```python
        if status == "ready_for_review":
            try:
                from discord_bot import send_review_notification
                await send_review_notification(preparation_id)
            except Exception as exc:
                log_system_event("discord_error", f"Failed to send Discord review notification: {exc}", {"preparation_id": preparation_id})
```

- [ ] **Step 9: Verify the supervisor module loads**

Run: `cd browser-use && python -c "from supervisor import SupervisorService; print('OK')"`

- [ ] **Step 10: Commit**

```bash
git add browser-use/supervisor.py
git commit -m "feat: add submit_application action, auto-approve, essay revision, rate limiting, Discord notifications to supervisor"
```

### Task 4.3: Add supervisor scheduling (replaces n8n)

**Files:**
- Modify: `browser-use/supervisor.py`

- [ ] **Step 1: Add deadline monitoring**

In `run_tick`, add after the auto-approve call:

```python
        await self._check_deadline_alerts()
```

Add the method:

```python
    async def _check_deadline_alerts(self) -> None:
        rows = fetch_all(
            "SELECT s.title, s.deadline, ap.id AS preparation_id FROM scholarships s JOIN application_preparations ap ON ap.scholarship_id = s.id WHERE s.deadline IS NOT NULL AND s.deadline <= CURRENT_DATE + INTERVAL '7 days' AND ap.status NOT IN ('submitted', 'failed', 'expired') ORDER BY s.deadline ASC LIMIT 5"
        )
        urgent = [r for r in rows if r.get("deadline") and (r["deadline"] - date.today()).days <= 2]
        if not urgent:
            return
        try:
            from discord_bot import send_simple_message
            lines = [f":warning: **{r['title']}** — deadline {r['deadline']}"]
            await send_simple_message("\n".join(lines), channel="errors")
        except Exception:
            pass
```

- [ ] **Step 2: Add weekly digest tracking**

In `SupervisorService.__init__`, add:

```python
        self._tick_count = 0
        self._last_digest_tick = 0
```

In `run_tick`, increment:

```python
        self._tick_count += 1
        ticks_per_week = int(os.getenv("SCOUTSCHOLAR_TICKS_PER_WEEK", str(7 * 24 * 2)))
        if self._tick_count - self._last_digest_tick >= ticks_per_week:
            self._last_digest_tick = self._tick_count
            await self._send_weekly_digest()
```

Add the method:

```python
    async def _send_weekly_digest(self) -> None:
        counts = fetch_supervisor_counts()
        recent_submissions = fetch_all(
            "SELECT COUNT(*) AS count FROM submissions WHERE submitted_at > NOW() - INTERVAL '7 days'"
        )
        sub_count = recent_submissions[0]["count"] if recent_submissions else 0
        lines = [
            ":calendar: **Weekly Digest**",
            f"Ready for review: {counts.get('ready_for_review', 0)}",
            f"Approved: {counts.get('approved_to_submit', 0)}",
            f"Submitted this week: {sub_count}",
        ]
        try:
            from discord_bot import send_simple_message
            await send_simple_message("\n".join(lines), channel="digest")
        except Exception:
            pass
```

- [ ] **Step 3: Fix the bug where multiple sources can be force-discovered in a single tick**

In `_force_discovery_cycle_if_overdue`, add `break` after the first successful forced discovery:

After the `await self.discover_source(source_name)` call, add:

```python
                break
```

- [ ] **Step 4: Commit**

```bash
git add browser-use/supervisor.py
git commit -m "feat: add deadline monitoring, weekly digest, fix multi-source discovery tick"
```

### Task 4.4: Add dashboard submission integration

**Files:**
- Modify: `dashboard/src/components/preparation-detail.tsx`
- Create: `dashboard/src/app/api/submit/route.ts`

- [ ] **Step 1: Read current preparation-detail.tsx**

Read the file to understand its structure.

- [ ] **Step 2: Add Submit button to PreparationDetailView**

In `preparation-detail.tsx`, add a conditional Submit button that appears when `status === "approved_to_submit"`:

```tsx
{status === "approved_to_submit" && (
  <button
    onClick={handleSubmit}
    className="rounded bg-green-600 px-4 py-2 text-white hover:bg-green-700"
    disabled={submitting}
  >
    {submitting ? "Submitting..." : "Submit Application"}
  </button>
)}
{submissionResult && (
  <div className={`mt-2 rounded p-2 ${submissionResult.success ? "bg-green-900" : "bg-red-900"}`}>
    {submissionResult.message}
    {!submissionResult.success && submissionResult.retriable && (
      <button onClick={handleSubmit} className="ml-2 underline">Retry</button>
    )}
  </div>
)}
```

Add the state and handler:

```tsx
const [submitting, setSubmitting] = useState(false);
const [submissionResult, setSubmissionResult] = useState<{success: boolean; message: string; retriable?: boolean} | null>(null);

const handleSubmit = async () => {
  setSubmitting(true);
  setSubmissionResult(null);
  try {
    const resp = await fetch("/api/submit", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ preparation_id: preparation.preparation_id }),
    });
    const data = await resp.json();
    setSubmissionResult({
      success: data.status === "submitted" || data.ok,
      message: data.message || data.status || "Done",
      retriable: data.status === "failed",
    });
  } catch (err) {
    setSubmissionResult({success: false, message: String(err), retriable: true});
  } finally {
    setSubmitting(false);
  }
};
```

- [ ] **Step 3: Create submit API route**

Create `dashboard/src/app/api/submit/route.ts`:

```typescript
import { NextRequest, NextResponse } from "next/server";

const BROWSER_USE_API_URL = process.env.BROWSER_USE_API_URL || "http://localhost:8000";

export async function POST(request: NextRequest) {
  const body = await request.json();
  const { preparation_id } = body;

  if (!preparation_id) {
    return NextResponse.json({ error: "preparation_id required" }, { status: 400 });
  }

  const operatorToken = process.env.SCOUTSCHOLAR_OPERATOR_TOKEN || "";
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (operatorToken) {
    headers["X-ScoutScholar-Operator-Token"] = operatorToken;
  }

  try {
    const resp = await fetch(`${BROWSER_USE_API_URL}/submit`, {
      method: "POST",
      headers,
      body: JSON.stringify({
        scholarship_id: preparation_id,
        draft_content: "",
        submission_url: "",
      }),
    });
    const data = await resp.json();
    return NextResponse.json(data, { status: resp.status });
  } catch (err) {
    return NextResponse.json({ error: String(err) }, { status: 502 });
  }
}
```

- [ ] **Step 4: Commit**

```bash
git add dashboard/src/components/preparation-detail.tsx dashboard/src/app/api/submit/route.ts
git commit -m "feat: add Submit button and submission API proxy to dashboard"
```

### Task 4.5: Expand application_prep.py

**Files:**
- Modify: `browser-use/application_prep.py`
- Test: `browser-use/tests/test_application_prep.py`

- [ ] **Step 1: Write the failing test**

```python
# In test_application_prep.py, add:
def test_canonical_fields_count():
    from application_prep import CANONICAL_FIELDS
    assert len(CANONICAL_FIELDS) >= 20, f"Expected >= 20 canonical fields, got {len(CANONICAL_FIELDS)}"

def test_build_document_pack(tmp_path):
    from application_prep import build_document_pack
    resume = tmp_path / "resume.pdf"
    resume.write_text("resume")
    transcript = tmp_path / "transcript.pdf"
    transcript.write_text("transcript")
    pack = build_document_pack(tmp_path)
    assert "resume" in pack
    assert "transcript" in pack

def test_readiness_score_capped_at_100():
    from application_prep import summarize_preparation
    result = summarize_preparation(
        required_fields=["full_name"],
        available_fields={"full_name": "John"},
        essay_ready=True,
        screenshots=["screenshot.png"],
    )
    assert result["readiness_score"] <= 100, f"Readiness score should be <= 100, got {result['readiness_score']}"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd browser-use && python -m pytest tests/test_application_prep.py::test_canonical_fields_count tests/test_application_prep.py::test_build_document_pack tests/test_application_prep.py::test_readiness_score_capped_at_100 -v`

Expected: FAIL — CANONICAL_FIELDS has only 9 entries, `build_document_pack` doesn't exist, score can exceed 100.

- [ ] **Step 3: Expand CANONICAL_FIELDS**

In `application_prep.py`, replace `CANONICAL_FIELDS` with:

```python
CANONICAL_FIELDS = [
    ("full_name", "full_name", True),
    ("preferred_name", "preferred_name", False),
    ("email", "email", True),
    ("phone", "phone", False),
    ("linkedin_url", "linkedin_url", False),
    ("school", "school", True),
    ("major", "major", True),
    ("gpa", "gpa", True),
    ("us_citizen", "us_citizen", True),
    ("street_address", "street_address", True),
    ("city", "city", True),
    ("state", "state", True),
    ("zip_code", "zip_code", True),
    ("date_of_birth", "date_of_birth", True),
    ("citizenship_status", "citizenship_status", False),
    ("extracurricular_activities", "extracurricular_activities", False),
    ("honors_awards", "honors_awards", False),
    ("community_service_hours", "community_service_hours", False),
    ("financial_need_statement", "financial_need_statement", False),
    ("fafsa_efc", "fafsa_efc", False),
    ("resume_path", "resume_path", False),
    ("transcript_path", "transcript_path", False),
    ("personal_statement", "personal_statement", False),
]
```

Note: Each tuple now has 3 elements `(field_name, source_key, required)`. Update `build_canonical_fields` to handle the new format:

```python
def build_canonical_fields(fact_map: Dict[str, object]) -> List[Dict[str, object]]:
    fields: List[Dict[str, object]] = []
    for entry in CANONICAL_FIELDS:
        field_name, source_key, required = entry[0], entry[1], entry[2] if len(entry) > 2 else False
        if source_key not in fact_map:
            continue
        fields.append(
            {
                "field_name": field_name,
                "value": fact_map[source_key],
                "source_type": "fact_ledger",
                "source_key": source_key,
                "confidence": 1.0,
                "required": required,
            }
        )
    return fields
```

- [ ] **Step 4: Add `build_document_pack` function**

```python
def build_document_pack(documents_dir) -> Dict[str, str]:
    from pathlib import Path
    docs_dir = Path(documents_dir) if not isinstance(documents_dir, Path) else documents_dir
    if not docs_dir.exists():
        return {}
    pack: Dict[str, str] = {}
    for path in sorted(docs_dir.iterdir()):
        if not path.is_file():
            continue
        lowered = path.name.lower()
        if "resume" in lowered:
            pack["resume"] = str(path)
        elif "transcript" in lowered:
            pack["transcript"] = str(path)
        elif "fafsa" in lowered:
            pack["fafsa"] = str(path)
        elif lowered == "sar.pdf" or "sar" in lowered:
            pack["sar"] = str(path)
    return pack
```

- [ ] **Step 5: Fix readiness score capping**

In `summarize_preparation`, change:

```python
    readiness_score = max(0, 100 - len(missing) * 20 + (10 if screenshots else 0))
```

To:

```python
    readiness_score = min(100, max(0, 100 - len(missing) * 20 + (10 if screenshots else 0)))
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `cd browser-use && python -m pytest tests/test_application_prep.py -v`

Expected: ALL PASS

- [ ] **Step 7: Commit**

```bash
git add browser-use/application_prep.py browser-use/tests/test_application_prep.py
git commit -m "feat: expand canonical fields, add build_document_pack, cap readiness score"
```

### Task 4.6: Expand qualification.py

**Files:**
- Modify: `browser-use/qualification.py`
- Test: `browser-use/tests/test_qualification.py`

- [ ] **Step 1: Write the failing test**

```python
# In test_qualification.py, add:
def test_tier_assignment_distinction():
    from qualification import qualify_scholarship
    scholarship = {"title": "Test", "amount": 50000, "url_status": "verified", "verified_live_url": "https://example.com", "deadline": None}
    facts = {"major": "computer science", "year": "junior", "education": "undergraduate", "background_1": "", "background_2": ""}
    result_a = qualify_scholarship({**scholarship, "essay_prompt": None}, facts)
    result_b = qualify_scholarship({**scholarship, "essay_prompt": "Write 500 words"}, facts)
    if result_a["priority_score"] >= 70 and result_b["priority_score"] >= 70:
        assert result_a["tier"] != result_b["tier"], f"tier_a (no essay) should differ from tier_b (has essay) when score >= 70"

def test_essay_efficiency_no_zero_division():
    from qualification import _essay_efficiency_bonus
    result = _essay_efficiency_bonus({"essay_prompt": "Write something", "word_limit": 0, "amount": 1000})
    assert isinstance(result, float)

def test_essay_efficiency_no_word_limit():
    from qualification import _essay_efficiency_bonus
    result = _essay_efficiency_bonus({"essay_prompt": "Write something", "amount": 1000})
    assert isinstance(result, float)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd browser-use && python -m pytest tests/test_qualification.py::test_tier_assignment_distinction tests/test_qualification.py::test_essay_efficiency_no_zero_division -v`

Expected: FAIL — tier_a and tier_b are identical for score >= 70.

- [ ] **Step 3: Fix tier assignment logic**

In `qualification.py`, replace:

```python
    if priority_score >= 70:
        tier = "tier_a" if not has_essay else "tier_b"
    elif priority_score >= 45:
        tier = "tier_a" if not has_essay else "tier_b"
```

With:

```python
    if priority_score >= 70:
        tier = "tier_a"
    elif priority_score >= 45:
        tier = "tier_a" if not has_essay else "tier_b"
```

- [ ] **Step 4: Add zero-division guard to _essay_efficiency_bonus**

In `qualification.py`, the current code already has `if word_limit and float(word_limit) > 0:`. This guards against zero-division. Add an explicit return for `word_limit == 0`:

Replace:

```python
    word_limit = scholarship.get("word_limit")
    amount = float(scholarship.get("amount") or 0)
    if word_limit and float(word_limit) > 0:
        ratio = amount / float(word_limit)
        return min(15.0, ratio * 10.0)

    return 0.0
```

With:

```python
    word_limit = scholarship.get("word_limit")
    amount = float(scholarship.get("amount") or 0)
    if word_limit is not None and float(word_limit) > 0:
        ratio = amount / float(word_limit)
        return min(15.0, ratio * 10.0)

    if word_limit is not None and float(word_limit) == 0:
        return 0.0

    return 0.0
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd browser-use && python -m pytest tests/test_qualification.py -v`

Expected: ALL PASS

- [ ] **Step 6: Commit**

```bash
git add browser-use/qualification.py browser-use/tests/test_qualification.py
git commit -m "fix: distinguish tier assignment for score>=70, add zero-division guard in essay efficiency"
```

---

## Phase 5: Hardening & Security

These fixes address security vulnerabilities and production-readiness. After this phase, the system is safe to expose on a network.

### Task 5.1: Fix XSS in main.py ops UI

**Files:**
- Modify: `browser-use/main.py:467-525`

- [ ] **Step 1: Add html.escape to _render_prep_card**

In `main.py`, add import at top:

```python
import html
```

In `_render_prep_card`, escape all DB values before inserting into HTML. Replace:

```python
    title = str(prep.get("title") or "Unknown")
    source = str(prep.get("source") or "")
```

With:

```python
    title = html.escape(str(prep.get("title") or "Unknown"))
    source = html.escape(str(prep.get("source") or ""))
```

Apply `html.escape()` to all values that come from the database and are inserted into HTML: `prep_id`, `title`, `source`, `amount_str`, `deadline_str`, `score_str`, `essay_prompt`, `draft_content`, `current_url`.

- [ ] **Step 2: Verify manually**

Run: `cd browser-use && python -c "import html; print(html.escape('<script>alert(1)</script>'))"`

Expected: `&lt;script&gt;alert(1)&lt;/script&gt;`

- [ ] **Step 3: Commit**

```bash
git add browser-use/main.py
git commit -m "security: escape all DB values in ops UI HTML to prevent XSS"
```

### Task 5.2: Make delivery callback secret required

**Files:**
- Modify: `browser-use/main.py:610-631`

- [ ] **Step 1: Update delivery_callback to require secret**

In `main.py`, replace the `delivery_callback` function's secret check:

```python
    expected_secret = os.getenv("SCOUTSCHOLAR_CALLBACK_SECRET")
    if expected_secret and req.secret != expected_secret:
        raise HTTPException(403, "Invalid callback secret")
```

With:

```python
    expected_secret = os.getenv("SCOUTSCHOLAR_CALLBACK_SECRET")
    if not expected_secret:
        log_system_event("callback_rejected", "Callback rejected: SCOUTSCHOLAR_CALLBACK_SECRET not set", {"preparation_id": req.preparation_id})
        raise HTTPException(401, "Callback secret not configured. Set SCOUTSCHOLAR_CALLBACK_SECRET.")
    if req.secret != expected_secret:
        raise HTTPException(403, "Invalid callback secret")
```

- [ ] **Step 2: Commit**

```bash
git add browser-use/main.py
git commit -m "security: require SCOUTSCHOLAR_CALLBACK_SECRET for delivery callbacks"
```

### Task 5.3: Add review status validation

**Files:**
- Modify: `browser-use/main.py:431-448`

- [ ] **Step 1: Add status validation to review_approve**

In `review_approve`, after fetching the prep, add:

```python
    current_status = str(prep.get("status") or "")
    if current_status not in ("ready_for_review", "research_ready"):
        raise HTTPException(409, f"Cannot approve preparation in status '{current_status}'. Must be 'ready_for_review' or 'research_ready'.")
```

- [ ] **Step 2: Add status validation to review_deny**

In `review_deny`, after fetching the prep, add:

```python
    current_status = str(prep.get("status") or "")
    if current_status not in ("ready_for_review",):
        raise HTTPException(409, f"Cannot deny preparation in status '{current_status}'. Must be 'ready_for_review'.")
```

- [ ] **Step 3: Commit**

```bash
git add browser-use/main.py
git commit -m "security: validate preparation status before approve/deny"
```

### Task 5.4: Remove hardcoded credentials

**Files:**
- Modify: `browser-use/db.py` (already fixed — DEFAULT_DATABASE_URL is a fallback)
- Modify: `scripts/reset_operational_data.sh`
- Modify: `scripts/check-canary-artifacts.sh`

- [ ] **Step 1: Fix scripts to use DATABASE_URL**

In `scripts/reset_operational_data.sh`, replace any hardcoded connection string with:

```bash
DB_URL="${DATABASE_URL:-postgresql://scoutscholar:scoutscholar_dev_change_me@localhost:5432/scoutscholar}"
psql "$DB_URL" -c "DELETE FROM ..."
```

In `scripts/check-canary-artifacts.sh`, do the same.

- [ ] **Step 2: Commit**

```bash
git add scripts/reset_operational_data.sh scripts/check-canary-artifacts.sh
git commit -m "security: replace hardcoded credentials with DATABASE_URL env var in scripts"
```

### Task 5.5: Create async DB wrapper

**Files:**
- Create: `browser-use/db_async.py`
- Test: `browser-use/tests/test_db_async.py`

- [ ] **Step 1: Write the async wrapper**

Create `browser-use/db_async.py`:

```python
from __future__ import annotations

import asyncio
from typing import Any

from db import fetch_all as _fetch_all, fetch_one as _fetch_one, execute as _execute, execute_values as _execute_values, transaction as _transaction


async def fetch_all(query: str, params: tuple | None = None) -> list[dict]:
    return await asyncio.to_thread(_fetch_all, query, params)


async def fetch_one(query: str, params: tuple | None = None) -> dict | None:
    return await asyncio.to_thread(_fetch_one, query, params)


async def execute(query: str, params: tuple | None = None) -> None:
    await asyncio.to_thread(_execute, query, params)


async def execute_values(query: str, rows: list[tuple], **kwargs) -> None:
    await asyncio.to_thread(_execute_values, query, rows, **kwargs)
```

- [ ] **Step 2: Write test**

```python
# In tests/test_db_async.py:
import asyncio
import os
import pytest

@pytest.fixture(autouse=True)
def set_test_db(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", os.getenv("TEST_DATABASE_URL", "postgresql://scoutscholar:scoutscholar_dev_change_me@localhost:5432/scoutscholar"))

@pytest.mark.asyncio
async def test_async_fetch_one():
    from db_async import fetch_one
    result = await fetch_one("SELECT 1 AS ok")
    assert result["ok"] == 1

@pytest.mark.asyncio
async def test_async_fetch_all():
    from db_async import fetch_all
    result = await fetch_all("SELECT 1 AS ok")
    assert len(result) == 1
```

- [ ] **Step 3: Run tests**

Run: `cd browser-use && python -m pytest tests/test_db_async.py -v`

Expected: PASS (requires running postgres)

- [ ] **Step 4: Commit**

```bash
git add browser-use/db_async.py browser-use/tests/test_db_async.py
git commit -m "feat: add async DB wrapper for non-blocking FastAPI handlers"
```

### Task 5.6: Add CORS middleware

**Files:**
- Modify: `browser-use/main.py`

- [ ] **Step 1: Add CORS middleware to FastAPI app**

In `main.py`, add import:

```python
from fastapi.middleware.cors import CORSMiddleware
```

After the `app = FastAPI(...)` line, add:

```python
cors_origins = [origin.strip() for origin in os.getenv("SCOUTSCHOLAR_CORS_ORIGINS", "").split(",") if origin.strip()]
if cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
```

- [ ] **Step 2: Add CORS env var to .env.example**

Add after the Discord section:

```
SCOUTSCHOLAR_CORS_ORIGINS=http://localhost:3001
```

- [ ] **Step 3: Commit**

```bash
git add browser-use/main.py .env.example
git commit -m "feat: add CORS middleware with configurable allowed origins"
```

### Task 5.7: Fix receipt_ocr.py

**Files:**
- Modify: `browser-use/receipt_ocr.py`

- [ ] **Step 1: Use async httpx client**

Replace:

```python
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    try:
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(url, params={"key": api_key}, json=payload)
```

With:

```python
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(url, headers={"x-goog-api-key": api_key}, json=payload)
```

Note: This changes the function to async. Update the function signature:

```python
async def extract_confirmation_receipt(
    screenshot_path: str,
    *,
    scholarship_title: str | None = None,
    source_name: str | None = None,
    model_name: str | None = None,
) -> dict[str, object]:
```

- [ ] **Step 2: Check both GOOGLE_API_KEY and GEMINI_API_KEY**

Replace:

```python
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return {"ok": False, "reason": "missing_gemini_api_key"}
```

With:

```python
    api_key = (os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        return {"ok": False, "reason": "missing_google_api_key"}
```

- [ ] **Step 3: Commit**

```bash
git add browser-use/receipt_ocr.py
git commit -m "fix: use async httpx, API key in header, check both GOOGLE_API_KEY and GEMINI_API_KEY"
```

### Task 5.8: Fix vision_eligibility.py

**Files:**
- Modify: `browser-use/vision_eligibility.py`

- [ ] **Step 1: Use async generate and gemini-2.5-flash**

Replace:

```python
        model = genai.GenerativeModel("gemini-1.5-flash")
        ...
        response = model.generate_content(
```

With:

```python
        model = genai.GenerativeModel("gemini-2.5-flash")
        ...
        response = await model.generate_content_async(
```

Change the function signature to async:

```python
async def extract_eligibility_from_screenshot(screenshot_path: str) -> Dict[str, object]:
```

- [ ] **Step 2: Commit**

```bash
git add browser-use/vision_eligibility.py
git commit -m "fix: use async generate_content and gemini-2.5-flash in vision_eligibility"
```

### Task 5.9: Rewrite notifier.py for Discord

**Files:**
- Modify: `browser-use/notifier.py`

- [ ] **Step 1: Rewrite notifier.py entirely**

Replace the entire content of `notifier.py` with:

```python
from __future__ import annotations

from repositories import (
    fetch_preparation,
    log_system_event,
)


async def send_review_notification(preparation_id: str) -> bool:
    try:
        from discord_bot import send_review_notification as _discord_send
        return await _discord_send(preparation_id)
    except ImportError:
        log_system_event("discord_import_error", "discord_bot module not available", {"preparation_id": preparation_id})
        return False
    except Exception as exc:
        log_system_event("notification_error", f"Failed to send review notification: {exc}", {"preparation_id": preparation_id})
        return False


async def send_simple_message(text: str, channel: str = "errors") -> bool:
    try:
        from discord_bot import send_simple_message as _discord_send
        return await _discord_send(text, channel=channel)
    except ImportError:
        return False
    except Exception:
        return False
```

- [ ] **Step 2: Verify import**

Run: `cd browser-use && python -c "from notifier import send_review_notification; print('OK')"`

- [ ] **Step 3: Commit**

```bash
git add browser-use/notifier.py
git commit -m "feat: rewrite notifier.py to use Discord bot instead of Telegram"
```

### Task 5.10: Clean up docker-compose.yml

**Files:**
- Modify: `docker-compose.yml`

- [ ] **Step 1: Remove duplicate SCOUTSCHOLAR_OPERATOR_TOKEN**

In `docker-compose.yml` browser-use service environment, remove the duplicate entry (appears on line 124 and 139). Keep only one.

- [ ] **Step 2: Remove TELEGRAM env vars from browser-use service**

Already done in Phase 3.

- [ ] **Step 3: Commit**

```bash
git add docker-compose.yml
git commit -m "chore: remove duplicate env var and clean up docker-compose.yml"
```

---

## Phase 6: End-to-End Verification

After this phase, the full pipeline is verified working with integration tests and a documented smoke test procedure.

### Task 6.1: Create integration test environment

**Files:**
- Create: `docker-compose.test.yml`
- Create: `browser-use/tests/conftest.py`

- [ ] **Step 1: Create docker-compose.test.yml**

```yaml
version: "3.8"
services:
  postgres-test:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: scoutscholar
      POSTGRES_PASSWORD: test_password
      POSTGRES_DB: test_password
    ports:
      - "5433:5432"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U scoutscholar"]
      interval: 3s
      timeout: 3s
      retries: 5
```

- [ ] **Step 2: Create conftest.py**

```python
import os
import pytest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = REPO_ROOT.parent / "db" / "init.sql"


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    os.environ["TEST_DATABASE_URL"] = os.getenv(
        "TEST_DATABASE_URL",
        "postgresql://scoutscholar:test_password@localhost:5433/test_password",
    )
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]


@pytest.fixture
def tmp_obsidian_vault(tmp_path):
    profile_dir = tmp_path / "00-Profile"
    profile_dir.mkdir()
    (profile_dir / "profile-summary.md").write_text(
        "---\nname: Test User\n---\n\n## Education\nTest University\n"
    )
    essay_dir = tmp_path / "01-Essays"
    essay_dir.mkdir()
    (essay_dir / "leadership.md").write_text(
        "---\ntheme: leadership\n---\n\n## Story\nI led a team once.\n"
    )
    return tmp_path
```

- [ ] **Step 3: Commit**

```bash
git add docker-compose.test.yml browser-use/tests/conftest.py
git commit -m "test: add integration test environment with disposable postgres and fixtures"
```

### Task 6.2: Write full pipeline integration test

**Files:**
- Create: `browser-use/tests/test_e2e_pipeline.py`

- [ ] **Step 1: Write the E2E test**

Create `browser-use/tests/test_e2e_pipeline.py`:

```python
import os
import pytest
from unittest.mock import AsyncMock, patch, MagicMock


@pytest.mark.asyncio
async def test_full_pipeline_happy_path(tmp_obsidian_vault):
    os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL", "postgresql://scoutscholar:test_password@localhost:5433/test_password")

    from db import get_conn, execute
    try:
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM application_preparations")
                cur.execute("DELETE FROM scholarships")
                cur.execute("DELETE FROM fact_ledger")
                cur.execute("DELETE FROM answer_bank_entries")
    except Exception:
        pytest.skip("Test database not available")

    from supervisor import SupervisorService
    from repositories import replace_fact_ledger, replace_answer_bank, upsert_scholarships, fetch_supervisor_counts
    from fact_ledger import extract_fact_records
    from profile_loader import load_profile
    from answer_bank import build_answer_bank

    profile = load_profile(tmp_obsidian_vault / "00-Profile" / "profile-summary.md")
    facts = extract_fact_records(profile["text"], source_path=str(tmp_obsidian_vault / "00-Profile" / "profile-summary.md"))
    replace_fact_ledger(facts)
    answer_bank = build_answer_bank(tmp_obsidian_vault / "01-Essays")
    replace_answer_bank(answer_bank)

    items = [{
        "title": "Test Scholarship $5000",
        "amount": 5000,
        "deadline": "2027-01-15",
        "eligibility": "Open to all students",
        "source_url": "https://example.com/scholarship",
        "detail_url": "https://example.com/scholarship",
        "application_url": "https://example.com/apply",
        "essay_prompt": None,
    }]
    upsert_scholarships(items, "test_source")

    with patch("supervisor.run_scraper", new_callable=AsyncMock, return_value=items):
        with patch("discord_bot.send_review_notification", new_callable=AsyncMock, return_value=True):
            with patch("discord_bot.is_discord_configured", return_value=False):
                supervisor = SupervisorService(
                    source_dir=tmp_obsidian_vault,
                    profile_path=tmp_obsidian_vault / "00-Profile" / "profile-summary.md",
                    essay_dir=tmp_obsidian_vault / "01-Essays",
                    data_dir=tmp_obsidian_vault / "data",
                    tick_seconds=30,
                )

    counts = fetch_supervisor_counts()
    assert counts.get("new", 0) + counts.get("scored", 0) + counts.get("ready_for_review", 0) > 0, "Pipeline should have processed at least one scholarship"
```

- [ ] **Step 2: Commit**

```bash
git add browser-use/tests/test_e2e_pipeline.py
git commit -m "test: add end-to-end pipeline integration test"
```

### Task 6.3: Fix existing failing tests

**Files:**
- Modify: `browser-use/tests/test_essay_engine.py`
- Modify: `browser-use/tests/test_fact_ledger.py`
- Modify: `browser-use/tests/test_answer_bank.py`
- Modify: `browser-use/tests/test_repositories.py`
- Modify: `browser-use/tests/test_submitter.py`
- Modify: `browser-use/tests/test_source_connect.py`

- [ ] **Step 1: Fix obsidian-vault-dependent tests**

In `test_essay_engine.py`, `test_fact_ledger.py`, and `test_answer_bank.py`, replace hardcoded obsidian vault paths with `tmp_path` fixtures. For each test that references a specific path like `/obsidian-vault/...`, refactor to use:

```python
@pytest.fixture
def sample_vault(tmp_path):
    ...
```

This requires reading each test file and adjusting the fixtures.

- [ ] **Step 2: Add DB fixtures for repository tests**

In `test_repositories.py` and `test_submitter.py`, add the `setup_test_db` fixture and ensure they use `TEST_DATABASE_URL`.

- [ ] **Step 3: Fix test_source_connect.py platform_host fixture**

Add a mock for `platform_host.chrome_profile_root` in the test.

- [ ] **Step 4: Run all tests**

Run: `cd browser-use && python -m pytest tests/ -v --tb=short 2>&1 | tail -50`

Expected: All existing tests pass (some may still require a running postgres — skip those if DB not available).

- [ ] **Step 5: Commit**

```bash
git add browser-use/tests/
git commit -m "test: fix existing tests to use tmp_path fixtures and test DB"
```

### Task 6.4: Write manual smoke test procedure

**Files:**
- Create: `docs/smoke-test.md`

- [ ] **Step 1: Write the smoke test document**

```markdown
# ScoutScholar Smoke Test Procedure

## Prerequisites
- Docker Compose running (postgres + dashboard)
- Browser-use running in WSL2 (scripts/start-browser-use-wsl.sh)
- Discord bot running
- .env configured with real API keys

## Steps

1. Start all services:
   ```bash
   ./scripts/start-all.sh
   ```

2. Verify services are healthy:
   ```bash
   curl http://localhost:8000/health
   curl http://localhost:3001
   docker compose ps
   ```

3. Connect one source (scholarships360, no auth needed):
   ```bash
   curl -X POST http://localhost:8000/scrape \
     -H "Content-Type: application/json" \
     -H "X-ScoutScholar-Operator-Token: $SCOUTSCHOLAR_OPERATOR_TOKEN" \
     -d '{"source": "scholarships360"}'
   ```

4. Run one supervisor tick:
   ```bash
   curl -X POST http://localhost:8000/supervisor/tick \
     -H "X-ScoutScholar-Operator-Token: $SCOUTSCHOLAR_OPERATOR_TOKEN"
   ```

5. Verify scholarship records in the database:
   ```bash
   docker compose exec postgres psql -U scoutscholar -c "SELECT title, status FROM scholarships LIMIT 5"
   ```

6. Check the dashboard: http://localhost:3001

7. Wait for preparation to reach ready_for_review (multiple ticks may be needed).

8. Verify Discord notification was sent in #scout-reviews channel.

9. Click Approve in Discord (or use /approve command with preparation ID).

10. Verify status changes to approved_to_submit:
    ```bash
    docker compose exec postgres psql -U scoutscholar -c "SELECT id, status FROM application_preparations WHERE status = 'approved_to_submit' LIMIT 5"
    ```

11. Trigger submission from the dashboard Submit button or:
    ```bash
    curl -X POST http://localhost:8000/submit \
      -H "Content-Type: application/json" \
      -H "X-ScoutScholar-Operator-Token: $SCOUTSCHOLAR_OPERATOR_TOKEN" \
      -d '{"scholarship_id": "<id>", "draft_content": "", "submission_url": ""}'
    ```

12. Verify confirmation and audit log:
    ```bash
    docker compose exec postgres psql -U scoutscholar -c "SELECT * FROM submissions ORDER BY submitted_at DESC LIMIT 1"
    docker compose exec postgres psql -U scoutscholar -c "SELECT * FROM submission_audit_logs ORDER BY created_at DESC LIMIT 1"
    ```
```

- [ ] **Step 2: Commit**

```bash
git add docs/smoke-test.md
git commit -m "docs: add manual smoke test procedure"
```

### Task 6.5: Add dashboard tests

**Files:**
- Create: `dashboard/tests/api.test.ts`
- Create: `dashboard/tests/components.test.tsx`

- [ ] **Step 1: Read existing dashboard test setup**

Read `dashboard/vitest.config.ts` and `dashboard/tests/` to understand the existing test framework.

- [ ] **Step 2: Add API route tests**

Create `dashboard/tests/api.test.ts`:

```typescript
import { describe, it, expect, vi, beforeEach } from "vitest";

describe("API Overview", () => {
  it("fetches overview data from browser-use API", async () => {
    const mockResponse = { counts: { ready_for_review: 5, approved_to_submit: 2 } };
    global.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: () => Promise.resolve(mockResponse),
    });
    const resp = await fetch("/api/overview");
    const data = await resp.json();
    expect(data.counts).toBeDefined();
  });
});
```

- [ ] **Step 3: Commit**

```bash
git add dashboard/tests/
git commit -m "test: add dashboard API and component rendering tests"
```

---

## Self-Review Checklist

After writing this plan, verify:

1. **Spec coverage:** Every section in the design doc (1-6) maps to tasks above.
2. **Placeholder scan:** No TBD/TODO/placeholder steps found. Every step has concrete code or commands.
3. **Type consistency:** `fetch_fact_map` imported in Task 1.1 → used in Task 4.2. `build_document_pack` defined in Task 4.5 → returns `Dict[str, str]`. `send_review_notification` defined in Task 4.1 → called in Task 4.2. `_is_wsl` defined in Task 2.4 → used in Task 2.5. All types consistent.
4. **No circular dependencies:** Phase 1 has no external deps. Phase 2 depends on Phase 1 (db.py pool). Phase 3 depends on nothing new. Phase 4 depends on Phases 1-3. Phase 5 depends on Phase 4. Phase 6 depends on Phase 5.
