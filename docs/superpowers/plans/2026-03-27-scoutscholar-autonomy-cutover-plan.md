# ScoutScholar Autonomy Cutover Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rebuild ScoutScholar into a continuously running, autonomy-first scholarship system that can safely discover, verify, prepare, and stage legitimate scholarships for fast deadline-first human approval without surfacing fake or generic listing-page opportunities.

**Architecture:** Preserve the useful profile, fact, answer-bank, essay, preparation, and dashboard foundations already present in the repo. Replace the broken trust chain by introducing canonical application-target verification, provenance-backed readiness rules, a single orchestration path, and a dashboard built around approval queues instead of raw scholarship URLs. The cutover should pause automation, rebuild the verification and approval path, prove behavior end-to-end, then reset operational data before relaunch.

**Tech Stack:** Python 3.11, FastAPI, asyncio, PostgreSQL 16, Next.js 14, React 18, TypeScript 5, Docker Compose, pytest, Vitest

---

## File Map

### Reuse and strengthen existing backend modules

- Modify: `browser-use/supervisor.py`
- Modify: `browser-use/repositories.py`
- Modify: `browser-use/main.py`
- Modify: `browser-use/scraper.py`
- Modify: `browser-use/application_prep.py`
- Modify: `browser-use/qualification.py`
- Modify: `browser-use/submitter.py`
- Modify: `db/init.sql`
- Modify: `db/ensure_schema.py`

### New backend modules for verification and application targeting

- Create: `browser-use/application_targets.py`
- Create: `browser-use/source_verification.py`
- Create: `browser-use/tests/test_application_targets.py`
- Create: `browser-use/tests/test_source_verification.py`

### Dashboard and API cutover

- Modify: `dashboard/src/lib/types.ts`
- Modify: `dashboard/src/lib/queries.ts`
- Modify: `dashboard/src/components/opportunities-panel.tsx`
- Modify: `dashboard/src/components/preparation-detail.tsx`
- Modify: `dashboard/src/components/dashboard-app.tsx`
- Modify: `dashboard/src/app/api/actions/route.ts`
- Modify: `dashboard/src/app/api/sources/connect/route.ts`
- Modify: `dashboard/tests/queries.test.ts`

### Workflow and operations cutover

- Modify: `n8n-workflows/daily_discovery.json`
- Modify: `n8n-workflows/auto_submit_queue.json`
- Modify: `docker-compose.yml`
- Modify: `QUICKSTART.md`
- Modify: `scripts/reset_operational_data.sh`

### Verification artifacts

- Modify: `browser-use/tests/test_supervisor.py`
- Modify: `browser-use/tests/test_scraper.py`
- Create: `docs/superpowers/specs/2026-03-27-scoutscholar-autonomy-cutover-verification.md`

## Chunk 1: Stop Fake Scholarships At The Trust Boundary

### Task 1: Add canonical application-target modeling and failing tests

**Files:**
- Create: `browser-use/application_targets.py`
- Create: `browser-use/tests/test_application_targets.py`
- Modify: `db/init.sql`

- [ ] **Step 1: Write the failing tests for URL classification**

Create `browser-use/tests/test_application_targets.py` covering:

- listing page stays `listing`, not `verified`
- aggregator detail page stays `detail`, not `verified_applyable`
- true application form becomes `verified_applyable`
- login wall becomes `login_required`
- closed/dead page becomes `closed` or `dead`
- repeated generic URLs across many titles are marked suspicious

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd browser-use && python3 -m pytest tests/test_application_targets.py -q`
Expected: FAIL because the target-classification module does not exist yet

- [ ] **Step 3: Add schema support for canonical targets**

Update `db/init.sql` to add columns and/or a dedicated table for:

- canonical application target URL
- target kind
- sponsor identity
- verification evidence summary
- suspicious-source flags
- last verification outcome

Keep backward compatibility with `listing_url`, `detail_url`, `application_url`, and `verified_live_url` so the cutover is incremental.

- [ ] **Step 4: Implement minimal classification code**

Create `browser-use/application_targets.py` with pure helpers that:

- normalize candidate URLs
- classify URL roles
- choose a canonical target only when evidence is sufficient
- reject listing-page fallbacks as verified targets

- [ ] **Step 5: Run the tests to verify they pass**

Run: `cd browser-use && python3 -m pytest tests/test_application_targets.py -q`
Expected: PASS

### Task 2: Replace HTTP-200 verification with evidence-based verification

**Files:**
- Create: `browser-use/source_verification.py`
- Create: `browser-use/tests/test_source_verification.py`
- Modify: `browser-use/supervisor.py`
- Modify: `browser-use/repositories.py`

- [ ] **Step 1: Write the failing verification tests**

Create `browser-use/tests/test_source_verification.py` covering:

- generic Scholarships360 category page must not become `verified`
- Fastweb directory page must not become submit-ready
- sponsor outbound link resolution produces canonical target
- live form evidence produces `verified_applyable`
- unknown pages remain `research_needed`

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd browser-use && python3 -m pytest tests/test_source_verification.py -q`
Expected: FAIL because the new verifier does not exist yet

- [ ] **Step 3: Implement minimal verifier**

Create `browser-use/source_verification.py` to:

- fetch and inspect candidate pages
- detect listing/detail/form/login/closed states
- follow outbound links when appropriate
- record evidence without inflating trust

Update `browser-use/supervisor.py` so `verify_application_url()` uses this module and only promotes to a verified target when the verifier explicitly says so.

Update `browser-use/repositories.py` so persisted URL state reflects canonical-target decisions instead of naive fallbacks.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd browser-use && python3 -m pytest tests/test_source_verification.py tests/test_supervisor.py -q`
Expected: PASS

- [ ] **Step 5: Add a regression check against the live bug pattern**

Add a test fixture demonstrating that multiple scholarship titles sharing the same aggregator category URL remain unverified and are flagged for additional research.

## Chunk 2: Preserve Autonomy While Making Readiness Honest

### Task 3: Rework readiness, blocker, and approval semantics

**Files:**
- Modify: `browser-use/application_prep.py`
- Modify: `browser-use/supervisor.py`
- Modify: `dashboard/src/lib/queries.ts`
- Modify: `dashboard/src/lib/types.ts`
- Modify: `browser-use/tests/test_application_prep.py`
- Modify: `dashboard/tests/queries.test.ts`

- [ ] **Step 1: Write the failing readiness tests**

Extend tests so that:

- no item becomes `ready_for_review` without a verified canonical target
- no-essay fully grounded items can become batch-approvable
- essay-bearing items always require individual approval
- missing or inferred fields push items into `ready_except_for_x` style blockers

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd browser-use && python3 -m pytest tests/test_application_prep.py -q`
Run: `cd dashboard && npm test -- tests/queries.test.ts`
Expected: FAIL because the current status model is too shallow

- [ ] **Step 3: Implement minimal status changes**

Update backend readiness logic to encode:

- `research_ready`
- `ready_for_review`
- `batch_approvable`
- `blocked_action_needed`
- explicit blocker categories
- inferred-field review markers

Update `dashboard/src/lib/queries.ts` and `dashboard/src/lib/types.ts` to expose those states cleanly.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd browser-use && python3 -m pytest tests/test_application_prep.py -q`
Run: `cd dashboard && npm test`
Expected: PASS

### Task 4: Make manual review durable and provenance-aware

**Files:**
- Modify: `browser-use/repositories.py`
- Modify: `dashboard/src/app/api/actions/route.ts`
- Modify: `dashboard/src/lib/queries.ts`

- [ ] **Step 1: Write the failing durability tests**

Add tests proving that:

- manual field edits are not deleted on supervisor refresh
- inferred-field verification markers survive refresh
- essay/manual review decisions are stored distinctly from regenerated artifacts

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd browser-use && python3 -m pytest tests/test_supervisor.py -q`
Expected: FAIL because refresh currently replaces fields wholesale

- [ ] **Step 3: Implement minimal persistence changes**

Change the field-write path so the supervisor only updates automation-owned fields and preserves human-reviewed overrides.

Update the dashboard action handlers to mark explicit provenance such as:

- `fact_ledger`
- `essay_inference`
- `human_verified`
- `human_override`

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd browser-use && python3 -m pytest tests/test_supervisor.py -q`
Expected: PASS

## Chunk 3: Cut The System Over To One Real Submission Path

### Task 5: Remove schema drift between supervisor and n8n

**Files:**
- Modify: `n8n-workflows/daily_discovery.json`
- Modify: `n8n-workflows/auto_submit_queue.json`
- Modify: `browser-use/main.py`
- Modify: `browser-use/supervisor.py`

- [ ] **Step 1: Write failing regression tests for submission URL selection**

Add tests proving that:

- auto-submit never uses `source_url` when a canonical verified target exists
- submission is refused when only listing/detail URLs exist
- legacy `url`-column assumptions are no longer required

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd browser-use && python3 -m pytest tests/test_supervisor.py tests/test_scraper.py -q`
Expected: FAIL because current workflows and submit path still use the wrong URLs

- [ ] **Step 3: Implement the minimal orchestration cutover**

Update `n8n-workflows/daily_discovery.json` so it no longer writes directly into the legacy `scholarships.url` path.

Update `n8n-workflows/auto_submit_queue.json` and `browser-use/main.py` so submission pulls only from the verified canonical target and refuses unsafe fallbacks.

Keep `n8n` only where it still contributes bounded work; the supervisor remains the canonical owner of discovery/preparation state.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd browser-use && python3 -m pytest tests/test_supervisor.py tests/test_scraper.py -q`
Expected: PASS

### Task 6: Restore persistent-session autonomy without global deadlock

**Files:**
- Modify: `browser-use/supervisor.py`
- Modify: `dashboard/src/app/api/sources/connect/route.ts`
- Modify: `docker-compose.yml`

- [ ] **Step 1: Write the failing auth-gate tests**

Add tests proving that:

- one disconnected source does not freeze unrelated discovery/preparation work
- login-required items remain queued with blockers
- source-connect status appears accurately in the dashboard

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd browser-use && python3 -m pytest tests/test_supervisor.py -q`
Expected: FAIL because current auth gating blocks the whole system on Fastweb

- [ ] **Step 3: Implement minimal auth-gate changes**

Change `browser-use/supervisor.py` so source-specific auth issues block only the affected source or preparations.

Update `dashboard/src/app/api/sources/connect/route.ts` to surface real session-state information instead of the hardcoded 503 placeholder.

Update `docker-compose.yml` so dashboard and browser-use URL wiring is explicit and correct.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd browser-use && python3 -m pytest tests/test_supervisor.py -q`
Expected: PASS

## Chunk 4: Rebuild The Dashboard Around Fast Approval

### Task 7: Replace multi-link confusion with one canonical action

**Files:**
- Modify: `dashboard/src/components/preparation-detail.tsx`
- Modify: `dashboard/src/components/opportunities-panel.tsx`
- Modify: `dashboard/src/components/dashboard-app.tsx`
- Modify: `dashboard/src/lib/types.ts`
- Modify: `dashboard/tests/queries.test.ts`

- [ ] **Step 1: Write the failing dashboard tests**

Cover:

- only one primary application CTA is shown
- evidence/provenance lives behind secondary UI
- batch-approvable no-essay items are clearly separated
- essay-bearing items require individual review state
- urgent/deadline-first ordering is preserved

- [ ] **Step 2: Run the tests to verify they fail**

Run: `cd dashboard && npm test`
Expected: FAIL because current UI exposes multiple raw URLs and lacks queue semantics

- [ ] **Step 3: Implement minimal dashboard cutover**

Update the dashboard so each card shows:

- verified sponsor identity
- canonical application target
- deadline urgency
- fit summary
- blocker summary
- provenance and browser evidence drawer

Keep the UI simple and operational, not decorative.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `cd dashboard && npm test`
Expected: PASS

## Chunk 5: Prove The Rebuild Works Before Relauch

### Task 8: Add end-to-end verification script and relaunch checklist

**Files:**
- Create: `docs/superpowers/specs/2026-03-27-scoutscholar-autonomy-cutover-verification.md`
- Modify: `QUICKSTART.md`
- Modify: `scripts/reset_operational_data.sh`

- [ ] **Step 1: Write the verification checklist**

Create `docs/superpowers/specs/2026-03-27-scoutscholar-autonomy-cutover-verification.md` with exact end-to-end checks for:

- discovering from an aggregator without trusting it
- resolving a real application target
- preparing a no-essay item into the batch lane
- preparing an essay item into the individual-approval lane
- parking a blocker into `ready except for X`
- refusing unsafe submit URLs

- [ ] **Step 2: Update operational docs**

Update `QUICKSTART.md` with the new control flow:

- continuous supervisor
- source-specific auth
- canonical target verification
- approval lanes
- reset timing after cutover

- [ ] **Step 3: Tighten reset behavior**

Update `scripts/reset_operational_data.sh` so it clearly resets operational state while preserving the Obsidian truth corpus and any pre-approved documents outside the runtime session directories.

- [ ] **Step 4: Run the full verification commands**

Run:

- `cd browser-use && python3 -m pytest -q`
- `cd dashboard && npm test`
- targeted manual DB queries validating no generic category page is marked submit-ready

Expected:

- test suites pass
- live DB checks show no false verified aggregators
- dashboard queues reflect the new semantics

- [ ] **Step 5: Reset operational data only after verification passes**

Run: `/Volumes/Neural/ScoutSSD/scripts/reset_operational_data.sh`
Expected: operational tables and runtime sessions are cleared; profile and essay corpus remain intact

- [ ] **Step 6: Relaunch automation in controlled order**

Run:

- start Postgres
- start browser-use
- start dashboard
- start `n8n` only after the canonical path is confirmed

Expected: the system repopulates from clean state using the new verification rules
