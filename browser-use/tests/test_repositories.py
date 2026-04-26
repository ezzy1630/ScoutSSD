from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4
from datetime import date, timedelta


def _apply_schema() -> None:
    import pytest

    from db import get_conn

    schema_path = Path(__file__).resolve().parents[2] / "db" / "init.sql"
    try:
        with get_conn() as conn:
            with conn.cursor() as cursor:
                cursor.execute(schema_path.read_text(encoding="utf-8"))
    except RuntimeError:
        pytest.skip("DATABASE_URL not configured — DB tests unavailable")
    except Exception as exc:
        try:
            import psycopg2

            if isinstance(exc, psycopg2.errors.InsufficientPrivilege):
                pytest.skip("Test DB user lacks permission to apply schema")
        except ImportError:
            pass
        raise


def _reset_tables() -> None:
    from db import get_conn

    with get_conn() as conn:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                TRUNCATE TABLE
                    browser_runs,
                    review_events,
                    application_fields,
                    application_preparations,
                    submissions,
                    drafts,
                    scholarships
                RESTART IDENTITY CASCADE
                """
            )


def _insert_scholarship(*, source: str = "scholarships360") -> str:
    from db import fetch_one

    scholarship_id = str(uuid4())
    fetch_one(
        """
        INSERT INTO scholarships (id, fingerprint, title, source, source_url)
        VALUES (%s, %s, %s, %s, %s)
        RETURNING id
        """,
        (
            scholarship_id,
            f"fp-{scholarship_id}",
            "Test Scholarship",
            source,
            "https://example.com/scholarship",
        ),
    )
    return scholarship_id


def test_merge_preparation_fields_preserves_human_verified_values():
    from repositories import merge_preparation_fields

    existing = [
        {"field_name": "email", "source_type": "human_verified"},
        {"field_name": "school", "source_type": "fact_ledger"},
    ]
    incoming = [
        {"field_name": "email", "value": "new@example.com", "source_type": "fact_ledger"},
        {"field_name": "school", "value": "UCSC", "source_type": "fact_ledger"},
        {"field_name": "major", "value": "CS", "source_type": "fact_ledger"},
    ]

    merged, stale = merge_preparation_fields(existing, incoming)
    merged_names = {field["field_name"] for field in merged}

    assert "email" not in merged_names
    assert "school" in merged_names
    assert "major" in merged_names
    assert stale == []


def test_merge_preparation_fields_deletes_stale_automation_fields_only():
    from repositories import merge_preparation_fields

    existing = [
        {"field_name": "email", "source_type": "fact_ledger"},
        {"field_name": "resume_url", "source_type": "human_override"},
        {"field_name": "school", "source_type": "fact_ledger"},
    ]
    incoming = [
        {"field_name": "school", "value": "UCSC", "source_type": "fact_ledger"},
    ]

    merged, stale = merge_preparation_fields(existing, incoming)

    assert [field["field_name"] for field in merged] == ["school"]
    assert stale == ["email"]


def test_upsert_preparation_persists_platform_step_state():
    from repositories import fetch_preparation, upsert_preparation

    _apply_schema()
    _reset_tables()
    scholarship_id = _insert_scholarship()

    preparation_id = upsert_preparation(
        scholarship_id,
        status="ready_for_review",
        tier="tier_a",
        priority_score=75.0,
        needs_review=False,
        blocker_reason=None,
        qualification_data={"eligible": True},
        review_summary={"platform_step": "review_step"},
        essay_status="not_needed",
        essay_draft_id=None,
        current_url="https://example.com/review",
        screenshot_paths=[],
        platform_step="review_step",
    )

    row = fetch_preparation(preparation_id)

    assert row is not None
    assert row["platform_step"] == "review_step"


def test_record_browser_run_persists_phase_and_current_url():
    from db import fetch_one
    from repositories import record_browser_run

    _apply_schema()
    _reset_tables()
    scholarship_id = _insert_scholarship(source="fastweb")

    run_id = record_browser_run(
        source_name="fastweb",
        scholarship_id=scholarship_id,
        phase="manual_handoff",
        status="completed",
        current_url="https://provider.example.org/apply",
        details={"url_status": "verified"},
    )

    row = fetch_one(
        "SELECT source_name, scholarship_id, phase, status, current_url, details FROM browser_runs WHERE id = %s",
        (run_id,),
    )

    assert row is not None
    assert row["source_name"] == "fastweb"
    assert str(row["scholarship_id"]) == scholarship_id
    assert row["phase"] == "manual_handoff"
    assert row["status"] == "completed"
    assert row["current_url"] == "https://provider.example.org/apply"
    assert row["details"] == json.loads('{"url_status": "verified"}')


def test_submission_audit_log_and_browser_run_are_queryable_after_canary():
    import pytest

    try:
        from repositories import list_submission_audit_logs
        from db import fetch_all

        audit_rows = list_submission_audit_logs()
        browser_rows = fetch_all("SELECT * FROM browser_runs ORDER BY created_at DESC LIMIT 5")
    except RuntimeError:
        pytest.skip("DATABASE_URL not configured — DB tests unavailable")

    assert isinstance(audit_rows, list)
    assert isinstance(browser_rows, list)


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

    assert left == right, f"Fingerprints diverged: left={left}, right={right}"


def test_list_scholarships_for_processing_excludes_expired_rows():
    from repositories import list_scholarships_for_processing, upsert_scholarships

    _apply_schema()
    _reset_tables()

    yesterday = (date.today() - timedelta(days=1)).isoformat()
    tomorrow = (date.today() + timedelta(days=1)).isoformat()

    upsert_scholarships(
        [
            {
                "title": "Expired Scholarship",
                "source_url": "https://example.com/expired",
                "application_url": "https://apply.example.com/expired",
                "deadline": yesterday,
            }
        ],
        "scholarships360",
    )
    upsert_scholarships(
        [
            {
                "title": "Active Scholarship",
                "source_url": "https://example.com/active",
                "application_url": "https://apply.example.com/active",
                "deadline": tomorrow,
            }
        ],
        "scholarships360",
    )

    rows = list_scholarships_for_processing(limit=10)

    assert [row["title"] for row in rows] == ["Active Scholarship"]
