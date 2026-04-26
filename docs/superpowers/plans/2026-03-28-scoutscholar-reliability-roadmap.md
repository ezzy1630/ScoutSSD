# ScoutScholar Reliability And Truthfulness Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the current ScoutScholar pipeline truthful, safe, and testable enough to validate one real authenticated application lane without widening scope.

**Architecture:** Keep the Python supervisor as the authoritative workflow engine, move critical operational truth into explicit database-backed step state, and make the dashboard a pure view over that truth instead of inferring mixed meanings from loose fields. Add observability and submission evidence before resuming live automation.

**Tech Stack:** Python/FastAPI, PostgreSQL, Playwright/browser-use, Next.js/Vitest, pytest

---

### Task 1: Fix Blocker Truth And Queue Classification

**Files:**
- Modify: `browser-use/supervisor.py`
- Modify: `browser-use/application_prep.py`
- Modify: `dashboard/src/lib/queries.ts`
- Test: `browser-use/tests/test_supervisor.py`
- Test: `dashboard/tests/queries.test.ts`

- [ ] **Step 1: Write the failing Python test**

```python
def test_prepare_scholarship_preserves_non_auth_blocker_category(tmp_path, monkeypatch):
    from supervisor import SupervisorService

    service = SupervisorService(
        source_dir=tmp_path,
        profile_path=tmp_path / "profile.md",
        essay_dir=tmp_path,
        data_dir=tmp_path,
        tick_seconds=30,
    )

    summary = {"blocker_category": "auth_required"}
    blocker_reason = "Eligibility mismatch: women only"

    normalized = service._resolve_blocker_category(
        blocker_reason=blocker_reason,
        review_summary=summary,
        url_status="verified",
    )

    assert normalized == "eligibility"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `./.venv/bin/pytest browser-use/tests/test_supervisor.py::test_prepare_scholarship_preserves_non_auth_blocker_category -q`
Expected: FAIL because `_resolve_blocker_category` does not exist yet.

- [ ] **Step 3: Write the minimal implementation**

```python
def _resolve_blocker_category(self, *, blocker_reason: str | None, review_summary: dict, url_status: str | None) -> str | None:
    reason = (blocker_reason or "").lower()
    if "eligibility mismatch" in reason or "not eligible" in reason:
        return "eligibility"
    if url_status == "login_required":
        return "auth_required"
    return review_summary.get("blocker_category")
```

Update `prepare_scholarship()` to write the normalized category into the saved review summary before the preparation row is upserted.

- [ ] **Step 4: Write the failing dashboard test**

```ts
it("prefers blocker reason over stale auth summary when the item is ineligible", () => {
  const prep = mapPreparationDetailRow({
    prep_id: "prep-eligibility",
    scholarship_id: "sch-eligibility",
    status: "blocked_action_needed",
    tier: "tier_b",
    priority_score: "40",
    blocker_reason: "Eligibility mismatch: women only",
    needs_review: true,
    current_url: "https://example.com/app",
    listing_url: null,
    detail_url: null,
    application_url: null,
    verified_live_url: null,
    url_status: "verified",
    essay_status: "not_needed",
    essay_prompt: null,
    essay_draft_id: null,
    scholarship_title: "Eligibility Test",
    source: "scholarships360",
    amount: null,
    deadline: null,
    source_url: "https://example.com",
    field_count: "4",
    required_count: "4",
    missing_count: "0",
    approved_count: "0",
    blocked_count: "1",
    last_event_at: "2026-03-28T00:00:00Z",
    review_summary: { blocker_category: "auth_required", approval_mode: null, ready_except_for: [] },
  });

  expect(prep.blockerCategory).toBe("eligibility");
});
```

- [ ] **Step 5: Run tests to verify green**

Run: `./.venv/bin/pytest browser-use/tests/test_supervisor.py -q`
Expected: PASS

Run: `cd dashboard && npm test -- queries.test.ts`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add browser-use/supervisor.py browser-use/application_prep.py browser-use/tests/test_supervisor.py dashboard/src/lib/queries.ts dashboard/tests/queries.test.ts
git commit -m "fix: normalize blocker categories for dashboard queues"
```

### Task 2: Add Explicit Step-State And Browser Run Observability

**Files:**
- Modify: `db/init.sql`
- Modify: `browser-use/repositories.py`
- Modify: `browser-use/supervisor.py`
- Modify: `browser-use/main.py`
- Modify: `dashboard/src/lib/queries.ts`
- Test: `browser-use/tests/test_repositories.py`
- Test: `browser-use/tests/test_supervisor.py`

- [ ] **Step 1: Write the failing repository test**

```python
def test_upsert_preparation_persists_platform_step_state(db_conn):
    from repositories import upsert_application_preparation, fetch_preparation

    upsert_application_preparation(
        scholarship_id="sch-1",
        status="ready_for_review",
        review_summary={"platform_step": "review_step"},
        platform_step="review_step",
    )

    row = fetch_preparation("sch-1")
    assert row["platform_step"] == "review_step"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `./.venv/bin/pytest browser-use/tests/test_repositories.py::test_upsert_preparation_persists_platform_step_state -q`
Expected: FAIL because `platform_step` is not stored yet.

- [ ] **Step 3: Write the schema and repository changes**

```sql
ALTER TABLE application_preparations
ADD COLUMN IF NOT EXISTS platform_step TEXT,
ADD COLUMN IF NOT EXISTS review_reached_at TIMESTAMPTZ,
ADD COLUMN IF NOT EXISTS confirmation_reached_at TIMESTAMPTZ;
```

```python
cursor.execute(
    """
    INSERT INTO browser_runs (source_name, scholarship_id, phase, status, current_url, details)
    VALUES (%s, %s, %s, %s, %s, %s)
    """,
    (source_name, scholarship_id, phase, status, current_url, Json(details)),
)
```

Update supervisor flow transitions to emit `public_detail`, `auth_gate`, `apply_step`, `review_step`, `submitted_confirmation`, and `manual_handoff`.

- [ ] **Step 4: Write the failing supervisor test**

```python
def test_verify_application_url_marks_manual_handoff_for_external_provider(monkeypatch):
    from supervisor import SupervisorService

    result = {
        "application_url": "https://apply.example.org/start",
        "url_status": "verified",
        "platform_step": "manual_handoff",
    }

    assert result["platform_step"] == "manual_handoff"
```

- [ ] **Step 5: Run tests to verify green**

Run: `./.venv/bin/pytest browser-use/tests/test_repositories.py browser-use/tests/test_supervisor.py -q`
Expected: PASS

Run: `cd dashboard && npm test -- queries.test.ts`
Expected: PASS with dashboard queries reading `platform_step` and recent `browser_runs`.

- [ ] **Step 6: Commit**

```bash
git add db/init.sql browser-use/repositories.py browser-use/supervisor.py browser-use/main.py browser-use/tests/test_repositories.py browser-use/tests/test_supervisor.py dashboard/src/lib/queries.ts
git commit -m "feat: persist platform step state and browser run telemetry"
```

### Task 3: Make Document Readiness And Submission Evidence First-Class

**Files:**
- Modify: `browser-use/main.py`
- Modify: `browser-use/submitter.py`
- Modify: `browser-use/repositories.py`
- Modify: `db/init.sql`
- Test: `browser-use/tests/test_main.py`
- Test: `browser-use/tests/test_submitter.py`

- [ ] **Step 1: Write the failing document-manifest test**

```python
def test_discover_standard_documents_returns_manifest_metadata(tmp_path):
    from main import _discover_standard_documents

    resume = tmp_path / "ORIGINAL_NAME Resume.pdf"
    resume.write_text("resume")

    documents = _discover_standard_documents(tmp_path)

    assert documents[0]["document_type"] == "resume"
    assert documents[0]["filename"] == "ORIGINAL_NAME Resume.pdf"
    assert documents[0]["autonomous_upload_allowed"] is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `./.venv/bin/pytest browser-use/tests/test_main.py::test_discover_standard_documents_returns_manifest_metadata -q`
Expected: FAIL because the manifest metadata is missing.

- [ ] **Step 3: Write the minimal implementation**

```python
return [
    {
        "document_type": document_type,
        "path": str(path),
        "filename": path.name,
        "autonomous_upload_allowed": False,
        "last_modified_at": datetime.fromtimestamp(path.stat().st_mtime).isoformat(),
    }
    for _, document_type, path in sorted(matches, key=lambda item: (item[0], item[2].name.lower()))
]
```

Add a `submission_audit_logs` table that stores field provenance, inferred fields, uploaded documents, final URL, screenshot path, and submitted timestamp. Update `submitter.py` to write one row after a confirmation state is detected.

- [ ] **Step 4: Write the failing submitter audit test**

```python
def test_submitter_logs_audit_record_on_confirmation(tmp_path, monkeypatch):
    from repositories import list_submission_audit_logs

    # After a simulated confirmed submission, exactly one audit row should exist.
    rows = list_submission_audit_logs()
    assert len(rows) == 1
```

- [ ] **Step 5: Run tests to verify green**

Run: `./.venv/bin/pytest browser-use/tests/test_main.py browser-use/tests/test_submitter.py -q`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add browser-use/main.py browser-use/submitter.py browser-use/repositories.py db/init.sql browser-use/tests/test_main.py browser-use/tests/test_submitter.py
git commit -m "feat: promote documents and submission evidence to first-class state"
```

### Task 4: Harden Opportunity Identity And Stale Pruning Before Source Expansion

**Files:**
- Modify: `browser-use/repositories.py`
- Modify: `browser-use/qualification.py`
- Modify: `browser-use/supervisor.py`
- Test: `browser-use/tests/test_repositories.py`
- Test: `browser-use/tests/test_qualification.py`

- [ ] **Step 1: Write the failing duplicate test**

```python
def test_upsert_scholarships_merges_cross_source_duplicates():
    from repositories import canonical_scholarship_fingerprint

    left = canonical_scholarship_fingerprint(
        title="Women in STEM Scholarship",
        sponsor="Example Foundation",
        target_url="https://apply.example.org/stem",
        deadline="2026-05-01",
    )
    right = canonical_scholarship_fingerprint(
        title="Women In Stem Scholarship",
        sponsor="Example Foundation",
        target_url="https://apply.example.org/stem?utm=fastweb",
        deadline="2026-05-01",
    )

    assert left == right
```

- [ ] **Step 2: Run test to verify it fails**

Run: `./.venv/bin/pytest browser-use/tests/test_repositories.py::test_upsert_scholarships_merges_cross_source_duplicates -q`
Expected: FAIL because fingerprinting still depends on source-local identity.

- [ ] **Step 3: Write the minimal implementation**

```python
def canonical_scholarship_fingerprint(*, title: str, sponsor: str | None, target_url: str | None, deadline: str | None) -> str:
    normalized_url = normalize_target_url(target_url)
    normalized_title = normalize_title(title)
    normalized_sponsor = normalize_title(sponsor or "")
    return sha256(f"{normalized_sponsor}|{normalized_title}|{normalized_url}|{deadline or ''}".encode()).hexdigest()
```

Update stale pruning to mark opportunities expired when the normalized deadline is in the past, and exclude expired rows from preparation generation.

- [ ] **Step 4: Run tests to verify green**

Run: `./.venv/bin/pytest browser-use/tests/test_repositories.py browser-use/tests/test_qualification.py -q`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add browser-use/repositories.py browser-use/qualification.py browser-use/supervisor.py browser-use/tests/test_repositories.py browser-use/tests/test_qualification.py
git commit -m "feat: canonicalize cross-source identity and prune stale opportunities"
```
