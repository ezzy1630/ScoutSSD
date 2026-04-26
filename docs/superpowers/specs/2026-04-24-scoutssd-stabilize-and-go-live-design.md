# ScoutSSD Stabilize & Go-Live Design

Date: 2026-04-24
Project: ScoutSSD / ScoutScholar
Authoring context: Full codebase audit + live system inspection, April 2026
Status: Draft for user review

## 1. Purpose

Make ScoutSSD 100% functional and autonomous by first stabilizing the existing system, then transitioning to live scholarship submission mode. The system currently has critical boot failures, contradictory mode flags, dead service references, and security exposures that must be resolved before any live submission work can be trusted.

## 2. Goal

A system that:
- Boots cleanly with both systemd services running and stable (API + Discord; poller service will be deleted)
- Has coherent mode flags (no safe-mode + auto-submit contradictions)
- Uses Discord as the sole control plane with rich approval UX
- Can discover, qualify, prepare, and submit scholarship applications
- Protects secrets from git exposure
- Is ready for live cutover after proving pipeline stability

## 3. Constraints

1. Stabilize first, then go live — not both at once
2. Richer Discord UX (buttons, embeds, better channel routing) — not a full Discord overhaul
3. 5 disabled source configs (Google, Microsoft, Palantir, SWE, UCSC CS Dept) — leave disabled, fix URLs for later activation
4. Secret security: add .gitignore enforcement only — don't rotate keys (single-user system)
5. Repo at WSL: `/home/YOUR_USERNAME/Downloads/ScoutSSD`

## 4. Verified Current-State Issues

### 4.1 Boot-critical

| ID | Issue | Impact | File |
|----|-------|--------|------|
| B1 | `scoutscholar-poller.service` is enabled, references deleted `telegram_poller.py` | Crash-loop on every boot, fills logs, wastes restarts | `/etc/systemd/system/scoutscholar-poller.service` |
| B2 | `scoutscholar-api.service` is disabled | API won't auto-start on boot; manual intervention required every reboot | `/etc/systemd/system/scoutscholar-api.service` |
| B3 | ~~No `__init__.py` in `browser-use/`~~ | **DISPROVED**: `__init__.py` exists (contains docstring) | `browser-use/__init__.py` |

### 4.2 Mode-flag contradictions

| ID | Issue | Impact | Location |
|----|-------|--------|----------|
| M1 | `SAFE_MODE=true` + `FINAL_SUBMIT_ENABLED=true` + `AUTO_SUBMIT_ENABLED=true` all active simultaneously | System says "be safe" and "auto-submit" at the same time — which wins? | `scoutscholar.env` |
| M2 | `SCOUTSCHOLAR_BUILD_MODE=true` alongside safe mode | Build mode may alter pipeline behavior (openclaw_bridge checks this), conflicting with safe-mode restrictions | `scoutscholar.env` |

### 4.3 Channel misconfiguration

| ID | Issue | Impact | File |
|----|-------|--------|------|
| C1 | `DISCORD_CHANNEL_ID` and `DISCORD_DIRECT_CHANNEL_ID` both = `DISCORD_CHANNEL_ID` | Review packets meant for a direct/private channel go to the same public channel | `scoutscholar.env` |
| C2 | Discord client defines 4 channels but poller may not route correctly to all | Notifications may land in wrong channels or be silently dropped | `discord_client.py`, `discord_poller.py` |

### 4.4 Security

| ID | Issue | Impact | File |
|----|-------|--------|------|
| S1 | Live API keys committed in `.env` (Gemini, OpenRouter, Discord bot token, n8n webhook, Cerebras) | Anyone with repo access has all credentials | `.env` |
| S2 | `.gitignore` may not cover `.env` or `scoutscholar.env` | `git add .` could stage secrets | `.gitignore` |

### 4.5 Dead code / stale references

| ID | Issue | Impact | File |
|----|-------|--------|------|
| D1 | `telegram_poller.py` still exists on disk | Confusion; dead code | `browser-use/telegram_poller.py` |
| D2 | `test_telegram_poller.py` still exists | Dead test suite | `browser-use/tests/test_telegram_poller.py` |
| D3 | `docker-compose.yml` still defines `telegram-poller` service | Docker Compose will fail or start a dead container | `docker-compose.yml` |
| D4 | `notifier.py` may still reference Telegram fallback paths | Stale reference to removed integration | `notifier.py` |

### 4.6 Source config gaps

| ID | Issue | Impact | File |
|----|-------|--------|------|
| SC1 | 5/11 source configs disabled | Reduced discovery surface | `source_configs/*.json` |
| SC2 | No CAPTCHA solver API keys configured | CAPTCHA-protected sites block; only Playwright CDP and human escalation remain | `scoutscholar.env` |

### 4.7 Env race condition

| ID | Issue | Impact | File |
|----|-------|--------|------|
| E1 | `scoutscholar.env` sets `DATABASE_URL` but `.env` also sets it | Which one wins depends on load order; confusing debugging | `scoutscholar.env`, `.env` |

## 5. Disproved Issues

| Claim | Reality | Evidence |
|-------|---------|----------|
| `db.py DEFAULT_DATABASE_URL` is `ezzy` (wrong) | It's `scoutscholar` — correct | Inspected `db.py` directly |
| Circular imports in `browser-use/` | None found | Import graph is clean |
| Root `essay_engine.py` shadows browser-use version | No root `essay_engine.py` exists | Glob confirmed |
| `db/migrations/` and `ops/sql/` missing | Both exist: 12 migrations + 3 ops SQL | Directory listing confirmed |

## 6. Design Principles

1. Each phase produces a working system better than before — no big-bang rewrites
2. Kill dead weight before adding features — remove Telegram vestiges, fix boot crashes
3. Mode flags must be coherent — safe mode and auto-submit cannot coexist
4. Discord is the sole control plane — all human interaction flows through Discord
5. Secrets stay out of git — .gitignore enforcement is the minimum bar
6. Pipeline must prove stable before live cutover

## 7. Architecture

### 7.1 Current state

```
Systemd:  scoutscholar-api (DISABLED)
          scoutscholar-discord (enabled)
          scoutscholar-poller (CRASH-LOOPING)

FastAPI (main.py :8001) ← 20+ endpoints
    ├── supervisor.py (5-phase loop)
    ├── discord_poller.py (WS Gateway)
    └── review_flow.py (approval pipeline)
            │
    PostgreSQL (scoutscholar db, 12 migrations)

Conflicting flags: SAFE_MODE + AUTO_SUBMIT + BUILD_MODE
Dead: telegram_poller.service, telegram_poller.py
```

### 7.2 Target state

```
Systemd:  scoutscholar-api (ENABLED)
          scoutscholar-discord (ENABLED)
          (poller service DELETED)

FastAPI (main.py :8001)
    ├── supervisor.py (5-phase loop, coherent flags)
    ├── discord_poller.py (enhanced: buttons, embeds, routing)
    └── review_flow.py (Discord-only approval)
            │
    PostgreSQL (scoutscholar db, ops SQL applied)

Clean flags: SAFE_MODE=true during stabilization
            SAFE_MODE=false + AUTO_SUBMIT=true after cutover
Removed: telegram_poller.service, telegram_poller.py, test files
Secured: .gitignore enforced, .env excluded from git
```

## 8. Phased Approach

```
Phase 1: Kill Dead Weight & Fix Boot
    ↓ system boots clean, no crash loops
Phase 2: Stabilize Core Pipeline
    ↓ supervisor runs one full cycle without errors
Phase 3: Richer Discord UX
    ↓ review/approval flow works smoothly via Discord
Phase 4: Live Cutover Readiness
    ↓ safe-mode flags resolved, submission path tested
Phase 5: Discord Enhancements
    ↓ polish: better embeds, status commands, proactive alerts
```

---

## Phase 1: Kill Dead Weight & Fix Boot

**Goal**: System boots cleanly with zero crash-loops.

| Step | Action | Verification |
|------|--------|-------------|
| 1.1 | `sudo systemctl stop scoutscholar-poller.service && sudo systemctl disable scoutscholar-poller.service` | `systemctl status` shows inactive/dead |
| 1.2 | `sudo rm /etc/systemd/system/scoutscholar-poller.service && sudo systemctl daemon-reload` | File gone, daemon-reload clean |
| 1.3 | `sudo systemctl enable scoutscholar-api.service` | `systemctl is-enabled` returns `enabled` |
| 1.4 | Delete `browser-use/telegram_poller.py` and `browser-use/tests/test_telegram_poller.py` | Files gone |
| 1.5 | Remove `telegram-poller` service from `docker-compose.yml` | `docker-compose config` validates |
| 1.6 | Create `browser-use/__init__.py` (empty) | File exists, imports work |
| 1.7 | Grep for any remaining `import telegram` or `from telegram` references; clean them | No hits |
| 1.8 | Restart API + Discord services; verify both `active (running)` for 5 min | No crash loops in journal |

**Exit criteria**: Both remaining services run stable. No systemd crash-loops. No Telegram references in codebase.

---

## Phase 2: Stabilize Core Pipeline

**Goal**: Mode flags coherent, env clean, pipeline runs one full cycle without errors.

### 2.1 Resolve mode flags

Current (contradictory):
```
SCOUTSCHOLAR_SAFE_MODE=true
SCOUTSCHOLAR_BUILD_MODE=true
SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED=true
AUTO_SUBMIT_ENABLED=true
```

Stabilization target (Phase 2-3):
```
SCOUTSCHOLAR_SAFE_MODE=true
SCOUTSCHOLAR_BUILD_MODE=false
SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED=false
AUTO_SUBMIT_ENABLED=false
```

Live cutover target (Phase 4):
```
SCOUTSCHOLAR_SAFE_MODE=false
SCOUTSCHOLAR_BUILD_MODE=false
SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED=true
AUTO_SUBMIT_ENABLED=true
```

**Flag semantics**:
- `SAFE_MODE=true`: supervisor discovers, qualifies, prepares — but never auto-submits. Human must approve every submission via Discord.
- `AUTO_SUBMIT_ENABLED=true` + `SAFE_MODE=false`: supervisor may auto-submit after Discord approval.
- `FINAL_SUBMIT_ENABLED=true`: the final "click submit" action is allowed (otherwise stops at staging).
- `BUILD_MODE=true`: openclaw_bridge alters behavior. Should be false in production.

**Code changes needed**:
- `supervisor.py` SUBMIT phase: check `SAFE_MODE` first; if true, skip auto-submit even if `AUTO_SUBMIT_ENABLED=true`
- `review_flow.py`: ensure Discord approval is required when `SAFE_MODE=true`
- `openclaw_bridge.py`: if `BUILD_MODE=false`, skip build-mode delivery callbacks

### 2.2 Fix DATABASE_URL overlap

Remove `DATABASE_URL` from `.env` (repo root). Canonical source is `scoutscholar.env` with the correct Unix socket path. API service already loads `scoutscholar.env` via systemd `EnvironmentFile`.

### 2.3 Add .gitignore enforcement

Required additions:
```gitignore
.env
scoutscholar.env
*.env.local
__pycache__/
*.pyc
.venv/
docker-data/
logs/
*.log
.vscode/
.idea/
.DS_Store
```

Then: `git rm --cached .env` if already tracked.

### 2.4 Fix DISCORD_DIRECT_CHANNEL_ID

Set `DISCORD_DIRECT_CHANNEL_ID=DISCORD_REVIEW_CHANNEL_ID` (same as review channel). Decision: direct/approval notifications go to the review channel so all action-needed items are in one place. Three-channel model:

| Channel | Purpose |
|---------|---------|
| **Review** | Review packets + urgent alerts (action-needed) |
| **Log** | System health, source runs, errors (informational) |
| **History** | Approved/denied archive (record-keeping) |

### 2.5 Run ops SQL maintenance

```bash
psql -d scoutscholar -f ops/sql/reclassify_dead_preps.sql
psql -d scoutscholar -f ops/sql/rebuild_preparation_states.sql
psql -d scoutscholar -f ops/sql/reset_stale_auth.sql
```

### 2.6 Run migrations and verify schema

```bash
cd /home/YOUR_USERNAME/Downloads/ScoutSSD/browser-use
python3 -c "from migrations import run_migrations; run_migrations()"
```

Verify: `schema_migrations` table shows all 12 migrations applied.

### 2.7 End-to-end supervisor test

Start supervisor in foreground, observe one full SCRAPE → QUALIFY → PREPARE → REVIEW cycle. Monitor for:
- Clean source queries, results stored
- Qualification runs, scores assigned
- Preps created, fields mapped
- No unhandled exceptions
- Discord notifications in correct channels

### 2.8 Fix errors discovered in 2.7

Intentionally open-ended. The full-cycle test will surface runtime errors. Each must be fixed before proceeding.

**Exit criteria**: `scoutscholar.env` has coherent flags. `DISCORD_DIRECT_CHANNEL_ID` differs from `DISCORD_CHANNEL_ID`. `.gitignore` covers secrets. Supervisor completes one full cycle without Python tracebacks.

---

## Phase 3: Richer Discord UX

**Goal**: Discord approval flow is richer, clearer, and uses proper channel routing.

### 3.1 Audit current Discord message flow

Map every message type: review packets, confirmations, status, errors, logs. Document channel target, format (plain vs embed), and interaction type (buttons vs text commands).

### 3.2 Fix channel routing

| Event | Target channel |
|-------|---------------|
| New review packet | `DISCORD_REVIEW_CHANNEL_ID` |
| Approved/denied confirmation | `DISCORD_HISTORY_CHANNEL_ID` |
| System health, source runs | `DISCORD_LOG_CHANNEL_ID` |
| Urgent: CAPTCHA/auth block | `DISCORD_DIRECT_CHANNEL_ID` |
| General broadcasts | `DISCORD_CHANNEL_ID` |

Audit `discord_client.py` and `review_flow.py` for all send/post calls. Verify each targets correct channel ID.

### 3.3 Enhanced review packet embeds

Review packets should include:
- Scholarship title, amount, deadline
- Qualification score and confidence
- Source name
- Field summary: X/Y fields filled, Z missing
- Essay indicator: draft attached or not
- Deadline urgency: "3 days left" prominent
- Color coding: green (high-fit), yellow (medium), red (deadline-soon/low-confidence)
- Direct link to application

Action: Update `discord_client.py` review-packet method to build rich Discord embeds.

### 3.4 Action buttons

Add Approve / Deny / Needs Edit buttons on review messages via Discord interactive components:
1. Discord poller receives button click via Gateway WS
2. Maps `custom_id` to action (approve/deny/edit)
3. Calls FastAPI endpoint or updates DB directly
4. Posts confirmation to history channel
5. Updates original message (remove buttons, show status)

### 3.5 Status command

`!status` returns pipeline summary: counts by state, blocked items, next deadline approaching.

### 3.6 Error alerts

CAPTCHA blocks, auth failures, and source failures post to log channel with actionable context (which scholarship, which step, what to do).

**Exit criteria**: Review packets arrive in review channel with embed + buttons. Approve/deny updates DB and moves to history. `!status` returns summary. Error alerts in log channel. No messages in wrong channels.

---

## Phase 4: Live Cutover Readiness

**Goal**: Pipeline proven stable in safe mode; ready to flip to live submission.

**Prerequisites**: Phases 1-3 complete and stable for at least one full day of unattended operation.

### 4.1 Verify pipeline stability

Confirm supervisor has completed multiple cycles without errors. Check journalctl for any recurring issues.

### 4.2 Verify review flow end-to-end

At least one scholarship reviewed via Discord (approve/deny).

### 4.3 Fix disabled source URLs

Update the 5 disabled source configs with correct URLs. Still leave disabled, but ready for future activation.

### 4.4 Flip mode flags

In `scoutscholar.env`:
```
SCOUTSCHOLAR_SAFE_MODE=false
SCOUTSCHOLAR_BUILD_MODE=false
SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED=true
AUTO_SUBMIT_ENABLED=true
```

### 4.5 Post-flip monitoring

Restart services. Watch for 30 minutes after first auto-submit attempt. Verify no crash-loops or error spikes.

**Exit criteria**: Supervisor completes at least one SUBMIT phase. At least one application submitted (or queued for human approval). Both services stable.

---

## Phase 5: Discord Enhancements (Optional Polish)

**Goal**: Smoother daily Discord operation.

| Enhancement | Detail |
|-------------|--------|
| Deadline urgency indicators | Color-coded embeds: red (<3 days), yellow (<1 week), green (>1 week) |
| Batch review | Approve/deny multiple scholarships at once |
| Source health dashboard | Periodic post to log channel showing source yield rates |
| Proactive alerts | Ping user when high-value deadline approaches |
| Reconnect resilience | Auto-reconnect on Discord WS gateway drop with exponential backoff (1s, 2s, 4s, 8s, max 60s) |

---

## 9. Mode Flag Resolution — Detailed

### 9.1 Current (broken)

```
SAFE_MODE=true + FINAL_SUBMIT_ENABLED=true + AUTO_SUBMIT_ENABLED=true
→ System says "be safe" AND "auto-submit" — contradictory
```

### 9.2 Stabilization (Phase 2-3)

```
SAFE_MODE=true + FINAL_SUBMIT_ENABLED=false + AUTO_SUBMIT_ENABLED=false
→ Discover, qualify, prepare — but never submit. Human reviews everything.
```

### 9.3 Live (Phase 4+)

```
SAFE_MODE=false + FINAL_SUBMIT_ENABLED=true + AUTO_SUBMIT_ENABLED=true
→ Full autonomous pipeline with Discord approval gate.
```

### 9.4 Code guard in supervisor.py

The SUBMIT phase must check flags in priority order:
```python
if os.getenv("SCOUTSCHOLAR_SAFE_MODE", "false") == "true":
    # Skip auto-submit regardless of other flags
    log("SAFE_MODE active — skipping auto-submit")
elif os.getenv("AUTO_SUBMIT_ENABLED", "false") == "true":
    if os.getenv("SCOUTSCHOLAR_FINAL_SUBMIT_ENABLED", "false") == "true":
        submit_application(prep)
    else:
        stage_application(prep)  # prepare but don't click submit
```

## 10. Discord Channel Routing — Detailed

Current IDs in `scoutscholar.env`:
```
DISCORD_CHANNEL_ID=DISCORD_CHANNEL_ID          # general
DISCORD_REVIEW_CHANNEL_ID=DISCORD_REVIEW_CHANNEL_ID   # review
DISCORD_LOG_CHANNEL_ID=DISCORD_LOG_CHANNEL_ID      # logs
DISCORD_HISTORY_CHANNEL_ID=DISCORD_HISTORY_CHANNEL_ID  # archive
DISCORD_DIRECT_CHANNEL_ID=DISCORD_CHANNEL_ID   # BUG: same as CHANNEL_ID
```

Fix: Set `DISCORD_DIRECT_CHANNEL_ID=DISCORD_REVIEW_CHANNEL_ID` (same as review channel). All action-needed items in one place.

## 11. Error Handling

| Error | Detection | Response | Notification |
|-------|-----------|----------|-------------|
| CAPTCHA encountered | solver returns unsolved | Mark `blocked_captcha` | Discord direct channel |
| Auth/session expired | HTTP 401/403 | Mark `reauth_required` | Discord log channel |
| Source zero-yield (3+) | source_success_rates low | Deprioritize source | Discord log channel |
| Supervisor crash | systemd Restart=always | Auto-restart after 10s | systemd journal |
| Discord WS disconnect | Connection closed | Reconnect w/ exp. backoff (max 60s) | Log reconnect |
| DB connection failure | psycopg2.OperationalError | Retry 3x @ 5s, then fail | Discord log channel |
| Essay grounding failure | `unsupported_claims_detected` | Do NOT promote; mark `needs_revision` | Supervisor cycle report |

## 12. Acceptance Criteria

1. **Boot**: Both systemd services (API + Discord) start and stay running after reboot
2. **Mode flags**: Single coherent mode — no contradictions
3. **Discord**: Review packets with embeds + buttons in correct channels; approve/deny works
4. **Pipeline**: At least one full SCRAPE → QUALIFY → PREPARE → REVIEW cycle completes without errors
5. **Secrets**: `.env` and `scoutscholar.env` git-ignored
6. **Dead code**: No Telegram references remain
7. **Live cutover** (Phase 4): At least one application submitted after Discord approval

## 13. Out of Scope

- Key rotation (single-user, .gitignore only)
- New source adapters for 5 disabled configs
- Dashboard redesign (Discord is control plane)
- Fact ledger / answer bank (covered by 2026-03-27 spec)
- CAPTCHA API key provisioning
- Test suite expansion (stabilize first)

## 14. Risks

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| Supervisor has hidden bugs exposed by clean boot | Medium | Medium | Phase 2 full cycle verification; ops SQL cleans stale state |
| Discord button interactions break on API changes | Low | Medium | Use stable Discord API v10; test in test channel first |
| Mode flag flip causes unexpected auto-submit | Low | High | SAFE_MODE=true blocks submit regardless of other flags; Phase 4 is manual flip |
| Source configs have broken URLs beyond 5 disabled | Medium | Low | Supervisor handles zero-yield; ops SQL reclassifies dead preps |
