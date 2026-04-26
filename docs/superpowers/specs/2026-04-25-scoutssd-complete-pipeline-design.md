# ScoutSSD Complete Pipeline Design

> **Goal:** Make the autonomous scholarship system fully functional end-to-end: discover scholarships, prepare applications, generate essays, notify for human approval via Discord, and submit approved applications through browser automation.

> **Architecture:** Semi-autonomous with Discord approval gate. Python supervisor orchestrates the full pipeline (discovery → qualification → preparation → essay → review → submission). Browser-use service runs natively in WSL2; postgres and dashboard run in Docker Compose. n8n and Telegram are removed entirely.

> **Tech Stack:** Python 3.11 / FastAPI / Playwright / browser-use SDK / Next.js / PostgreSQL 16 / Discord.py / Docker Compose / WSL2

---

## 1. Boot Fixes

### 1.1 Missing import: `fetch_fact_map` in supervisor.py

`fetch_fact_map` is called at lines 393, 401, and 416 of `supervisor.py` but is not in the import block (lines 22-53). This causes a `NameError` at runtime when `process_scholarships` or `refresh_preparation` runs.

**Fix:** Add `fetch_fact_map` to the `from repositories import (...)` block.

### 1.2 Missing dependency: beautifulsoup4

`scraper.py` imports `bs4` inside try/except blocks in `_extract_json_ld_items`, `_extract_scholarships360_items`, `_extract_bold_items`, and `_playwright_scrape`. Without `bs4` installed, all HTML parsing silently returns `[]`. The AI cascade fallback is dramatically slower and lower quality.

**Fix:** Add `beautifulsoup4>=4.12.0` to `requirements.txt`.

### 1.3 model_router.build_llm passes provider-prefixed model names

`build_llm` strips the provider prefix only for Google (`candidate.split("/", 1)[1]`). For all other providers (OpenAI, OpenRouter, ModelStudio, MiniMax, MLX), the full string like `"openai/gpt-4.1"` is passed as the model name, which the API rejects.

**Fix:** Strip provider prefix for all providers: `model_name = candidate.split("/", 1)[1]` applied uniformly before constructing the LLM client.

### 1.4 scraper.run_scraper duplicate Playwright call

When `scrape_method == "browser_use"` and `login_required` is true, `run_scraper` calls `_playwright_scrape` twice (lines 839 and 843) instead of calling `_browser_use_scrape` for the second path. The Browser-Use agent is effectively unreachable.

**Fix:** Change the second `_playwright_scrape` call to `_browser_use_scrape(config, max_items)`.

### 1.5 db.py: no connection pooling, no transactions

Every database call opens and closes a new psycopg2 connection. `autocommit=True` on all connections means multi-step operations (like `replace_fact_ledger` DELETE+INSERT) are not atomic — if INSERT fails after DELETE, data is lost.

**Fix:**
- Add `psycopg2.pool.ThreadedConnectionPool` with configurable min/max connections
- Replace per-call `psycopg2.connect()` with pool checkout/return
- Add a `@transaction` context manager that disables autocommit and provides commit/rollback

### 1.6 repositories.py: execute_values uses wrong implementation

`db.execute_values` actually calls `psycopg2.extras.execute_batch`, which is ~10x slower than `execute_values` for bulk inserts. The function name is misleading.

**Fix:** Use `psycopg2.extras.execute_values` with the `template` and `page_size` parameters.

### 1.7 Unused imports in supervisor.py

`import json` (line 6) and `from db import fetch_all` (line 17) are never used. Dead weight.

**Fix:** Remove both.

---

## 2. Platform & Runtime

### 2.1 Docker Compose profile for browser-use exclusion

Browser-use requires a display server and Chrome profile access that Docker on Windows cannot provide. The interactive source connect flow (`launch_persistent_context(headless=False)`) is architecturally incompatible with Docker.

**Fix:** Create `docker-compose.override.yml` that:
- Assigns `browser-use` to a `profiles: ["full-docker"]` opt-in profile (excluded from default `docker compose up`)
- Overrides `BROWSER_USE_API_URL` in `dashboard` service to `http://host.docker.internal:8000`
- Add `docker-compose.override.yml` to `.gitignore`

### 2.2 WSL2 startup script for browser-use

**New file:** `scripts/start-browser-use-wsl.sh`
- Sources `.env` for environment variables
- Overrides `DATABASE_URL` to point to Docker-hosted postgres at `localhost:5432`
- Checks for and installs Playwright browsers if missing
- Starts uvicorn on port 8000

### 2.3 All-in-one startup script

**New file:** `scripts/start-all.sh`
- Starts Docker Compose services (postgres, dashboard)
- Waits for postgres health check
- Starts browser-use in WSL2 (foreground or background)
- Single command to bring up the entire system

### 2.4 platform_host.py: WSL detection for Chrome profile

Currently `chrome_profile_root` returns `~/.config/google-chrome` on Linux (which WSL2 reports as). The user's actual Chrome data is on the Windows filesystem.

**Fix:** Read `/proc/version` to detect WSL ("microsoft" or "wsl" in version string). When detected, resolve Chrome profile root to `/mnt/c/Users/{user}/AppData/Local/Google/Chrome/User Data`. Also check `WSL_LOCALAPPDATA` env var.

### 2.5 source_connect.py: chrome_is_running for Windows/WSL

`pgrep -x "Google Chrome"` only sees Linux-native processes. On WSL2, Chrome typically runs on the Windows side and is invisible to `pgrep`.

**Fix:** Add a fallback that runs `powershell.exe -Command "Get-Process -Name chrome -ErrorAction SilentlyContinue"` when WSL is detected. Return True if either check finds Chrome.

### 2.6 profile_loader.py: CRLF handling

Regex patterns use `\n` explicitly. Windows line endings (`\r\n`) break frontmatter and section parsing.

**Fix:** Replace `\n` with `\r?\n` in both the frontmatter regex and the section extraction regex.

### 2.7 session_store.py: Windows key persistence

When `SCOUTSCHOLAR_SESSION_KEY` is not set and `CredentialManager` PowerShell module is missing, `load_encryption_key` generates a new key every startup. All previously encrypted sessions become permanently unreadable.

**Fix:** When on Windows and no key is found, write the generated key to `~/.config/scoutscholar/session.key` with restricted permissions. On subsequent startups, read from this file first before generating a new key. Also fix the `expires_at` datetime comparison to handle string values from JSON/DB deserialization.

---

## 3. Kill Dead Code & Consolidate

### 3.1 Remove n8n entirely

- Delete `docker-compose.yml` n8n service definition
- Delete `n8n-workflows/` directory (10 JSON files)
- Delete `scripts/import-workflows.sh`
- Remove all `N8N_*` env vars from `.env.example`
- Remove `n8n` Docker volume from `docker-data/n8n/`
- Remove n8n-related environment variables from docker-compose services

Rationale: 4 of 10 workflows are no-op stubs. 3 of the remaining 6 have critical bugs (broken connections, missing auth). The Python supervisor already handles discovery, qualification, and preparation. Scheduling is added in Section 4C.

### 3.2 Remove Telegram entirely

- Delete `telegram_poller.py`
- Delete `tests/test_telegram_poller.py`
- Remove `telegram-poller` Docker service from `docker-compose.yml`
- Remove `TELEGRAM_*` env vars from `.env.example`
- Remove `record_telegram_notification` and `update_telegram_notification_response` from `repositories.py`
- Remove `_should_send_review_notification` dedup logic and Telegram notification calls from `supervisor.py`
- Remove `telegram_notifications` table references from `db/init.sql` (or mark deprecated)

Rationale: The codebase is in a half-migrated state between Telegram and Discord. The 4/24 plan already chose Discord. Telegram poller is marked DEPRECATED. Keeping both adds confusion and maintenance burden.

### 3.3 Remove outer-layer diagnostic scripts

Delete from the workspace root (`ScoutSSD/`):
- `check_db.py` through `check_db9.py` (9 files)
- `fix_essay_quality.py` through `fix_essay_quality_phase9.py` (9 files)
- `check_blocked_reviews.py`, `check_discord.py`, `check_errors.py`, `check_essay.py`, `check_urls.py`, `check_tables.py`, `check_syntax.py`, `check_all_syntax.py`, `check_whitespace.py`
- `verify_fixes.py`, `write_test_final.py`, `fix_essay_test_final.py`, `fix_essay_test_words.py`
- `launch-api.sh`
- Empty `10` file
- `__MACOSX/` directory

Rationale: These are throwaway debug/fix scripts accumulated over weeks. Any useful logic should be in proper test files or the main codebase. The `fix_essay_quality_phase*.py` files use fragile string replacement that breaks on source changes — their fixes should be consolidated into `essay_engine.py` directly.

### 3.4 Remove outer browser-use/ mirror

The canonical code is in `ScoutSSD/browser-use/`. The outer `browser-use/essay_engine.py` is a stale copy.

**Fix:** Delete the outer `browser-use/` directory entirely.

### 3.5 Clean .gitignore

Add missing patterns:
- `__MACOSX/`
- `.venv/`
- `docker-data/`
- `logs/`
- `Docker_Disk_Img/`
- `*.docx`
- `.env.local`
- `.vscode/`
- `.idea/`
- `scoutscholar.env`
- `docker-compose.override.yml`
- `.pytest_cache/`

### 3.6 Remove dead code inside surviving files

- `scraper.py`: Delete `_stable_gemini_model` function (defined but never called)
- `scraper.py`: Remove unused `Browser` import from `browser_use`
- `main.py`: Remove unused `requested_submission_url` parameter from `_resolve_submission_url`
- `supervisor.py`: Remove unused `import json` and `from db import fetch_all`

---

## 4. Build the Missing Pipeline

### 4A. Discord Bot

**New file:** `discord_bot.py`

A Discord bot that serves as the human approval interface, replacing Telegram.

**Features:**
- **Review notifications**: When a preparation reaches `ready_for_review`, send a rich embed to `#scout-reviews` with:
  - Scholarship title, amount, deadline, source
  - Priority score, readiness score
  - Essay excerpt (first 200 chars)
  - Missing fields list
  - Approve / Deny / Skip buttons (Discord Interaction Buttons)
- **Slash commands**:
  - `/status` — Pipeline summary (counts by status, last tick time)
  - `/sources` — Connection status for all sources
  - `/queue` — List pending reviews
  - `/approve <id>` — Approve a specific preparation
  - `/deny <id> [reason]` — Deny a preparation
- **Button handlers**: Approve button → `repositories.mark_preparation_approved(id, "Discord approve")`, Deny button → `repositories.mark_preparation_denied(id, reason)`
- **Error alerts**: Critical errors posted to `#scout-errors`
- **Daily digest**: Every 24 hours, post a summary of new scholarships, approved submissions, and deadline warnings to `#scout-digest`

**Dependencies:** `discord.py>=2.3.0` added to `requirements.txt`

**Docker service:** `discord-bot` sharing browser-use image, command `python discord_bot.py`

**Env vars:** `DISCORD_BOT_TOKEN`, `DISCORD_REVIEW_CHANNEL_ID`, `DISCORD_ERROR_CHANNEL_ID`, `DISCORD_DIGEST_CHANNEL_ID`

**Public API of discord_bot.py:**
- `async send_review_notification(preparation_id: str) -> bool` — fetches preparation data, builds embed, sends to review channel. Returns True on success.
- `async send_simple_message(text: str, channel: str = "errors") -> bool` — sends text to specified channel (errors/digest/reviews). Returns True on success.
- `async send_submission_result(preparation_id: str, success: bool, details: str) -> bool` — sends submission outcome notification.
- `is_discord_configured() -> bool` — checks if `DISCORD_BOT_TOKEN` and `DISCORD_REVIEW_CHANNEL_ID` are set.
- `run_bot()` — starts the Discord bot (blocking, runs in its own asyncio task or process).

**Integration with supervisor:** `supervisor.py` calls `discord_bot.send_review_notification(preparation_id)` instead of the old Telegram notification. The import is lazy and wrapped in try/except for graceful degradation.

### 4B. Supervisor Submission Loop

**Modify `supervisor.py`:**

1. **Add `submit_application` action type** to `select_next_action`:
   - After checking auth-retry preparations and stale sources, check for preparations in `approved_to_submit` status
   - If found, return `{"type": "submit_application", "preparation_id": ...}`
   - This is the missing link between approval and actual form submission

2. **Add `submit_application` method** to `SupervisorService`:
   - Lazy-imports `submitter.run_submitter`
   - Fetches the submission packet via `repositories.fetch_submission_packet`
   - Calls `run_submitter` with the packet
   - Records the submission audit log
   - Updates preparation status based on result

3. **Add auto-approve logic**:
   - Preparations with `priority_score >= AUTO_APPROVE_THRESHOLD` AND `readiness_score >= 90` AND no unresolved blockers AND `approval_mode == "auto"` get auto-promoted to `approved_to_submit`
   - Threshold configurable via `SCOUTSCHOLAR_AUTO_APPROVE_THRESHOLD` env var (default: 80, set to 999 to disable)
   - Auto-approved preparations still send a Discord notification (marked as "auto-approved") for visibility

4. **Add `essay_revision` method**:
   - When `essay_status == "needs_revision"`, re-run the essay pipeline with modified parameters
   - Try alternative story candidates, adjust the outline emphasis
   - Max 1 revision attempt per tick
   - Track revision count in preparation metadata

5. **Add per-source rate limiting**:
   - Track scrape timestamps per source
   - Enforce minimum 5-minute gap between scrapes of the same source
   - Prevent scraping floods from `_force_discovery_cycle_if_overdue`

### 4C. Supervisor Scheduling (replaces n8n)

**Modify `supervisor.py`:**

1. **Built-in source scheduling**:
   - Each source config already has `schedule: "daily"` or `schedule: "weekly"`
   - The supervisor checks `_discovery_threshold` per source on every tick
   - Already implemented via `_force_discovery_cycle_if_overdue`, but fix the bug where multiple sources can be force-discovered in a single tick (should break after first)

2. **Deadline monitoring**:
   - Every tick, query scholarships with deadlines within 7 days that aren't submitted/expired
   - Escalate their priority score (already partially implemented in `qualification.py` `_deadline_urgency`)
   - Send a Discord alert for deadlines within 48 hours

3. **Weekly digest**:
   - Track tick count; every ~336 ticks (7 days * 24 hours * 2 ticks/hour), compile and send a digest via Discord
   - Include: new scholarships found, submissions made, approval rate, upcoming deadlines

### 4D. Dashboard Submission Integration

**Modify dashboard:**

1. **Add "Submit" button** on `PreparationDetailView`:
   - Visible only when `status === "approved_to_submit"`
   - Calls a new `/api/actions` with `action: "submit"` which proxies to browser-use `/submit`
   - Shows submission progress (loading state → result)

2. **Add submission status tracking**:
   - New column or status values in the preparation display: `submitting`, `submitted`, `confirmed`, `failed`
   - Show last submission attempt timestamp and result

3. **Add retry button** for failed submissions:
   - Re-triggers the `/submit` endpoint
   - Increments retry count

### 4E. application_prep.py Expansion

**Modify `application_prep.py`:**

1. **Expand `CANONICAL_FIELDS`** from 9 to ~25 fields:
   - Add: `street_address`, `city`, `state`, `zip_code`, `date_of_birth`, `citizenship_status`, `extracurricular_activities`, `honors_awards`, `community_service_hours`, `financial_need_statement`, `fafsa_efc`, `resume_path`, `transcript_path`, `personal_statement`
   - Add `required: bool` flag to each field definition
   - Map each to a `fact_ledger` source key

2. **Add `build_document_pack` function**:
   - Scans the configured documents directory for resume, transcript, FAFSA, SAR files
   - Returns a dict of `{document_type: file_path}` for submission

3. **Fix `summarize_preparation` readiness score**:
   - Cap at 100 (currently can reach 110 with screenshots)
   - Weight critical missing fields (SSN, DOB) more heavily than optional ones (preferred_name)

### 4F. qualification.py Expansion

1. **Make eligibility checks data-driven**:
   - Instead of hardcoded keyword matching, load eligibility criteria from the fact ledger
   - Compare scholarship eligibility text against a structured user profile (not just string contains)

2. **Fix tier assignment dead logic**:
   - The `>= 70` and `>= 45` branches produce identical tier assignments
   - New logic: `>= 70` → tier_a (regardless of essay), `>= 45` → tier_a if no essay else tier_b, `< 45` → tier_b if no essay else tier_c

3. **Add `_essay_efficiency_bonus` zero-division guard**:
   - Check `word_limit > 0` before dividing; return 0 bonus if no word limit

---

## 5. Hardening & Security

### 5.1 XSS fix in main.py

`_render_prep_card` inserts DB values directly into HTML. A malicious scholarship title like `<script>alert('xss')</script>` would execute in the ops UI.

**Fix:** Use `html.escape()` on all DB values before inserting into HTML. Add CSRF token to HTML forms (or remove the HTML UI entirely in favor of the dashboard).

### 5.2 Delivery callback authentication

`delivery_callback` accepts unauthenticated requests when `SCOUTSCHOLAR_CALLBACK_SECRET` is not set. Anyone can approve/deny preparations.

**Fix:** Make the callback secret required. If `SCOUTSCHOLAR_CALLBACK_SECRET` is not set and `AUTO_SUBMIT_ENABLED=true`, log a warning and reject all callbacks with 401.

### 5.3 Review status validation

`review_approve` and `review_deny` don't validate the preparation's current status. You could approve an already-denied or already-submitted preparation.

**Fix:** Check that the preparation is in `ready_for_review` or `research_ready` status before allowing approve. Check that it's in `ready_for_review` before allowing deny.

### 5.4 Remove hardcoded credentials

Replace hardcoded credentials with env var reads in:
- `db/ensure_schema.py` — use `DATABASE_URL` env var, remove hardcoded default
- `scripts/reset_operational_data.sh` — use `DATABASE_URL` env var
- `scripts/check-canary-artifacts.sh` — use `DATABASE_URL` env var
- `check_discord.py` — deleted in Phase 3
- `scripts/import-workflows.sh` — deleted in Phase 3

### 5.5 Async DB wrapper

Create `db_async.py` that wraps synchronous psycopg2 calls in `asyncio.to_thread()` so they don't block the FastAPI event loop. Replace all direct `fetch_one`/`fetch_all`/`execute` calls in `main.py` endpoint handlers with async versions.

### 5.6 CORS middleware

Add `CORSMiddleware` to the FastAPI app with configurable allowed origins via `SCOUTSCHOLAR_CORS_ORIGINS` env var.

### 5.7 receipt_ocr.py fixes

- Use `httpx.AsyncClient` instead of sync `httpx.Client`
- Move API key from URL query param to `x-goog-api-key` header
- Check `GOOGLE_API_KEY` in addition to `GEMINI_API_KEY` for consistency

### 5.8 vision_eligibility.py fixes

- Use `GenerativeModel.async_generate_content` instead of sync `generate_content`
- Use `gemini-2.5-flash` consistently (match `receipt_ocr.py`)

### 5.9 notifier.py rewrite

- Remove Telegram notification logic entirely
- Replace with Discord bot send calls (imported lazily)
- Remove synchronous DB calls from async context (use async wrapper from 5.5)

### 5.10 docker-compose.yml cleanup

- Remove duplicate `SCOUTSCHOLAR_OPERATOR_TOKEN` entry
- Add health check for browser-use service (or remove from compose since it runs in WSL2)
- Remove n8n service (Phase 3)
- Remove telegram-poller service (Phase 3)
- Add discord-bot service (Phase 4A)

---

## 6. End-to-End Verification

### 6.1 Integration test environment

- Add `docker-compose.test.yml` that starts a disposable Postgres container for CI
- Create `conftest.py` that applies the schema and provides a clean DB per test
- Add `TEST_DATABASE_URL` env var for test configuration

### 6.2 Full pipeline integration test

**New file:** `tests/test_e2e_pipeline.py`

Exercises the complete flow:
1. Source scrape (mocked HTTP responses with real HTML samples)
2. Scholarship upsert and dedup
3. Qualification and eligibility filtering
4. Preparation creation with field mapping
5. Essay generation (mocked LLM responses)
6. Readiness assessment
7. Discord notification (mocked bot calls)
8. Human approval (simulated via repository call)
9. Submission trigger (mocked browser-use agent)
10. Confirmation and audit logging

### 6.3 Fix existing failing tests

- Move obsidian-vault-dependent tests (`test_essay_engine.py`, `test_fact_ledger.py`, `test_answer_bank.py`) to use `tmp_path` fixtures with sample markdown
- Add DB fixture for repository tests (`test_repositories.py`, `test_submitter.py`)
- Add missing `platform_host` module fixture for `test_source_connect.py`

### 6.4 Manual smoke test procedure

Document a step-by-step verification:
1. Start all services (`./scripts/start-all.sh`)
2. Verify postgres, browser-use, dashboard, and discord-bot are healthy
3. Connect one source (e.g., scholarships360 via HTTP, no auth needed)
4. Run one supervisor tick (`POST /supervisor/tick`)
5. Verify scholarship records in the database
6. Check the dashboard shows the scholarship
7. Wait for preparation to reach `ready_for_review`
8. Verify Discord notification was sent
9. Click Approve in Discord (or use `/approve` command)
10. Verify status changes to `approved_to_submit`
11. Trigger submission
12. Verify confirmation and audit log

### 6.5 Dashboard tests

- Add vitest tests for API routes: `/api/overview`, `/api/actions`, `/api/control`
- Add component rendering tests for `PreparationDetailView`, `ReviewQueuePanel`, `PipelinePanel`
- Add a mock DB fixture for server-side query testing

---

## Architecture After All Changes

```
+------------------+     +-------------------+
|   Obsidian Vault |     |   Source Configs  |
| (profile, essays)|     | (11 JSON files)   |
+--------+---------+     +---------+---------+
         |                         |
         v                         v
+--------+---------+     +---------+---------+
|  fact_ledger.py  |     |   scraper.py      |
|  answer_bank.py  |     | (HTTP/Playwright/ |
+--------+---------+     |  Browser-Use)     |
         |               +---------+---------+
         |                         |
         v                         v
+--------+-----------------------------------------+
|              supervisor.py                        |
|  select_next_action:                             |
|    1. auth-retry → refresh_preparation            |
|    2. stale source → discover_source              |
|    3. pending prep → prepare_scholarship          |
|    4. approved → submit_application  [NEW]        |
|    5. idle → wait                                 |
|                                                   |
|  Built-in scheduling:                             |
|    - per-source discovery intervals                |
|    - deadline monitoring (7-day alert)             |
|    - weekly digest                                |
+--------+-------------------+---------------------+
         |                   |                     |
         v                   v                     v
+--------+------+  +--------+-------+  +---------+--------+
|  Discord Bot  |  |   Dashboard    |  |  PostgreSQL 16   |
| (notifications|  | (Next.js)      |  | (single source   |
|  + approve/   |  | (review + edit |  |  of truth)       |
|   deny +      |  |  + submit [NEW])|  +-----------------+
|   !status)    |  +----------------+
+---------------+
```

**Runtime layout on Windows:**
- Docker Compose: `postgres`, `dashboard`
- WSL2 native: `browser-use` (FastAPI + Playwright + supervisor)
- WSL2 native: `discord-bot` (can share browser-use process or separate)
