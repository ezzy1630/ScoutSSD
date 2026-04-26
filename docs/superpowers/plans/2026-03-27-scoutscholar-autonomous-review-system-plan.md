# ScoutScholar Autonomous Review System Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the current timer-driven prototype with a continuously running, dashboard-first scholarship discovery and preparation system that qualifies opportunities, builds grounded application prep artifacts, and presents a live review queue for final human approval.

**Architecture:** Add a Python supervisor inside the existing `browser-use` service to own continuous discovery, qualification, fact extraction, answer-bank generation, grounded essay drafting, and application preparation state. Expand PostgreSQL to store preparations, field provenance, blockers, facts, and answer-bank records. Rebuild the Next.js dashboard into a live operator console backed by new API routes over the richer schema while keeping existing Docker services usable.

**Tech Stack:** Python 3.11, FastAPI, asyncio, PostgreSQL 16, Next.js 14, React 18, TypeScript 5, Docker Compose, pytest, Vitest

---

## File Map

### Python backend and supervisor

- Modify: `browser-use/main.py`
- Modify: `browser-use/scraper.py`
- Modify: `browser-use/submitter.py`
- Modify: `browser-use/requirements.txt`
- Create: `browser-use/db.py`
- Create: `browser-use/repositories.py`
- Create: `browser-use/profile_loader.py`
- Create: `browser-use/fact_ledger.py`
- Create: `browser-use/answer_bank.py`
- Create: `browser-use/qualification.py`
- Create: `browser-use/essay_engine.py`
- Create: `browser-use/application_prep.py`
- Create: `browser-use/supervisor.py`
- Create: `browser-use/portal_adapters/__init__.py`
- Create: `browser-use/portal_adapters/base.py`
- Create: `browser-use/portal_adapters/fastweb.py`
- Create: `browser-use/portal_adapters/scholarships360.py`
- Create: `browser-use/tests/test_fact_ledger.py`
- Create: `browser-use/tests/test_answer_bank.py`
- Create: `browser-use/tests/test_qualification.py`
- Create: `browser-use/tests/test_essay_engine.py`
- Create: `browser-use/tests/test_application_prep.py`
- Create: `browser-use/tests/test_supervisor.py`

### Database and data migration

- Modify: `db/init.sql`
- Create: `db/ensure_schema.py`

### Dashboard backend

- Modify: `dashboard/package.json`
- Create: `dashboard/vitest.config.ts`
- Create: `dashboard/src/lib/types.ts`
- Create: `dashboard/src/lib/format.ts`
- Create: `dashboard/src/lib/queries.ts`
- Modify: `dashboard/src/lib/db.ts`
- Create: `dashboard/src/app/api/overview/route.ts`
- Create: `dashboard/src/app/api/preparations/route.ts`
- Create: `dashboard/src/app/api/preparations/[id]/route.ts`
- Create: `dashboard/src/app/api/actions/route.ts`
- Modify: `dashboard/src/app/api/stats/route.ts`
- Modify: `dashboard/src/app/api/scholarships/route.ts`
- Create: `dashboard/tests/format.test.ts`
- Create: `dashboard/tests/queries.test.ts`

### Dashboard UI

- Modify: `dashboard/src/app/page.tsx`
- Modify: `dashboard/src/app/globals.css`
- Create: `dashboard/src/components/dashboard-shell.tsx`
- Create: `dashboard/src/components/pipeline-panel.tsx`
- Create: `dashboard/src/components/opportunities-panel.tsx`
- Create: `dashboard/src/components/review-panel.tsx`
- Create: `dashboard/src/components/blocked-panel.tsx`
- Create: `dashboard/src/components/preparation-detail.tsx`
- Create: `dashboard/src/components/system-feed.tsx`

### Config, runtime, docs

- Modify: `docker-compose.yml`
- Modify: `QUICKSTART.md`
- Modify: `scripts/start.sh`
- Modify: `source_configs/fastweb.json`
- Modify: `source_configs/*.json` as needed for login/session metadata
- Create: `source_configs/fastweb_portal.json` only if portal-specific separation is needed

## Chunk 1: Expand The Operational Schema

### Task 1: Add new tables and safe constraints for autonomous prep

**Files:**
- Modify: `db/init.sql`
- Create: `db/ensure_schema.py`
- Test: `browser-use/tests/test_application_prep.py`

- [ ] **Step 1: Write the failing schema expectations test**

Create `browser-use/tests/test_application_prep.py` with tests that assert the SQL schema helper creates or expects these tables and invariants:

- `application_preparations`
- `application_fields`
- `review_events`
- `browser_runs`
- `fact_ledger`
- `answer_bank_entries`
- `system_events`

Also assert:

- `drafts` supports multiple versions cleanly
- `rate_limits` inserts require `platform`
- preparations can represent blocked reasons and readiness state

- [ ] **Step 2: Run test to verify it fails**

Run: `cd browser-use && pytest tests/test_application_prep.py -q`
Expected: FAIL because helper/schema does not exist yet

- [ ] **Step 3: Implement schema changes**

Update `db/init.sql` to add:

- preparation lifecycle table
- field provenance table
- browser run table
- review event table
- fact ledger table
- answer bank table
- system events table
- indexes for status, priority, deadlines, blockers

Create `db/ensure_schema.py` to apply missing tables/indexes safely against an existing database without wiping current data.

- [ ] **Step 4: Run schema test to verify it passes**

Run: `cd browser-use && pytest tests/test_application_prep.py -q`
Expected: PASS

- [ ] **Step 5: Apply schema locally**

Run: `python3 db/ensure_schema.py`
Expected: script exits `0` and prints applied/no-op statements

## Chunk 2: Build Fact Extraction, Qualification, And Grounded Drafting

### Task 2: Build profile parsing and fact ledger generation

**Files:**
- Create: `browser-use/profile_loader.py`
- Create: `browser-use/fact_ledger.py`
- Create: `browser-use/tests/test_fact_ledger.py`

- [ ] **Step 1: Write the failing fact extraction tests**

Create `browser-use/tests/test_fact_ledger.py` covering:

- extraction of structured facts from `obsidian-vault/00-Profile/profile-summary.md`
- preservation of provenance references
- normalization of major, school, citizenship, GPA, work history, leadership, financial context
- no fabricated fields when source text is missing

- [ ] **Step 2: Run test to verify it fails**

Run: `cd browser-use && pytest tests/test_fact_ledger.py -q`
Expected: FAIL because extraction modules do not exist

- [ ] **Step 3: Implement minimal fact extraction**

Create:

- `profile_loader.py` to load markdown and frontmatter
- `fact_ledger.py` to emit normalized fact records with source references

Keep the first pass deterministic:

- parse frontmatter first
- parse known headings second
- attach provenance snippets and confidence

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd browser-use && pytest tests/test_fact_ledger.py -q`
Expected: PASS

### Task 3: Build answer-bank generation from existing essays

**Files:**
- Create: `browser-use/answer_bank.py`
- Create: `browser-use/tests/test_answer_bank.py`

- [ ] **Step 1: Write the failing answer-bank tests**

Cover:

- loading essays from `obsidian-vault/01-Essays`
- theme classification into categories like `why_cs`, `leadership`, `adversity`, `community`, `financial_need`
- storing reusable excerpts with provenance
- excluding empty or malformed essay files

- [ ] **Step 2: Run test to verify it fails**

Run: `cd browser-use && pytest tests/test_answer_bank.py -q`
Expected: FAIL because module does not exist

- [ ] **Step 3: Implement answer bank**

Create deterministic theme mapping using prompt titles + heading/text heuristics.
Store short reusable blocks with linked source files and tags.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd browser-use && pytest tests/test_answer_bank.py -q`
Expected: PASS

### Task 4: Build qualification and expected-value scoring

**Files:**
- Create: `browser-use/qualification.py`
- Create: `browser-use/tests/test_qualification.py`

- [ ] **Step 1: Write the failing qualification tests**

Cover:

- hard filtering for undergrad/current student/U.S. citizen/STEM fit
- ranking using deadline urgency, trust, effort, autofillability, amount, and chance-of-winning proxy
- bucket assignment into `tier_a`, `tier_b`, `tier_c`
- unknown eligibility becoming review-needed instead of auto-qualified

- [ ] **Step 2: Run test to verify it fails**

Run: `cd browser-use && pytest tests/test_qualification.py -q`
Expected: FAIL because module does not exist

- [ ] **Step 3: Implement qualification engine**

Create a deterministic scoring engine with:

- explicit hard filters
- normalized score components
- priority score
- portfolio tier assignment

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd browser-use && pytest tests/test_qualification.py -q`
Expected: PASS

### Task 5: Build grounded essay generation and truth checks

**Files:**
- Create: `browser-use/essay_engine.py`
- Create: `browser-use/tests/test_essay_engine.py`

- [ ] **Step 1: Write the failing essay engine tests**

Cover:

- prompt classification
- retrieval of matching facts and answer-bank entries
- generation of grounded outline data structure
- rejection/flagging of unsupported claims
- readiness state assignment

- [ ] **Step 2: Run test to verify it fails**

Run: `cd browser-use && pytest tests/test_essay_engine.py -q`
Expected: FAIL because module does not exist

- [ ] **Step 3: Implement minimal essay engine**

Create:

- deterministic retrieval and outline builder
- local-model draft hook using existing AI cascade
- truth-check pass that flags claims not supported by fact or answer-bank provenance

Do not overbuild revision workflows in this task.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd browser-use && pytest tests/test_essay_engine.py -q`
Expected: PASS

## Chunk 3: Continuous Supervisor And Application Preparation

### Task 6: Build application preparation records and field provenance

**Files:**
- Create: `browser-use/application_prep.py`
- Create: `browser-use/repositories.py`
- Create: `browser-use/db.py`
- Create: `browser-use/tests/test_application_prep.py`

- [ ] **Step 1: Extend the failing application prep tests**

Add tests for:

- creating/updating a preparation record from a scholarship row
- creating field rows with provenance and confidence
- marking blockers when required values are missing
- promoting a preparation to `ready_for_review` only when summary criteria are met

- [ ] **Step 2: Run test to verify it fails**

Run: `cd browser-use && pytest tests/test_application_prep.py -q`
Expected: FAIL on missing repository and service behavior

- [ ] **Step 3: Implement repositories and preparation service**

Create focused data-access functions in `repositories.py` and orchestration logic in `application_prep.py`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd browser-use && pytest tests/test_application_prep.py -q`
Expected: PASS

### Task 7: Build the continuous supervisor loop

**Files:**
- Create: `browser-use/supervisor.py`
- Modify: `browser-use/main.py`
- Create: `browser-use/tests/test_supervisor.py`

- [ ] **Step 1: Write the failing supervisor tests**

Cover:

- source freshness selecting discovery work
- qualified scholarships selecting preparation work
- blocked items not being retried blindly
- local model unavailability degrading gracefully
- event logging for actions taken

- [ ] **Step 2: Run test to verify it fails**

Run: `cd browser-use && pytest tests/test_supervisor.py -q`
Expected: FAIL because supervisor does not exist

- [ ] **Step 3: Implement supervisor**

Create `supervisor.py` with:

- state inspection
- constrained action selection
- bounded work execution
- event logging
- sleep loop

Modify `main.py` so the FastAPI service starts the supervisor in the background on startup and exposes read-only endpoints for:

- current supervisor status
- recent system events
- preparation queue summary

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd browser-use && pytest tests/test_supervisor.py -q`
Expected: PASS

### Task 8: Improve scraping, portal adapters, and preparation hooks

**Files:**
- Modify: `browser-use/scraper.py`
- Modify: `browser-use/submitter.py`
- Create: `browser-use/portal_adapters/base.py`
- Create: `browser-use/portal_adapters/fastweb.py`
- Create: `browser-use/portal_adapters/scholarships360.py`
- Modify: `source_configs/fastweb.json`
- Modify: other `source_configs/*.json` as needed

- [ ] **Step 1: Write the failing integration-oriented tests**

Add or extend tests to cover:

- source config routing to adapter vs generic scrape
- logged-in portal metadata handling
- preparation stub generation for easy-apply scholarships
- no final-submit click in submitter flow

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd browser-use && pytest tests/test_supervisor.py tests/test_application_prep.py -q`
Expected: FAIL on adapter-specific expectations

- [ ] **Step 3: Implement portal adapter layer**

Build a base adapter contract and at least:

- `FastwebAdapter`
- `Scholarships360Adapter`

Update scraper/submitter to:

- use adapter metadata
- persist screenshots
- save browser run state
- create preparation artifacts rather than only scholarship rows

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd browser-use && pytest -q`
Expected: PASS

## Chunk 4: Dashboard APIs And Testable Query Layer

### Task 9: Add dashboard test tooling and shared query layer

**Files:**
- Modify: `dashboard/package.json`
- Create: `dashboard/vitest.config.ts`
- Create: `dashboard/src/lib/types.ts`
- Create: `dashboard/src/lib/format.ts`
- Create: `dashboard/src/lib/queries.ts`
- Create: `dashboard/tests/format.test.ts`
- Create: `dashboard/tests/queries.test.ts`

- [ ] **Step 1: Write the failing dashboard tests**

Create tests for:

- formatting helpers used by the dashboard
- query-to-view-model mapping for preparations, blockers, and overview summaries

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd dashboard && npm test`
Expected: FAIL because no test script/tooling exists yet

- [ ] **Step 3: Add Vitest and implement helpers**

Update `package.json` to include:

- `test`
- `test:watch`

Add Vitest config and implement shared helper modules.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd dashboard && npm test`
Expected: PASS

### Task 10: Build new dashboard API routes

**Files:**
- Create: `dashboard/src/app/api/overview/route.ts`
- Create: `dashboard/src/app/api/preparations/route.ts`
- Create: `dashboard/src/app/api/preparations/[id]/route.ts`
- Create: `dashboard/src/app/api/actions/route.ts`
- Modify: `dashboard/src/app/api/stats/route.ts`
- Modify: `dashboard/src/app/api/scholarships/route.ts`
- Modify: `dashboard/src/lib/db.ts`

- [ ] **Step 1: Write the failing query-layer tests for new endpoints**

Extend `dashboard/tests/queries.test.ts` to cover:

- overview counts and recent events
- list of opportunities
- list of ready-for-review preparations
- list of blocked preparations
- action handling for approve/reject/retry/mark-email-verified

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd dashboard && npm test`
Expected: FAIL because queries/routes do not exist

- [ ] **Step 3: Implement routes and query layer**

Add API handlers backed by the new schema.
Fix the existing broken draft and rate-limit behavior in the old routes while preserving backward compatibility where useful.

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd dashboard && npm test`
Expected: PASS

## Chunk 5: Rebuild The Dashboard Into A Live Operator Console

### Task 11: Rebuild the main dashboard UI

**Files:**
- Modify: `dashboard/src/app/page.tsx`
- Modify: `dashboard/src/app/globals.css`
- Create: `dashboard/src/components/dashboard-shell.tsx`
- Create: `dashboard/src/components/pipeline-panel.tsx`
- Create: `dashboard/src/components/opportunities-panel.tsx`
- Create: `dashboard/src/components/review-panel.tsx`
- Create: `dashboard/src/components/blocked-panel.tsx`
- Create: `dashboard/src/components/preparation-detail.tsx`
- Create: `dashboard/src/components/system-feed.tsx`

- [ ] **Step 1: Write the failing UI-facing tests for formatting/state helpers**

If the shared helper tests are insufficient, extend `dashboard/tests/format.test.ts` and `dashboard/tests/queries.test.ts` to cover:

- review readiness summaries
- blocker badge rendering inputs
- system feed event formatting

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd dashboard && npm test`
Expected: FAIL on missing helper/view-model behavior

- [ ] **Step 3: Implement the operator console**

Build a page that shows:

- pipeline health and counts
- recent supervisor actions
- opportunity list
- ready-for-review queue
- blocked queue
- preparation detail pane with field provenance, essay, screenshots, and actions

Use polling or short-interval refresh so the user can live-watch the system.

- [ ] **Step 4: Run tests and build**

Run:
- `cd dashboard && npm test`
- `cd dashboard && npm run build`

Expected:
- tests PASS
- Next.js build exits `0`

## Chunk 6: Runtime Wiring, Local Bring-Up, And Verification

### Task 12: Wire Docker/runtime defaults so the system comes up and runs

**Files:**
- Modify: `docker-compose.yml`
- Modify: `scripts/start.sh`
- Modify: `QUICKSTART.md`

- [ ] **Step 1: Write the failing runtime verification checklist**

Create a manual verification checklist in the plan execution notes covering:

- schema applied
- browser-use service starts with supervisor
- dashboard starts and can fetch overview/preparations
- at least one discovery cycle produces system events

- [ ] **Step 2: Apply runtime changes**

Update compose/start scripts to ensure:

- schema application runs safely
- browser-use service has access to required paths
- supervisor starts automatically
- dashboard uses production-safe environment defaults

- [ ] **Step 3: Bring the stack up locally**

Run:

- `docker compose build browser-use dashboard`
- `docker compose up -d postgres browser-use dashboard`

Expected:

- services healthy
- browser-use responding
- dashboard responding

- [ ] **Step 4: Verify live behavior**

Run:

- `curl http://localhost:8001/health`
- `curl http://localhost:8001/supervisor/status`
- `curl http://localhost:3001/api/overview`
- `curl http://localhost:3001/api/preparations`

Expected:

- health endpoint reports DB connectivity
- supervisor endpoint reports running loop state
- dashboard endpoints return non-error JSON

- [ ] **Step 5: Seed or trigger a discovery cycle and verify visible system activity**

Run the relevant scrape/supervisor action and confirm:

- new `system_events` rows appear
- opportunities/preparations update
- dashboard overview reflects live activity

- [ ] **Step 6: Full verification pass**

Run:

- `cd browser-use && pytest -q`
- `cd dashboard && npm test`
- `cd dashboard && npm run build`
- `docker compose ps`

Expected:

- all tests PASS
- dashboard build PASS
- runtime services up

Plan complete and saved to `docs/superpowers/plans/2026-03-27-scoutscholar-autonomous-review-system-plan.md`. Ready to execute.
