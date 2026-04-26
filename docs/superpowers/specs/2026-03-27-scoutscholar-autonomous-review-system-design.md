# ScoutScholar Autonomous Scholarship Preparation System Design

Date: 2026-03-27
Project: ScoutScholar
Authoring context: Design spec written after live repo, dashboard, workflow, and database inspection on March 27, 2026
Status: Draft for user review

## 1. Purpose

ScoutScholar should become a continuously running scholarship discovery and preparation system that:

- continuously finds new scholarship opportunities
- qualifies and prioritizes them against ORIGINAL_USERNAME's real profile
- logs into scholarship portals where useful
- prepares applications as far as safely possible
- drafts essays grounded only in trusted source material
- stages applications for fast human review
- requires human approval at the final submit step

The target outcome is not "interesting automation." The target outcome is maximizing actual scholarship dollars won this year by increasing:

- the number of worthwhile opportunities discovered
- the percentage of qualified opportunities that get prepared on time
- the quality and truthfulness of essays and autofill
- the speed of human review before deadlines

## 2. Product Goal

The desired operating mode is:

- ScoutScholar runs continuously on the MacBook.
- It autonomously discovers and prepares scholarship applications.
- It may log into user-approved accounts and maintain local sessions.
- It may navigate, autofill, and stage applications.
- It must not invent personal facts.
- It must not click the final submit action without explicit human approval.
- The dashboard becomes the main daily control surface.
- Obsidian becomes the background knowledge store and archive.

## 3. Constraints And Assumptions

### 3.1 User-approved constraints

- Hardware target is the MacBook phase described in the design brief.
- OpenClaw is not part of the working solution for this phase.
- Monthly operating budget should stay near zero.
- Personal truth sources are limited to:
  - `obsidian-vault/00-Profile/profile-summary.md`
  - files in `obsidian-vault/01-Essays/`
- The system may use saved logins and local browser sessions for scholarship sites.
- Email verification can be surfaced as an action-needed item for the user.
- CAPTCHA and similar anti-automation gates must not be bypassed. They should block the specific application and be surfaced clearly.

### 3.2 Product assumptions

- Scholarship success depends more on correct targeting, throughput, and grounded writing quality than on fully autonomous final submission.
- Generic timer-only orchestration will not be sufficient.
- A constrained local-model supervisor can improve system behavior if it is restricted to a fixed action catalog and grounded in live system state.

## 4. Verified Current-State Problems

These issues were directly observed in the running repo and database on March 27, 2026.

### 4.1 Discovery is too narrow

- Live scholarship records observed: `13`
- Status counts observed:
  - `11` in `scored`
  - `2` in `draft_ready`
- Most discovered opportunities came from `scholarships360`, with minimal yield from other sources.
- Source tracking showed repeated zero-item runs for several sources.

Implication:
- The current system is not autonomously finding broad, high-yield, personalized opportunities.

### 4.2 Dashboard is not a real review console

The current dashboard in [page.tsx](/Volumes/Neural/ScoutSSD/dashboard/src/app/page.tsx) is a simple scholarship list with draft display and a few actions. It does not model:

- field-level autofill
- provenance for each proposed value
- blocked states
- login/session state
- browser screenshots
- confidence flags
- qualification reasoning
- full review before final submit

Implication:
- Even if preparation improved, the current UI is not sufficient for fast and safe approval.

### 4.3 At least one dashboard action is broken

The API handler in [route.ts](/Volumes/Neural/ScoutSSD/dashboard/src/app/api/scholarships/route.ts) performs:

- `INSERT ... ON CONFLICT (scholarship_id)` for `drafts`
- `INSERT INTO rate_limits (submission_date, count)` without a required `platform`

But the schema in [init.sql](/Volumes/Neural/ScoutSSD/db/init.sql) defines:

- no unique constraint on `drafts.scholarship_id`
- `rate_limits.platform` as `NOT NULL`

Implication:
- Some dashboard buttons are likely failing or unsafe even before deeper system improvements.

### 4.4 Essay generation is not trustworthy

A live draft for "NC Computer Science Scholarship" existed with:

- `model_used = template`
- generic content that reads like stitched summary prose rather than a tightly grounded answer

Implication:
- The current essay pipeline can produce ungrounded or misleading writing, which violates the product requirement of truthfulness.

### 4.5 Current records are too shallow

The present schema centers on:

- `scholarships`
- `drafts`
- `submissions`
- `rate_limits`

It does not represent:

- application preparation lifecycle
- field-level values
- provenance and confidence
- blocked reasons
- review decisions
- browser run state

Implication:
- The data model does not support the workflow the user actually wants.

## 5. Product Principles

ScoutScholar should operate under the following non-negotiable rules:

1. Truth over fluency.
2. Qualification before preparation.
3. Expected value over naive volume.
4. Human time is precious; review must be fast.
5. Final submit remains human-gated.
6. Unsupported facts stay blank or flagged.
7. Site-specific logic is preferred over one generic browser flow for important portals.
8. Timers are only safety nets; a continuous supervisor chooses what to do next.

## 6. High-Level Architecture

ScoutScholar should consist of six main layers.

### 6.1 Obsidian knowledge layer

Purpose:

- store the user's profile and writing samples
- archive scholarship notes, essays, and historical artifacts
- serve as the truth source for personal information

Role:

- background knowledge store
- not the primary day-to-day operator interface

### 6.2 PostgreSQL operational layer

Purpose:

- store live opportunities, qualification decisions, preparation artifacts, field mappings, review state, and execution records

Role:

- single source of truth for operational workflow state

### 6.3 Browser automation layer

Purpose:

- interact with public and logged-in scholarship sites
- maintain sessions
- collect portal-specific scholarship lists
- autofill staged applications
- capture screenshots and current browser state

Role:

- site interaction engine

### 6.4 Worker/orchestration layer

Purpose:

- run bounded jobs such as discovery, qualification, field prep, essay prep, sync, retries, and notifications

Role:

- n8n may remain as the task execution/orchestration layer for bounded units of work

### 6.5 Local supervisor layer

Purpose:

- continuously decide what to do next based on live state
- prioritize sources and queues
- trigger the right bounded worker actions

Role:

- replaces timer-only behavior with state-aware orchestration

### 6.6 Dashboard control plane

Purpose:

- surface status, review queue, blocked tasks, confidence, and approval controls

Role:

- the user's primary interface

## 7. Control Model: Continuous Supervisor

The system must not rely exclusively on scheduled workflows. It needs an always-on supervisor loop.

### 7.1 Supervisor responsibilities

The supervisor should monitor:

- source freshness
- source yield history
- pending qualification queue
- pending application prep queue
- blocked items
- login/session validity
- application readiness counts
- upcoming deadlines
- recent failures
- local model availability

Based on this state, it decides the next best action.

### 7.2 Constrained action catalog

The supervisor should only select from an explicit catalog such as:

- `discover_source(source_id)`
- `sync_logged_in_portal(source_id)`
- `qualify_batch(batch_id)`
- `prepare_fields(preparation_id)`
- `prepare_essay(preparation_id)`
- `resume_browser_run(run_id)`
- `retry_failed_step(run_id)`
- `refresh_session(source_id)`
- `recheck_blocked(preparation_id)`
- `promote_to_review(preparation_id)`
- `trigger_workflow(name, payload)`
- `pause_source(source_id, reason)`

It must not act as a freeform autonomous agent with unconstrained tool use.

### 7.3 Model policy for supervisor

Because cost must stay near zero:

- deterministic rules should be preferred first
- the local model should be used for bounded steering and prioritization
- cloud models should not be required for correctness

The local model is a dispatcher and reasoning helper, not the source of truth.

## 8. Core Functional Pipeline

The end-to-end pipeline should consist of five stages.

### 8.1 Discover

Responsibilities:

- crawl public scholarship sources
- access personalized logged-in portals
- collect raw opportunity data
- deduplicate and fingerprint listings
- store source snapshots and evidence

Outputs:

- candidate scholarship opportunities in the operational DB

### 8.2 Qualify

Responsibilities:

- apply hard eligibility filters
- estimate fit and trust
- estimate effort
- classify urgency
- decide whether to advance or archive

Hard-filter examples:

- current college student
- undergraduate-focused
- U.S. citizen eligibility where required
- relevant to CS/STEM or adjacent high-value opportunities
- no obvious mismatch with the user's profile

Ambiguous cases:

- mark `needs_review` or `unknown_eligibility`
- do not silently assume qualification

### 8.3 Prepare

Responsibilities:

- log into the site if needed
- navigate to the application
- map fields
- autofill supported values
- identify unsupported or ambiguous required fields
- retrieve or generate draft essays
- capture screenshots and execution state

Outputs:

- structured prepared application record

### 8.4 Review

Responsibilities:

- present all prepared data in the dashboard
- show provenance, screenshots, and gaps
- allow edit, approve, reject, or retry

Outputs:

- a human decision

### 8.5 Submit

Responsibilities:

- use the approved staged data
- return the user to the live application state
- require explicit approval before final submit
- record the result and confirmations

Outputs:

- tracked submission record

## 9. Data Model

The current schema is insufficient. The operational model should be expanded.

### 9.1 Scholarships

Purpose:

- represent raw opportunity records and cross-source identity

Suggested fields:

- source metadata
- source URL
- title
- amount
- deadline
- eligibility summary
- essay requirement summary
- raw scrape payload
- raw portal payload
- trust score
- qualification status
- score components

### 9.2 Application preparations

Purpose:

- represent the live preparation process for one application target

Suggested fields:

- scholarship ID
- portal/account identifier
- preparation status
- qualification outcome
- current URL
- latest screenshot set
- browser run linkage
- readiness score
- blocker reason
- last action attempted

### 9.3 Application fields

Purpose:

- store each target form field and the proposed autofill value

Suggested fields:

- preparation ID
- field key/name
- label text
- field type
- required flag
- proposed value
- normalized value
- source type
- source reference
- confidence
- needs review flag
- missing reason

### 9.4 Essay drafts

Purpose:

- store prompt-specific essay work products

Suggested fields:

- preparation ID
- scholarship ID
- prompt text
- generated draft
- grounding references
- voice profile version
- revision state
- truth-check result
- approved version pointer

### 9.5 Browser runs

Purpose:

- persist site interaction context

Suggested fields:

- preparation ID
- source/site
- login state
- run status
- last URL
- last action
- failure step
- screenshot bundle
- serialized browser/session state where feasible

### 9.6 Review events

Purpose:

- track all human review decisions

Suggested fields:

- preparation ID
- event type
- actor
- edited fields
- comments
- approval or rejection reason
- final confirmation timestamp

### 9.7 Fact ledger

Purpose:

- convert personal information into structured reusable facts

Suggested fields:

- fact type
- canonical value
- normalized value
- provenance source
- confidence
- tags
- last reviewed timestamp

### 9.8 Answer bank

Purpose:

- store reusable, vetted building blocks for recurring prompts

Suggested fields:

- theme
- narrative angle
- supporting facts
- approved text block
- variants by length
- usage history

## 10. Source Of Truth And Personal Data Policy

The system must only use personal facts that are supported by approved sources.

### 10.1 Allowed personal sources

- `obsidian-vault/00-Profile/profile-summary.md`
- files in `obsidian-vault/01-Essays/`

### 10.2 Required behavior

- If a claim is explicitly supported, it may be used.
- If a claim is not explicitly supported, it must not be invented.
- If a field is required but unsupported, it must be left blank and flagged.
- If the system wants to reuse a derived summary, that summary must remain traceable back to source excerpts.

### 10.3 Fact ledger requirement

The profile should be operationalized into a structured fact ledger so the system does not repeatedly parse one large freeform note.

This ledger should include, at minimum:

- identity and contact facts
- academic facts
- demographic and eligibility-relevant facts
- work history
- leadership history
- awards and honors
- service and fundraising history
- financial-context facts
- career goals
- site account/profile facts where relevant

## 11. Essay System Design

The essay pipeline must stop generating from raw prompt plus raw profile text alone.

### 11.1 Required stages

1. Prompt classification
2. Retrieval of relevant facts and prior essays
3. Selection of narrative angle
4. Outline generation
5. Draft generation
6. Truth-grounding check
7. Readiness classification

### 11.2 Answer bank

The system should maintain vetted, reusable response material for common themes:

- why CS/STEM
- leadership
- adversity
- financial need
- service and community impact
- work ethic
- identity and background
- innovation/technology inspiration
- future goals and impact

### 11.3 Grounding rules

- Every paragraph should be traceable to supporting facts or source essays.
- Unsupported details must be removed before review.
- The system should prefer adapting approved narratives over composing from scratch.

### 11.4 Truth-check outcomes

Essay drafts should be labeled as one of:

- `grounded_ready`
- `needs_revision`
- `unsupported_claims_detected`
- `insufficient_source_material`

Only grounded drafts may progress to `ready_for_review`.

## 12. Ranking And Prioritization

The system should optimize for expected scholarship value, not generic score.

### 12.1 Ranking formula principles

A candidate opportunity should be prioritized using a combination of:

- eligibility certainty
- deadline urgency
- expected value
- trust/legitimacy
- profile fit
- chance of winning
- preparation effort
- autofillability

Expected value is not just dollar amount. A smaller scholarship that is highly qualified and low effort may be more valuable than a large long-shot.

### 12.2 Portfolio strategy

Opportunities should be bucketed into three operating tiers.

#### Tier A: High-volume, low-effort

Characteristics:

- highly autofillable
- low essay burden
- good fit
- fast turnaround

Goal:

- maximize submission count efficiently

#### Tier B: Medium-effort, strong-fit

Characteristics:

- good personalization potential
- moderate essay effort
- reasonable chance of winning

Goal:

- maximize realistic wins

#### Tier C: High-value, essay-heavy

Characteristics:

- larger upside
- heavier effort
- requires stronger preparation

Goal:

- reserve focused effort where upside justifies it

### 12.3 Source yield learning

The system should continuously track:

- how many opportunities a source yields
- how many survive qualification
- how many become review-ready
- how many are submitted
- eventual outcome quality where known

Low-yield sources should be deprioritized automatically.

## 13. Discovery Strategy

### 13.1 Source types

ScoutScholar should support:

- public scholarship listing pages
- logged-in personalized dashboards
- university/departmental sources
- major-specific STEM sources
- scholarship aggregators
- organization/community-specific programs

### 13.2 Site-specific adapters

Important portals should receive explicit adapters rather than only generic browser flows.

Site-specific adapters should cover:

- login flow
- session persistence
- list extraction
- scholarship detail extraction
- application entry point detection
- form structure normalization

Generic browser automation remains the fallback for unknown or low-priority sites.

### 13.3 Personalized portal support

For sources like Fastweb-style accounts:

- the system should log in using stored local credentials
- reuse sessions when possible
- extract personalized recommendations
- sync saved or favorited opportunities if useful

## 14. Application Preparation Design

The system should prepare applications to the maximum safe extent before human review.

### 14.1 Preparation responsibilities

- open the application
- capture form structure
- match fields to known facts
- populate supported values
- attach or stage essays where appropriate
- detect missing required answers
- save screenshots and current URL

### 14.2 Field-level provenance

Every proposed field value must expose:

- the value itself
- where it came from
- confidence
- whether it needs human review

Example provenance types:

- profile fact
- prior approved answer
- derived from essay source
- user-edited
- unknown/unsupported

### 14.3 Missing-data queue

If many applications repeatedly block on the same missing information, the system should create a reusable missing-data task so one user answer can unlock many future applications.

## 15. Dashboard Design

The dashboard should become the main operating console.

### 15.1 Primary views

#### Pipeline

Shows:

- live counts by state
- source health
- recent worker actions
- blocked items
- recent failures
- session status

#### Opportunities

Shows:

- all discovered scholarships
- filters for fit, deadline, trust, effort, and tier
- qualification reasoning
- preparation status

#### Ready For Review

This is the main daily review queue.

Each item should show:

- scholarship details
- deadline and urgency
- qualification summary
- all autofilled fields
- provenance for each field
- missing/uncertain fields
- essay prompt and essay draft
- screenshots
- live application link
- readiness/confidence summary

Actions:

- approve for submit
- edit field
- edit essay
- reject
- send back for retry

#### Blocked

Shows:

- CAPTCHA encountered
- email verification needed
- missing required fact
- login expired
- site flow changed
- browser failure

### 15.2 Review acceleration tools

To reduce user effort, the dashboard should support:

- sort by expected value
- filter low-confidence fields only
- filter missing fields only
- filter deadline soon
- show only materially changed essays
- bulk triage low-value items

### 15.3 Submission review contract

An application must not appear in `Ready For Review` unless it includes:

- scholarship summary
- qualification status
- all known autofilled fields
- missing fields
- confidence summary
- screenshots
- live link
- latest essay artifacts if needed

## 16. Safety And Trust

### 16.1 Submission boundary

- The system may prepare and stage applications.
- The final submit action requires human approval.

### 16.2 Anti-fabrication

- Unsupported facts are forbidden.
- Unsupported essay claims are forbidden.
- Missing information must remain missing.

### 16.3 Anti-bot and verification handling

- CAPTCHA or similar anti-bot challenges should create a blocked item.
- Email verification should create a blocked item and dashboard alert.
- The system should preserve state and resume after human action where possible.

### 16.4 Auditability

Every meaningful automation action should be inspectable:

- why it chose the scholarship
- what it filled
- what it could not fill
- what source it used
- what screenshots were captured

## 17. Operational Behavior

### 17.1 Continuous operation

The system should run continuously, not only on cron schedules.

Timers may remain for:

- safety sweeps
- deadline checks
- health checks
- fallback retries

But the supervisor chooses real work based on state.

### 17.2 Failure handling

Required behavior:

- repeated zero-yield sources become degraded
- expired logins become blocked items
- changed site flows capture screenshots and failure step
- weak essay grounding stops promotion to review
- unavailable model tiers cause graceful fallback, not silent bad output

### 17.3 Evidence capture

The system should capture:

- source extraction evidence
- field provenance
- screenshots
- last known URL
- execution error context

## 18. Recommended Enhancements Included In Scope

The following upgrade ideas are part of this design, not future optional add-ons.

### 18.1 Fact ledger

Convert user profile data into structured operational facts.

### 18.2 Answer bank

Maintain vetted reusable responses and narrative modules.

### 18.3 Expected-value prioritization

Prioritize by realistic value, not only score or amount.

### 18.4 Portfolio tiers

Split into high-volume, medium-effort, and high-upside opportunity classes.

### 18.5 Site-specific adapters

Build explicit flows for the most important portals.

### 18.6 Document pack manager

Track reusable assets such as:

- resume
- activity list
- unofficial transcript
- school details
- contact information
- awards summary
- service summary

### 18.7 Missing-data queue

Turn repeated blockers into reusable user tasks.

### 18.8 Source-yield learning

Use outcome data to change discovery priority automatically.

### 18.9 Application-type templates

Recognize recurring short-answer patterns and reuse approved answer structures.

### 18.10 Review acceleration

Make the dashboard optimized for scanning, editing, and approving at speed.

### 18.11 Post-submission tracking

Track confirmations, follow-ups, and outcomes for later optimization.

## 19. Non-Goals

The system is not trying to:

- act as an unconstrained autonomous web agent
- bypass anti-bot controls
- replace the user's final submission judgment
- fabricate personal stories to improve apparent essay quality

## 20. Phased Delivery Order

Even though this spec is comprehensive and not split into separate product specs, implementation should proceed in this order:

1. fix broken dashboard/backend contracts
2. expand the schema to support preparation lifecycle and provenance
3. build the fact ledger and answer bank
4. rebuild dashboard into a review console
5. harden discovery and site adapters
6. harden essay grounding and truth checks
7. add session-aware application preparation
8. add continuous supervisor logic
9. add source-yield learning and optimization

This ordering reduces the risk of building more automation on top of untrustworthy data.

## 21. Acceptance Criteria

The system will be considered aligned with this spec when it can reliably do the following:

- continuously discover opportunities across both public and logged-in sources
- qualify opportunities against the user's real profile without inventing facts
- prioritize work based on expected value and deadlines
- prepare applications to a review-ready state with field-level provenance
- generate essays that remain grounded in the approved profile and essay corpus
- surface blocked states cleanly
- provide a dashboard that allows fast human review and final approval
- preserve state across interruptions
- improve source prioritization over time

## 22. Open Implementation Notes

- The local model should be used more as a bounded steering layer and less as a freeform content engine.
- The dashboard should be treated as the primary product surface.
- Obsidian should remain the archive and human-editable knowledge source, but not the operational queue.
- The current codebase already contains useful components, but its present architecture is not sufficient without schema, workflow, and UI redesign.

## 23. Summary

ScoutScholar should evolve from a timer-driven prototype into a dashboard-first, truth-grounded, continuously supervised scholarship preparation system.

The highest-leverage changes are:

- structured personal facts
- reusable answer modules
- field-level provenance
- review-first application prep
- expected-value prioritization
- site-specific portal handling
- an always-on constrained supervisor

These changes are the most direct path to the user's stated goal: a system that can be left running, continuously prepare worthwhile scholarships, and let the user rapidly review and approve strong applications before deadlines.
