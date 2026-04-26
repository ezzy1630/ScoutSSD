# ScoutSSD Stabilize & Go-Live Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make ScoutSSD boot cleanly, run the core pipeline without errors, and cutover to live scholarship submission mode with a richer Discord UX.

**Architecture:** 5-phase gated approach — each phase must produce a working system before the next begins. Phases 1-2 are ops/config fixes (systemd, env files, dead code). Phase 3 is the main code-change phase (Discord UX enhancements). Phase 4 is the live cutover flip. Phase 5 is optional polish.

**Tech Stack:** Python 3, PostgreSQL, Discord Bot API v10, systemd, FastAPI, Playwright

**Spec:** `docs/superpowers/specs/2026-04-24-scoutssd-stabilize-and-go-live-design.md`

---

## File Structure

| File | Action | Responsibility |
|------|--------|----------------|
| `/etc/systemd/system/scoutscholar-poller.service` | Delete | Remove crash-looping service |
| `/etc/systemd/system/scoutscholar-api.service` | Modify (enable only) | Auto-start API on boot |
| `~/.config/scoutscholar/scoutscholar.env` | Modify | Fix mode flags, channel IDs, remove DATABASE_URL overlap |
| `.env` (repo root) | Modify | Remove DATABASE_URL (keep test URLs) |
| `.gitignore` | Modify | Add missing entries |
| `browser-use/telegram_poller.py` | Delete | Dead code |
| `browser-use/tests/test_telegram_poller.py` | Delete | Dead test |
| `browser-use/captcha_solver.py` | Modify | Replace `channel="telegram"` with `"discord"` |
| `browser-use/source_connect.py` | Modify | Replace `origin="telegram"` default with `"discord"` |
| `browser-use/discord_client.py` | Modify | Add embed builder, fix direct_channel_id default |
| `browser-use/discord_poller.py` | Modify | Add `!status` handler, enhance button processing |
| `browser-use/review_flow.py` | Modify | Add SAFE_MODE guard in submit path |
| `browser-use/openclaw_bridge.py` | Modify | Add BUILD_MODE guard |
| `browser-use/supervisor.py` | Modify | Add SAFE_MODE priority check in SUBMIT phase |

---

## Phase 1: Kill Dead Weight & Fix Boot

### Task 1: Stop and delete the crash-looping poller service

**Files:**
- Delete: `/etc/systemd/system/scoutscholar-poller.service`

- [ ] **Step 1: Stop the service**
```bash
sudo systemctl stop scoutscholar-poller.service
```
Expected: no error output.

- [ ] **Step 2: Disable the service**
```bash
sudo systemctl disable scoutscholar-poller.service
```
Expected: "Removed /etc/systemd/system/..." symlink message.

- [ ] **Step 3: Delete the service file**
```bash
sudo rm /etc/systemd/system/scoutscholar-poller.service
```
Expected: no output.

- [ ] **Step 4: Reload systemd**
```bash
sudo systemctl daemon-reload
```
Expected: no output.

- [ ] **Step 5: Verify service is gone**
```bash
systemctl status scoutscholar-poller.service
```
Expected: "Unit scoutscholar-poller.service could not be found."

### Task 2: Enable the API service

**Files:**
- Modify: `/etc/systemd/system/scoutscholar-api.service` (no file change, just systemctl enable)

- [ ] **Step 1: Enable the API service**
```bash
sudo systemctl enable scoutscholar-api.service
```
Expected: "Created symlink..." message.

- [ ] **Step 2: Verify it's enabled**
```bash
systemctl is-enabled scoutscholar-api.service
```
Expected: `enabled`

### Task 3: Delete dead Telegram files

**Files:**
- Delete: `browser-use/telegram_poller.py`
- Delete: `browser-use/tests/test_telegram_poller.py`

- [ ] **Step 1: Delete telegram_poller.py**
```bash
rm /home/YOUR_USERNAME/Downloads/ScoutSSD/browser-use/telegram_poller.py
```

- [ ] **Step 2: Delete test file**
```bash
rm /home/YOUR_USERNAME/Downloads/ScoutSSD/browser-use/tests/test_telegram_poller.py
```

- [ ] **Step 3: Verify files are gone**
```bash
ls /home/YOUR_USERNAME/Downloads/ScoutSSD/browser-use/telegram_poller.py /home/YOUR_USERNAME/Downloads/ScoutSSD/browser-use/tests/test_telegram_poller.py 2>&1
```
Expected: "No such file or directory" for both.

### Task 4: Fix stale Telegram references in source code

**Files:**
- Modify: `browser-use/captcha_solver.py:306` — change `channel="telegram"` to `channel="discord"`
- Modify: `browser-use/source_connect.py:90` — change `origin: str = "telegram"` to `origin: str = "discord"`

- [ ] **Step 1: Fix captcha_solver.py**
In `browser-use/captcha_solver.py`, line 306, change:
```python
            channel="telegram",
            target=os.getenv("TELEGRAM_CHAT_ID", "operator"),
```
to:
```python
            channel="discord",
            target=os.getenv("DISCORD_DIRECT_CHANNEL_ID", "operator"),
```

- [ ] **Step 2: Fix source_connect.py**
In `browser-use/source_connect.py`, line 90, change:
```python
    origin: str = "telegram",
```
to:
```python
    origin: str = "discord",
```

- [ ] **Step 3: Verify no remaining telegram channel refs in source (not tests)**
```bash
cd /home/YOUR_USERNAME/Downloads/ScoutSSD/browser-use && grep -rn 'channel="telegram"' --include='*.py' | grep -v __pycache__ | grep -v tests/
```
Expected: no output.

- [ ] **Step 4: Commit**
```bash
cd /home/YOUR_USERNAME/Downloads/ScoutSSD && git add browser-use/captcha_solver.py browser-use/source_connect.py && git commit -m "fix: replace stale telegram channel refs with discord"
```

### Task 5: Restart and verify services

- [ ] **Step 1: Restart API service**
```bash
sudo systemctl restart scoutscholar-api.service
```

- [ ] **Step 2: Restart Discord service**
```bash
sudo systemctl restart scoutscholar-discord.service
```

- [ ] **Step 3: Wait 30 seconds, then check status**
```bash
sleep 30 && systemctl status scoutscholar-api.service scoutscholar-discord.service
```
Expected: both show `active (running)`.

- [ ] **Step 4: Check for crash loops in last 5 minutes**
```bash
journalctl -u scoutscholar-api.service -u scoutscholar-discord.service --since "5 min ago" | grep -i "fail\|error\|crash\|restart"
```
Expected: no crash-related entries.

**Phase 1 exit criteria**: Both services running, no crash loops, no Telegram poller service, no telegram channel refs in source code.

---

## Phase 2: Stabilize Core Pipeline

### Task 6: Resolve contradictory mode flags in scoutscholar.env

**Files:**
- Modify: `~/.config/scoutscholar/scoutscholar.env`

- [ ] **Step 1: Edit scoutscholar.env — set stabilization mode flags**
In `~/.config/scoutscholar/scoutscholar.env`, change these four lines:

From:
```
SCOUTSCHOLAR_BUILD_MODE=true
SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED=true
SCOUTSCHOLAR_SAFE_MODE=true
AUTO_SUBMIT_ENABLED=true
```

To:
```
SCOUTSCHOLAR_BUILD_MODE=false
SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED=false
SCOUTSCHOLAR_SAFE_MODE=true
AUTO_SUBMIT_ENABLED=false
```

Keep `SCOUTSCHOLAR_SAFE_MODE=true` — it stays true until Phase 4.

- [ ] **Step 2: Verify the file**
```bash
grep -E 'SAFE_MODE|BUILD_MODE|FINAL_SUBMIT|AUTO_SUBMIT' ~/.config/scoutscholar/scoutscholar.env
```
Expected output:
```
SCOUTSCHOLAR_BUILD_MODE=false
SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED=false
SCOUTSCHOLAR_SAFE_MODE=true
AUTO_SUBMIT_ENABLED=false
```

### Task 7: Fix Discord channel ID collision

**Files:**
- Modify: `~/.config/scoutscholar/scoutscholar.env`

- [ ] **Step 1: Change DISCORD_DIRECT_CHANNEL_ID to match review channel**
In `~/.config/scoutscholar/scoutscholar.env`, change:
```
DISCORD_DIRECT_CHANNEL_ID=DISCORD_CHANNEL_ID
```
to:
```
DISCORD_DIRECT_CHANNEL_ID=DISCORD_REVIEW_CHANNEL_ID
```
This makes direct/approval notifications go to the review channel (per user decision).

- [ ] **Step 2: Verify**
```bash
grep 'DISCORD_DIRECT_CHANNEL_ID\|DISCORD_CHANNEL_ID' ~/.config/scoutscholar/scoutscholar.env
```
Expected: DIRECT_CHANNEL_ID = `DISCORD_REVIEW_CHANNEL_ID`, CHANNEL_ID = `DISCORD_CHANNEL_ID` (different).

### Task 8: Fix DATABASE_URL overlap

**Files:**
- Modify: `.env` (repo root)

- [ ] **Step 1: Remove DATABASE_URL from .env (keep test URLs)**
In `/home/YOUR_USERNAME/Downloads/ScoutSSD/.env`, remove the line:
```
DATABASE_URL=host=/var/run/postgresql user=ezzy dbname=scoutscholar
```
Keep the `SCOUTSCHOLAR_TEST_*` lines — those are fine.

- [ ] **Step 2: Verify**
```bash
grep '^DATABASE_URL=' /home/YOUR_USERNAME/Downloads/ScoutSSD/.env
```
Expected: no output (line removed).

### Task 9: Add .gitignore enforcement

**Files:**
- Modify: `.gitignore`

- [ ] **Step 1: Add missing entries to .gitignore**
Current `.gitignore` already has: `.env`, `__pycache__/`, `*.pyc`, `*.log`, `docker-data/`, `.DS_Store`. Add these missing entries:

```
scoutscholar.env
*.env.local
.venv/
logs/
.vscode/
.idea/
```

- [ ] **Step 2: Verify .gitignore**
```bash
cd /home/YOUR_USERNAME/Downloads/ScoutSSD && git status .env scoutscholar.env
```
Expected: `.env` not shown (already ignored). Note: `scoutscholar.env` is outside repo, so it won't appear anyway.

### Task 10: Run ops SQL maintenance scripts

**Files:**
- Read-only: `ops/sql/reclassify_dead_preps.sql`
- Read-only: `ops/sql/rebuild_preparation_states.sql`
- Read-only: `ops/sql/reset_stale_auth.sql`

- [ ] **Step 1: Run reclassify_dead_preps.sql**
```bash
psql -d scoutscholar -f /home/YOUR_USERNAME/Downloads/ScoutSSD/ops/sql/reclassify_dead_preps.sql
```
Expected: SQL output showing updated rows.

- [ ] **Step 2: Run rebuild_preparation_states.sql**
```bash
psql -d scoutscholar -f /home/YOUR_USERNAME/Downloads/ScoutSSD/ops/sql/rebuild_preparation_states.sql
```
Expected: SQL output showing updated preparation states.

- [ ] **Step 3: Run reset_stale_auth.sql**
```bash
psql -d scoutscholar -f /home/YOUR_USERNAME/Downloads/ScoutSSD/ops/sql/reset_stale_auth.sql
```
Expected: SQL output showing reset auth states.

### Task 11: Run migrations and verify schema

- [ ] **Step 1: Run pending migrations**
```bash
cd /home/YOUR_USERNAME/Downloads/ScoutSSD/browser-use && python3 -c "from migrations import run_migrations; run_migrations()"
```
Expected: output showing any new migrations applied (likely all 12 already applied).

- [ ] **Step 2: Verify all 12 migrations are applied**
```bash
psql -d scoutscholar -c "SELECT version FROM schema_migrations ORDER BY version;"
```
Expected: 12 rows (0001 through 0012).

### Task 12: Restart services with new env and verify

- [ ] **Step 1: Restart API service (picks up new env)**
```bash
sudo systemctl restart scoutscholar-api.service
```

- [ ] **Step 2: Restart Discord service**
```bash
sudo systemctl restart scoutscholar-discord.service
```

- [ ] **Step 3: Wait 60 seconds, then check both services**
```bash
sleep 60 && systemctl status scoutscholar-api.service scoutscholar-discord.service
```
Expected: both `active (running)`.

### Task 13: Add SAFE_MODE priority guard in supervisor.py

**Files:**
- Modify: `browser-use/supervisor.py`

- [ ] **Step 1: Find the submit-phase logic in supervisor.py**
The supervisor delegates submission to `review_flow.py`. The `run_tick()` method at line 531 calls `self.review_coordinator.process_tick()`. We need a guard that checks SAFE_MODE before any auto-submit attempt.

- [ ] **Step 2: Add SAFE_MODE guard in run_tick()**
In `browser-use/supervisor.py`, after line 541 (`self.last_tick_started_at = ...`), add before any action dispatch:

Find the section around line 560 that handles action types. Before the `elif action["type"] == "discover_source"` block, there should be a check for submit actions. Add:

```python
        if action["type"] == "submit_application" and os.getenv("SCOUTSCHOLAR_SAFE_MODE", "true").lower() == "true":
            action = {
                "type": "defer_submission_for_safe_mode",
                "preparation_id": action.get("preparation_id"),
                "reason": "SAFE_MODE is active — auto-submit blocked",
            }
            logger.info("SAFE_MODE active — deferring auto-submit for preparation %s", action.get("preparation_id"))
```

Note: Read the actual `select_next_action` function at line 184 to determine what action types it can return. If `"submit_application"` is not a valid action type, find the correct one and adjust accordingly.

- [ ] **Step 3: Verify the guard compiles**
```bash
cd /home/YOUR_USERNAME/Downloads/ScoutSSD/browser-use && python3 -c "import supervisor; print('OK')"
```
Expected: `OK`

- [ ] **Step 4: Commit**
```bash
cd /home/YOUR_USERNAME/Downloads/ScoutSSD && git add browser-use/supervisor.py && git commit -m "fix: add SAFE_MODE priority guard in supervisor submit path"
```

### Task 14: Add SAFE_MODE guard in review_flow.py submit path

**Files:**
- Modify: `browser-use/review_flow.py`

- [ ] **Step 1: Find the submit execution in review_flow.py**
The `_final_submit_enabled()` function at line 73 checks `SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED`. It's used at lines 1193 and 1520. We need to also check SAFE_MODE as a higher-priority guard.

- [ ] **Step 2: Add SAFE_MODE check to _final_submit_enabled()**
In `browser-use/review_flow.py`, modify `_final_submit_enabled()` at line 73:

From:
```python
def _final_submit_enabled() -> bool:
    return os.getenv("SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED", "false").lower() == "true"
```

To:
```python
def _final_submit_enabled() -> bool:
    if os.getenv("SCOUTSCHOLAR_SAFE_MODE", "true").lower() == "true":
        return False
    return os.getenv("SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED", "false").lower() == "true"
```

This ensures SAFE_MODE=true always blocks final submit, regardless of FINAL_SUBMIT_ENABLED.

- [ ] **Step 3: Verify it compiles**
```bash
cd /home/YOUR_USERNAME/Downloads/ScoutSSD/browser-use && python3 -c "from review_flow import _final_submit_enabled; print('OK')"
```
Expected: `OK`

- [ ] **Step 4: Commit**
```bash
cd /home/YOUR_USERNAME/Downloads/ScoutSSD && git add browser-use/review_flow.py && git commit -m "fix: SAFE_MODE blocks final submit regardless of FINAL_SUBMIT_ENABLED"
```

### Task 15: Add BUILD_MODE guard in openclaw_bridge.py

**Files:**
- Modify: `browser-use/openclaw_bridge.py`

- [ ] **Step 1: Find where build_mode_enabled() is called**
Read `browser-use/openclaw_bridge.py` to find all call sites of `build_mode_enabled()` (defined at line 37).

- [ ] **Step 2: Ensure build_mode_enabled() returns false when BUILD_MODE env is false**
The function already reads `SCOUTSCHOLAR_BUILD_MODE` env var. Since we set `SCOUTSCHOLAR_BUILD_MODE=false` in Task 6, this function will automatically return False. No code change needed — just verify.

```bash
cd /home/YOUR_USERNAME/Downloads/ScoutSSD/browser-use && SCOUTSCHOLAR_BUILD_MODE=false python3 -c "from openclaw_bridge import build_mode_enabled; print(build_mode_enabled())"
```
Expected: `False`

- [ ] **Step 3: If build_mode_enabled() is used in delivery callbacks, verify they're skipped**
Read the call sites. If any delivery callback path doesn't guard on `build_mode_enabled()`, add a guard. If all paths already check it, no change needed.

### Task 16: End-to-end supervisor cycle test

- [ ] **Step 1: Run one supervisor tick in foreground**
```bash
cd /home/YOUR_USERNAME/Downloads/ScoutSSD/browser-use && SCOUTSCHOLAR_SAFE_MODE=true SCOUTSCHOLAR_BUILD_MODE=false SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED=false AUTO_SUBMIT_ENABLED=false timeout 120 python3 -c "
import asyncio
from supervisor import SupervisorService
svc = SupervisorService()
result = asyncio.run(svc.run_tick())
print('Tick result:', result)
"
```
Expected: tick completes without traceback. May log "no sources to discover" or similar — that's fine. No Python exceptions.

- [ ] **Step 2: If errors occur, fix them and re-test**
This step is intentionally open-ended. Common issues: missing DB columns, stale auth state, import errors after Telegram removal. Fix each and re-run until clean.

- [ ] **Step 3: Check Discord for notifications**
Verify the Discord review channel received any expected notifications from the supervisor tick.

**Phase 2 exit criteria**: Coherent mode flags in scoutscholar.env. DISCORD_DIRECT_CHANNEL_ID differs from DISCORD_CHANNEL_ID. .gitignore enforced. Supervisor tick completes without Python tracebacks. SAFE_MODE guard confirmed working.

---

## Phase 3: Richer Discord UX

### Task 17: Fix direct_channel_id default in discord_client.py

**Files:**
- Modify: `browser-use/discord_client.py`

- [ ] **Step 1: Change the default for DISCORD_DIRECT_CHANNEL_ID**
In `browser-use/discord_client.py`, line with `_DEFAULT_DIRECT_CHANNEL`:

From:
```python
_DEFAULT_DIRECT_CHANNEL = "DISCORD_CHANNEL_ID"
```
To:
```python
_DEFAULT_DIRECT_CHANNEL = "DISCORD_REVIEW_CHANNEL_ID"
```

This aligns the code default with the env-file fix from Task 7.

- [ ] **Step 2: Verify it compiles**
```bash
cd /home/YOUR_USERNAME/Downloads/ScoutSSD/browser-use && python3 -c "from discord_client import direct_channel_id; print(direct_channel_id())"
```
Expected: `DISCORD_REVIEW_CHANNEL_ID`

- [ ] **Step 3: Commit**
```bash
cd /home/YOUR_USERNAME/Downloads/ScoutSSD && git add browser-use/discord_client.py && git commit -m "fix: align DISCORD_DIRECT_CHANNEL_ID default with review channel"
```

### Task 18: Add rich embed builder to discord_client.py

**Files:**
- Modify: `browser-use/discord_client.py`

- [ ] **Step 1: Add send_review_embed() function**
In `browser-use/discord_client.py`, after the existing `send_review_packet_with_buttons()` function (around line 268), add a new function:

```python
def send_review_embed(
    *,
    title: str,
    amount: str,
    deadline: str,
    fit_score: int,
    source: str,
    qualification: str,
    fields_filled: int,
    fields_total: int,
    fields_missing: int,
    has_essay: bool,
    application_url: str | None = None,
    preparation_id: str = "",
    channel_id: str | None = None,
) -> dict | None:
    target = channel_id or review_channel_id() or default_channel_id()
    if not target:
        logger.warning("No Discord channel_id for review embed")
        return None

    if fit_score >= 80:
        color = 0x57F287
    elif fit_score >= 50:
        color = 0xFEE75C
    else:
        color = 0xED4245

    field_summary = f"{fields_filled}/{fields_total} filled"
    if fields_missing > 0:
        field_summary += f" ({fields_missing} need review)"

    essay_status = "1 draft ready" if has_essay else "No essay"

    embed: dict[str, Any] = {
        "title": f"New Scholarship Review: {title}",
        "color": color,
        "fields": [
            {"name": "Amount", "value": amount, "inline": True},
            {"name": "Deadline", "value": deadline, "inline": True},
            {"name": "Fit Score", "value": f"{fit_score}/100", "inline": True},
            {"name": "Source", "value": source, "inline": True},
            {"name": "Qualification", "value": qualification, "inline": True},
            {"name": "Fields", "value": field_summary, "inline": True},
            {"name": "Essay", "value": essay_status, "inline": True},
        ],
        "footer": {"text": f"Prep ID: {preparation_id}"},
    }

    if application_url:
        embed["url"] = application_url

    components = [
        {
            "type": 1,
            "components": [
                {"type": 2, "style": 3, "label": "Approve & Submit", "custom_id": f"approve:{preparation_id}"},
                {"type": 2, "style": 4, "label": "Deny", "custom_id": f"deny:{preparation_id}"},
                {"type": 2, "style": 2, "label": "Skip for Now", "custom_id": f"skip:{preparation_id}"},
                {"type": 2, "style": 1, "label": "Edit Essay", "custom_id": f"edit_essay:{preparation_id}"},
            ],
        }
    ]

    payload: dict[str, Any] = {"embeds": [embed], "components": components}
    result = _api("POST", f"/channels/{target}/messages", payload)
    if result and result.get("id"):
        return {"ok": True, "result": result}
    return result
```

- [ ] **Step 2: Verify it compiles**
```bash
cd /home/YOUR_USERNAME/Downloads/ScoutSSD/browser-use && python3 -c "from discord_client import send_review_embed; print('OK')"
```
Expected: `OK`

- [ ] **Step 3: Commit**
```bash
cd /home/YOUR_USERNAME/Downloads/ScoutSSD && git add browser-use/discord_client.py && git commit -m "feat: add send_review_embed with rich Discord embed + color coding"
```

### Task 19: Wire send_review_embed into review_flow.py

**Files:**
- Modify: `browser-use/review_flow.py`

- [ ] **Step 1: Add import for send_review_embed**
In `browser-use/review_flow.py`, near line 19 where discord_client imports are, add:

```python
from discord_client import send_review_embed as _dc_send_review_embed
```

Also add it to the fallback block (around line 28):
```python
_dc_send_review_embed = None  # type: ignore[assignment]
```

- [ ] **Step 2: Find _send_review_packet_with_buttons() method**
This is at line 2357. It currently calls `_dc_send_with_buttons`. Add a parallel path that uses the rich embed when sufficient data is available.

- [ ] **Step 3: Add embed path to _send_review_packet_with_buttons()**
In the `_send_review_packet_with_buttons` method, before the existing `_dc_send_with_buttons` call, add logic to build and send a rich embed if the preparation data includes score/field info:

```python
    if _dc_send_review_embed:
        try:
            prep_data = fetch_preparation(preparation_id)
            scholarship = prep_data.get("scholarship", {}) if prep_data else {}
            score = int(scholarship.get("evaluation_score", 0) or 0)
            fields_data = prep_data.get("fields", []) if prep_data else []
            fields_filled = sum(1 for f in fields_data if f.get("proposed_value"))
            fields_total = len(fields_data)
            fields_missing = fields_total - fields_filled

            result = await asyncio.to_thread(
                _dc_send_review_embed,
                title=scholarship.get("title", "Unknown Scholarship"),
                amount=scholarship.get("amount", "Unknown"),
                deadline=scholarship.get("deadline", "Unknown"),
                fit_score=score,
                source=scholarship.get("source", "unknown"),
                qualification=scholarship.get("qualification_status", "unknown"),
                fields_filled=fields_filled,
                fields_total=fields_total,
                fields_missing=fields_missing,
                has_essay=bool(prep_data.get("draft_id") if prep_data else False),
                application_url=scholarship.get("application_url"),
                preparation_id=preparation_id,
                channel_id=self._discord_channel_id("review"),
            )
            if result and result.get("ok"):
                return True
        except Exception as exc:
            logger.warning("Rich embed send failed, falling back to text: %s", exc)
```

If the embed fails, fall through to the existing text+buttons path.

- [ ] **Step 4: Verify it compiles**
```bash
cd /home/YOUR_USERNAME/Downloads/ScoutSSD/browser-use && python3 -c "from review_flow import ReviewCoordinator; print('OK')"
```
Expected: `OK`

- [ ] **Step 5: Commit**
```bash
cd /home/YOUR_USERNAME/Downloads/ScoutSSD && git add browser-use/review_flow.py && git commit -m "feat: wire rich embed into review packet flow with fallback"
```

### Task 20: Add !status command to discord_poller.py

**Files:**
- Modify: `browser-use/discord_poller.py`

- [ ] **Step 1: Find the _STATUS_RE handler**
The poller already has `_STATUS_RE = re.compile(r"^(?:/)?status\s*$", re.IGNORECASE)` at line 40. Find where it's handled in the message processing loop.

- [ ] **Step 2: Add or enhance the status handler**
In the message processing section of `discord_poller.py`, find where `_STATUS_RE.match(content)` is checked. If it exists, enhance it. If not, add it. The handler should call the FastAPI `/api/health` or `/api/supervisor/status` endpoint and format the result:

```python
    if _STATUS_RE.match(content):
        try:
            status = _api_action("/api/supervisor/status", {})
            counts = status.get("counts", {})
            lines = [
                "**ScoutScholar Pipeline Status**",
                f"Discovered: {counts.get('new', 0)} | Scored: {counts.get('scored', 0)}",
                f"Prepared: {counts.get('preparing', 0)} | Review-ready: {counts.get('ready_for_review', 0)}",
                f"Approved: {counts.get('approved_to_submit', 0)} | Submitted: {counts.get('submitted', 0)}",
                f"Blocked: {counts.get('blocked', 0)}",
                "",
                f"Last tick: {status.get('last_tick_started_at', 'unknown')}",
                f"Last action: {status.get('last_action', {}).get('type', 'unknown')}",
            ]
            send_to_log("\n".join(lines))
        except Exception as exc:
            send_to_log(f"Status check failed: {exc}")
        return
```

- [ ] **Step 3: Verify it compiles**
```bash
cd /home/YOUR_USERNAME/Downloads/ScoutSSD/browser-use && python3 -c "import discord_poller; print('OK')"
```
Expected: `OK`

- [ ] **Step 4: Commit**
```bash
cd /home/YOUR_USERNAME/Downloads/ScoutSSD && git add browser-use/discord_poller.py && git commit -m "feat: add !status command to Discord poller"
```

### Task 21: Verify channel routing in discord_client.py and review_flow.py

- [ ] **Step 1: Audit all send calls in review_flow.py**
Search for `_send_message_with_fallback` calls and verify they pass the correct channel key:
- Review packets → `self._discord_channel_id("review")`
- Log messages → `self._discord_channel_id("log")`
- Approvals/denials → `self._discord_channel_id("history")`
- Urgent alerts → `self._discord_channel_id("direct")`

- [ ] **Step 2: Fix any misrouted messages**
If any calls use the wrong channel key, fix them.

- [ ] **Step 3: Commit if changes were made**
```bash
cd /home/YOUR_USERNAME/Downloads/ScoutSSD && git add browser-use/review_flow.py && git commit -m "fix: correct Discord channel routing for review/log/history/direct"
```

### Task 22: Restart services and test Discord UX

- [ ] **Step 1: Restart both services**
```bash
sudo systemctl restart scoutscholar-api.service scoutscholar-discord.service
```

- [ ] **Step 2: Trigger a supervisor tick**
```bash
curl -s http://localhost:8001/api/supervisor/tick | python3 -m json.tool
```

- [ ] **Step 3: Check Discord review channel**
Verify that if any review packets were sent, they arrived with rich embeds + buttons.

- [ ] **Step 4: Test !status command**
Type `!status` in the Discord channel the bot is listening to. Verify it responds with pipeline counts.

- [ ] **Step 5: Test approve/deny button**
If a review packet is visible, click Approve or Deny. Verify the button interaction is processed and the message updates.

**Phase 3 exit criteria**: Review packets arrive with rich embeds + buttons. `!status` returns pipeline summary. Channel routing correct. Button interactions work.

---

## Phase 4: Live Cutover Readiness

### Task 23: Verify pipeline stability

- [ ] **Step 1: Check supervisor has been running cleanly**
```bash
journalctl -u scoutscholar-api.service --since "24 hours ago" | grep -c "error\|traceback\|fail"
```
Expected: low count (investigate any non-zero).

- [ ] **Step 2: Check supervisor tick completion rate**
```bash
curl -s http://localhost:8001/api/supervisor/status | python3 -c "import sys,json; d=json.load(sys.stdin); print('Last tick:', d.get('last_tick_completed_at', 'never'))"
```
Expected: recent timestamp.

### Task 24: Flip mode flags for live cutover

**Files:**
- Modify: `~/.config/scoutscholar/scoutscholar.env`

- [ ] **Step 1: Edit scoutscholar.env — set live mode flags**
Change these three lines:

From (stabilization mode):
```
SCOUTSCHOLAR_SAFE_MODE=true
SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED=false
AUTO_SUBMIT_ENABLED=false
```

To (live mode):
```
SCOUTSCHOLAR_SAFE_MODE=false
SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED=true
AUTO_SUBMIT_ENABLED=true
```

Keep `SCOUTSCHOLAR_BUILD_MODE=false` — it stays false in production.

- [ ] **Step 2: Verify the file**
```bash
grep -E 'SAFE_MODE|BUILD_MODE|FINAL_SUBMIT|AUTO_SUBMIT' ~/.config/scoutscholar/scoutscholar.env
```
Expected:
```
SCOUTSCHOLAR_BUILD_MODE=false
SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED=true
SCOUTSCHOLAR_SAFE_MODE=false
AUTO_SUBMIT_ENABLED=true
```

### Task 25: Post-flip restart and monitoring

- [ ] **Step 1: Restart both services**
```bash
sudo systemctl restart scoutscholar-api.service scoutscholar-discord.service
```

- [ ] **Step 2: Monitor for 30 minutes**
```bash
journalctl -u scoutscholar-api.service -u scoutscholar-discord.service -f --since "now"
```
Watch for: crash loops, submission errors, unexpected behavior. Ctrl+C to stop.

- [ ] **Step 3: Verify at least one SUBMIT phase completes**
Check the submissions table:
```bash
psql -d scoutscholar -c "SELECT id, status, submitted_at FROM submissions ORDER BY submitted_at DESC LIMIT 5;"
```
Expected: at least one row with status `submitted` or `confirmed`.

**Phase 4 exit criteria**: SAFE_MODE=false, FINAL_SUBMIT_ENABLED=true. At least one application submitted. No crash loops.

---

## Phase 5: Discord Enhancements (Optional)

### Task 26: Add deadline urgency color coding to embeds

**Files:**
- Modify: `browser-use/discord_client.py`

- [ ] **Step 1: Enhance color logic in send_review_embed()**
In the `send_review_embed()` function from Task 18, change the color logic to incorporate deadline urgency:

```python
    import datetime as _dt
    try:
        deadline_dt = _dt.datetime.strptime(deadline, "%Y-%m-%d")
        days_left = (deadline_dt - _dt.datetime.now()).days
    except (ValueError, TypeError):
        days_left = 999

    if days_left < 3:
        color = 0xED4245
    elif days_left < 7:
        color = 0xFEE75C
    elif fit_score >= 80:
        color = 0x57F287
    elif fit_score >= 50:
        color = 0xFEE75C
    else:
        color = 0xED4245
```

Red (<3 days) takes priority over fit score. Yellow for <1 week. Green otherwise if fit is high.

- [ ] **Step 2: Commit**
```bash
cd /home/YOUR_USERNAME/Downloads/ScoutSSD && git add browser-use/discord_client.py && git commit -m "feat: add deadline urgency color coding to review embeds"
```

### Task 27: Add Discord WS reconnect resilience

**Files:**
- Modify: `browser-use/discord_poller.py`

- [ ] **Step 1: Find the Gateway WebSocket connection loop**
In `discord_poller.py`, find the main WebSocket connection loop. Add exponential backoff on disconnect:

After a disconnect, wait: 1s, 2s, 4s, 8s, 16s, 32s, 60s (max). Reset on successful connection.

- [ ] **Step 2: Add reconnect logic**
```python
    _reconnect_delay = 1.0
    _MAX_RECONNECT_DELAY = 60.0

    # On disconnect:
    logger.warning("Discord WS disconnected, reconnecting in %.1fs", _reconnect_delay)
    await asyncio.sleep(_reconnect_delay)
    _reconnect_delay = min(_reconnect_delay * 2, _MAX_RECONNECT_DELAY)

    # On successful connection:
    _reconnect_delay = 1.0
```

- [ ] **Step 3: Commit**
```bash
cd /home/YOUR_USERNAME/Downloads/ScoutSSD && git add browser-use/discord_poller.py && git commit -m "feat: add exponential backoff on Discord WS disconnect"
```

### Task 28: Add source health dashboard post

**Files:**
- Modify: `browser-use/review_flow.py`

- [ ] **Step 1: Add periodic source health post to ReviewCoordinator**
In the `process_tick()` method, after `send_daily_digest()`, add a call to a new method:

```python
    await self.send_source_health_digest(enabled_sources=enabled_sources)
```

- [ ] **Step 2: Implement send_source_health_digest()**
This method queries source success rates and posts a summary to the log channel:

```python
    async def send_source_health_digest(self, *, enabled_sources: List[str]) -> None:
        try:
            rates = get_source_success_rates()
            if not rates:
                return
            lines = ["**Source Health Report**"]
            for source, rate in rates.items():
                emoji = "green_circle" if rate >= 0.5 else "yellow_circle" if rate >= 0.2 else "red_circle"
                lines.append(f":{emoji}: {source}: {rate:.0%} success rate")
            await self._send_message_with_fallback(
                self._discord_channel_id("log"),
                "\n".join(lines),
            )
        except Exception as exc:
            logger.warning("Source health digest failed: %s", exc)
```

Note: only send this once per day — add a timestamp check like the daily digest.

- [ ] **Step 3: Commit**
```bash
cd /home/YOUR_USERNAME/Downloads/ScoutSSD && git add browser-use/review_flow.py && git commit -m "feat: add periodic source health digest to Discord log channel"
```
