# ScoutScholar Auth, Verified URL, And Essay Cutover Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add reusable authenticated source sessions, verified live application URLs, `research_ready` queueing, and a rewritten essay pipeline that uses your corpus for facts/stories/style instead of copying, then cut over with a one-time operational reset.

**Architecture:** Extend the existing Python `browser-use` service and Postgres schema instead of replacing the stack. Add a local session vault and source connection state, split scholarship navigation URLs into verified stages, move preparation readiness into honest states, and replace excerpt-stitching essays with a facts/stories/style pipeline plus overlap checks. The dashboard remains the control plane and gains source connection actions, verified-link indicators, and a separate `research_ready` queue.

**Tech Stack:** Python 3.14, FastAPI, asyncio, PostgreSQL 16, Next.js 14, React 18, TypeScript 5, Playwright, macOS Keychain CLI (`security`), pytest, Vitest

---

## File Map

### Backend runtime and schema

- Modify: `db/init.sql`
- Modify: `browser-use/main.py`
- Modify: `browser-use/repositories.py`
- Modify: `browser-use/supervisor.py`
- Modify: `browser-use/scraper.py`
- Modify: `browser-use/essay_engine.py`
- Modify: `browser-use/answer_bank.py`
- Modify: `browser-use/fact_ledger.py`
- Create: `browser-use/session_store.py`
- Create: `browser-use/url_resolver.py`
- Create: `browser-use/story_bank.py`
- Create: `browser-use/overlap_guard.py`
- Create: `browser-use/tests/test_session_store.py`
- Create: `browser-use/tests/test_url_resolver.py`
- Create: `browser-use/tests/test_story_bank.py`
- Create: `browser-use/tests/test_overlap_guard.py`

### Dashboard APIs and UI

- Modify: `dashboard/src/lib/types.ts`
- Modify: `dashboard/src/lib/queries.ts`
- Modify: `dashboard/src/lib/dashboard.ts`
- Modify: `dashboard/src/app/page.tsx`
- Modify: `dashboard/src/app/globals.css`
- Modify: `dashboard/src/components/dashboard-app.tsx`
- Modify: `dashboard/src/components/dashboard-shell.tsx`
- Modify: `dashboard/src/components/pipeline-panel.tsx`
- Modify: `dashboard/src/components/preparation-detail.tsx`
- Modify: `dashboard/src/components/review-queue-panel.tsx`
- Modify: `dashboard/src/components/opportunities-panel.tsx`
- Create: `dashboard/src/components/source-connections-panel.tsx`
- Create: `dashboard/src/app/api/sources/connect/route.ts`
- Create: `dashboard/src/app/api/sources/status/route.ts`
- Create: `dashboard/tests/url-status.test.ts`

### Operations and cutover

- Create: `scripts/reset_operational_data.sh`
- Modify: `QUICKSTART.md`

## Chunk 1: Authenticated Source Sessions

### Task 1: Add source connection state and encrypted session storage

**Files:**
- Modify: `db/init.sql`
- Create: `browser-use/session_store.py`
- Create: `browser-use/tests/test_session_store.py`

- [ ] **Step 1: Write the failing tests**

Create `browser-use/tests/test_session_store.py` covering:
- storing encrypted session blobs on disk
- loading them back correctly
- marking sessions expired/disconnected
- retrieving the Keychain-backed encryption key through an injectable interface for tests

- [ ] **Step 2: Run test to verify it fails**

Run: `cd browser-use && . ../.venv/bin/activate && pytest tests/test_session_store.py -q`
Expected: FAIL because `session_store.py` and schema support do not exist

- [ ] **Step 3: Implement schema and store**

Add a new table in `db/init.sql`:
- `source_connections`
  - `source_name`
  - `status`
  - `session_path`
  - `connected_at`
  - `expires_at`
  - `last_verified_at`
  - `last_error`

Implement `browser-use/session_store.py` with:
- local encrypted session file storage under `docker-data/browser-use/sessions/`
- macOS Keychain key retrieval via `security find-generic-password` / `security add-generic-password`
- test-mode injectable key provider

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd browser-use && . ../.venv/bin/activate && pytest tests/test_session_store.py -q`
Expected: PASS

### Task 2: Add connect-source API and visible local login flow

**Files:**
- Modify: `browser-use/main.py`
- Modify: `browser-use/repositories.py`
- Modify: `browser-use/scraper.py`
- Create: `dashboard/src/app/api/sources/connect/route.ts`
- Create: `dashboard/src/app/api/sources/status/route.ts`
- Create: `dashboard/src/components/source-connections-panel.tsx`

- [ ] **Step 1: Write failing backend/dashboard tests where practical**

Add tests for:
- source connection status mapping
- connect route request validation
- session status appearing in dashboard query payloads

- [ ] **Step 2: Run tests to verify they fail**

Run:
- `cd dashboard && npm test`
- `cd browser-use && . ../.venv/bin/activate && pytest tests -q`
Expected: new tests fail because source connection routes/components are missing

- [ ] **Step 3: Implement minimal connect flow**

Add backend behavior:
- `POST /sources/connect` with `source`
- launches a visible Playwright/Chromium window locally for manual login
- saves storage/session state through `session_store.py`
- updates `source_connections`

Add dashboard behavior:
- source connection panel
- status badges: `connected`, `reauth_required`, `never_connected`, `expired`
- connect/reconnect button per source

- [ ] **Step 4: Verify end-to-end**

Run:
- `curl -s http://localhost:8001/sources/status | jq .`
- `curl -s http://localhost:3001/api/sources/status | jq .`
Expected: valid JSON status payloads and dashboard render path present

## Chunk 2: Verified URL Pipeline And Honest Queue States

### Task 3: Split scholarship URLs into validated stages

**Files:**
- Modify: `db/init.sql`
- Create: `browser-use/url_resolver.py`
- Create: `browser-use/tests/test_url_resolver.py`
- Modify: `browser-use/repositories.py`
- Modify: `browser-use/scraper.py`

- [ ] **Step 1: Write failing URL resolver tests**

Cover:
- canonicalizing listing/detail/application URLs
- marking dead URLs
- preserving last verified live URL
- returning `research_ready` when prep exists but no verified application path exists

- [ ] **Step 2: Run test to verify it fails**

Run: `cd browser-use && . ../.venv/bin/activate && pytest tests/test_url_resolver.py -q`
Expected: FAIL because resolver and schema columns do not exist

- [ ] **Step 3: Implement URL model**

Add columns/tables needed for:
- `listing_url`
- `detail_url`
- `application_url`
- `verified_live_url`
- `url_status`
- `url_last_checked_at`

Implement `url_resolver.py` to:
- probe candidate URLs
- follow redirects
- detect `404`/dead pages
- persist verified targets

- [ ] **Step 4: Rewire scraper persistence**

Update scraper/repositories so model output no longer directly becomes the dashboard’s open-live-form URL without verification.

- [ ] **Step 5: Run tests**

Run: `cd browser-use && . ../.venv/bin/activate && pytest tests/test_url_resolver.py -q`
Expected: PASS

### Task 4: Add `research_ready` queueing and dashboard separation

**Files:**
- Modify: `browser-use/supervisor.py`
- Modify: `dashboard/src/lib/types.ts`
- Modify: `dashboard/src/lib/queries.ts`
- Modify: `dashboard/src/components/dashboard-app.tsx`
- Modify: `dashboard/src/components/review-queue-panel.tsx`
- Modify: `dashboard/src/components/preparation-detail.tsx`
- Modify: `dashboard/src/components/opportunities-panel.tsx`

- [ ] **Step 1: Write failing tests for status mapping**

Add tests that cover:
- `ready_for_review` requires verified live URL
- `research_ready` when prep is otherwise complete but URL is unverified
- blocked states remain separate

- [ ] **Step 2: Run tests to verify they fail**

Run:
- `cd browser-use && . ../.venv/bin/activate && pytest tests -q`
- `cd dashboard && npm test`

- [ ] **Step 3: Implement status changes**

Update supervisor readiness logic and dashboard queries/types to support:
- `research_ready`
- separate ready and research queues
- verified-link badge and URL status in detail view

- [ ] **Step 4: Verify live API shape**

Run:
- `curl -s http://localhost:3001/api/overview | jq .`
Expected: payload includes separate `reviewQueue` and `researchReadyQueue` (or equivalent state grouping)

## Chunk 3: Essay Pipeline Rewrite

### Task 5: Build story bank and overlap guard

**Files:**
- Create: `browser-use/story_bank.py`
- Create: `browser-use/overlap_guard.py`
- Create: `browser-use/tests/test_story_bank.py`
- Create: `browser-use/tests/test_overlap_guard.py`

- [ ] **Step 1: Write the failing tests**

Story bank tests:
- extract reusable life episodes without copying whole essay paragraphs
- keep provenance per story

Overlap guard tests:
- low overlap passes
- medium overlap flags
- high overlap blocks

- [ ] **Step 2: Run tests to verify they fail**

Run:
- `cd browser-use && . ../.venv/bin/activate && pytest tests/test_story_bank.py -q`
- `cd browser-use && . ../.venv/bin/activate && pytest tests/test_overlap_guard.py -q`

- [ ] **Step 3: Implement minimal modules**

Create:
- `story_bank.py` to extract compact story records from essay corpus
- `overlap_guard.py` to compute sentence/phrase overlap against original essays

- [ ] **Step 4: Run tests**

Run: `cd browser-use && . ../.venv/bin/activate && pytest tests/test_story_bank.py tests/test_overlap_guard.py -q`
Expected: PASS

### Task 6: Rewrite essay generation around facts, stories, and style

**Files:**
- Modify: `browser-use/answer_bank.py`
- Modify: `browser-use/essay_engine.py`
- Modify: `browser-use/supervisor.py`
- Modify: `browser-use/tests/test_essay_engine.py`

- [ ] **Step 1: Write failing essay-engine tests**

Add tests for:
- style guidance without verbatim paragraph copying
- prompt-sensitive story selection
- overlap score emission
- blocking drafts when overlap exceeds threshold

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd browser-use && . ../.venv/bin/activate && pytest tests/test_essay_engine.py -q`

- [ ] **Step 3: Implement the rewrite**

Change the essay pipeline to:
- derive style statistics/reference features from essays
- derive story records separately
- generate new prose from facts + story beats
- run overlap check before saving draft
- persist overlap metadata and provenance into draft/preparation metadata

- [ ] **Step 4: Verify tests**

Run: `cd browser-use && . ../.venv/bin/activate && pytest tests/test_essay_engine.py -q`
Expected: PASS

## Chunk 4: Cutover Reset And Live Verification

### Task 7: Add one-time operational reset and fresh rehydration

**Files:**
- Create: `scripts/reset_operational_data.sh`
- Modify: `QUICKSTART.md`

- [ ] **Step 1: Write the reset script**

Script should clear:
- scholarships
- application_preparations
- application_fields
- drafts
- review_events
- source_tracking
- browser_runs
- system_events

Do not clear:
- Obsidian source files
- code
- source configs

- [ ] **Step 2: Dry-run review**

Run: `sed -n '1,220p' scripts/reset_operational_data.sh`
Expected: script only targets operational tables/data

- [ ] **Step 3: Execute cutover reset**

Run: `bash scripts/reset_operational_data.sh`
Expected: operational data cleared successfully

- [ ] **Step 4: Restart services and verify autonomous repopulation**

Run:
- restart browser-use and dashboard
- `curl -s http://localhost:8001/health | jq .`
- `curl -s http://localhost:8001/supervisor/status | jq .`
- `curl -s http://localhost:3001/api/overview | jq .`

Expected:
- services healthy
- new discovery events appear
- scholarships repopulate
- ready/research/blocked queues reflect the new pipeline
- verified-link statuses and source connection states are present

Plan complete and saved to `docs/superpowers/plans/2026-03-27-scoutscholar-auth-url-essay-cutover-plan.md`. Ready to execute.
