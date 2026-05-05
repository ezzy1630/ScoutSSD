from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4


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
                    submission_audit_logs,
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
            "Audit Test Scholarship",
            source,
            "https://example.com/scholarship",
        ),
    )
    return scholarship_id


def test_format_submission_packet_includes_structured_fields_and_essay():
    from submitter import _format_submission_packet

    packet = _format_submission_packet(
        {
            "scholarship_title": "Dan Herbatschek Scholarship",
            "fields": [
                {"field_name": "full_name", "value": "Your Name", "source_type": "fact_ledger"},
                {"field_name": "email", "value": "jane.doe@example.com", "source_type": "human_verified"},
            ],
            "essay_prompt": "Describe your goals.",
            "draft_content": "I care about building useful tools.",
        }
    )

    assert "Scholarship: Dan Herbatschek Scholarship" in packet
    assert "- full_name: Your Name" in packet
    assert "- email: jane.doe@example.com" in packet
    assert "Essay prompt: Describe your goals." in packet
    assert "Draft essay/content:\nI care about building useful tools." in packet


def test_format_submission_packet_marks_missing_fields_and_omits_blank_values():
    from submitter import _format_submission_packet

    packet = _format_submission_packet(
        {
            "scholarship_title": "Destination STEM Scholarship",
            "fields": [
                {"field_name": "full_name", "value": "Your Name", "source_type": "fact_ledger"},
                {"field_name": "phone", "value": "", "source_type": "fact_ledger"},
            ],
            "essay_prompt": None,
            "draft_content": "",
        }
    )

    assert "- full_name: Your Name" in packet
    assert "phone" not in packet
    assert "Draft essay/content:" not in packet


def test_format_submission_packet_includes_documents():
    from submitter import _format_submission_packet

    packet = _format_submission_packet(
        {
            "scholarship_title": "Destination STEM Scholarship",
            "fields": [],
            "documents": [
                {"document_type": "resume", "path": "/tmp/resume.pdf", "filename": "resume.pdf"},
                {"document_type": "transcript", "path": "/tmp/transcript.pdf", "filename": "transcript.pdf"},
            ],
        }
    )

    assert "Approved document files:" in packet
    assert "- resume: resume.pdf (/tmp/resume.pdf)" in packet
    assert "- transcript: transcript.pdf (/tmp/transcript.pdf)" in packet


def test_build_browser_kwargs_includes_storage_state_when_present():
    from submitter import _build_browser_kwargs

    kwargs = _build_browser_kwargs(
        headless=True,
        storage_state={"cookies": [{"name": "session", "value": "abc"}]},
    )

    assert kwargs["headless"] is True
    assert kwargs["storage_state"] == {"cookies": [{"name": "session", "value": "abc"}]}


def test_build_task_prompt_authorizes_final_submission_when_enabled():
    from submitter import _build_task_prompt

    prompt = _build_task_prompt(
        "https://apply.example.org/submit",
        "packet text",
        finalize_submission=True,
        source_name="example_source",
        scholarship_title="Example Scholarship",
    )

    assert "Click the final submit button" in prompt
    assert "capture the confirmation state" in prompt


def test_build_task_prompt_stops_before_submit_when_finalization_disabled():
    from submitter import _build_task_prompt

    prompt = _build_task_prompt(
        "https://apply.example.org/submit",
        "packet text",
        finalize_submission=False,
        source_name="example_source",
        scholarship_title="Example Scholarship",
    )

    assert "Do NOT click the final submit button" in prompt


def test_build_task_prompt_includes_scholarships360_review_guardrails():
    from submitter import _build_task_prompt

    prompt = _build_task_prompt(
        "https://app.scholarships360.org/dashboard/scholarships/dan-herbatschek-scholarship/review",
        "packet text",
        finalize_submission=True,
        source_name="scholarships360",
        scholarship_title="Dan Herbatschek Scholarship",
    )

    assert "only submit from the scholarship-specific review page" in prompt.lower()
    assert "dan herbatschek scholarship" in prompt.lower()


def test_build_task_prompt_includes_fastweb_provider_handoff_rule():
    from submitter import _build_task_prompt

    prompt = _build_task_prompt(
        "https://www.publicpower.org/deed-scholarship",
        "packet text",
        finalize_submission=True,
        source_name="fastweb",
        scholarship_title="American Public Power Association DEED Scholarship",
    )

    assert "fastweb is a lead source" in prompt.lower()
    assert "provider website" in prompt.lower()


def test_looks_like_submission_confirmation_detects_confirmation_markers():
    from submitter import _looks_like_submission_confirmation

    assert _looks_like_submission_confirmation(
        "https://apply.example.org/confirmation",
        "<html><body><h1>Application submitted</h1><p>Thank you for applying.</p></body></html>",
        source_name="example_source",
    ) is True


def test_looks_like_submission_confirmation_rejects_in_progress_forms():
    from submitter import _looks_like_submission_confirmation

    assert _looks_like_submission_confirmation(
        "https://apply.example.org/submit",
        "<html><body><form><button type='submit'>Submit application</button></form></body></html>",
        source_name="example_source",
    ) is False


def test_looks_like_submission_confirmation_detects_scholarships360_success_banner():
    from submitter import _looks_like_submission_confirmation

    assert _looks_like_submission_confirmation(
        "https://app.scholarships360.org/dashboard/scholarships/dan-herbatschek-scholarship/review",
        "<html><body><h1>You're done</h1><p>Your application has been submitted and is now under review.</p></body></html>",
        source_name="scholarships360",
    ) is True


def test_looks_like_submission_confirmation_detects_bold_success_banner():
    from submitter import _looks_like_submission_confirmation

    assert _looks_like_submission_confirmation(
        "https://app.bold.org/scholarships/justin-moeller-memorial-scholarship/apply",
        "<html><body><h1>You're all set</h1><p>Your application has been submitted.</p></body></html>",
        source_name="bold_org",
    ) is True


def test_submitter_logs_audit_record_on_confirmation(tmp_path: Path, monkeypatch):
    from repositories import list_submission_audit_logs
    from submitter import run_submitter

    _apply_schema()
    _reset_tables()
    scholarship_id = _insert_scholarship()

    class _FakePage:
        url = "https://apply.example.org/confirmation"

        async def content(self):
            return "<html><body><h1>Application submitted</h1></body></html>"

        async def screenshot(self, path: str):
            Path(path).write_text("png")

    class _FakeBrowser:
        def __init__(self, **kwargs):
            self.page = _FakePage()

        async def get_current_page(self):
            return self.page

        async def close(self):
            return None

    class _FakeAgent:
        def __init__(self, **kwargs):
            self.history = ["open", "submit"]

        async def run(self, max_steps: int):
            return self

    def _fake_path(raw: str | Path):
        raw_path = str(raw)
        if raw_path == "/app/data/screenshots":
            return tmp_path / "screenshots"
        return Path(raw)

    monkeypatch.setattr("submitter._get_submitter_llm", lambda: object())
    monkeypatch.setattr("submitter.Path", _fake_path)
    monkeypatch.setitem(
        sys.modules,
        "browser_use",
        SimpleNamespace(Agent=_FakeAgent, Browser=_FakeBrowser),
    )

    result = __import__("asyncio").run(
        run_submitter(
            submission_url="https://apply.example.org/submit",
            submission_packet={
                "scholarship_title": "Audit Test Scholarship",
                "source_name": "scholarships360",
                "fields": [
                    {
                        "field_name": "full_name",
                        "value": "Your Name",
                        "source_type": "fact_ledger",
                        "source_reference": "profile.md",
                    },
                    {
                        "field_name": "gpa",
                        "value": "3.9",
                        "source_type": "inferred",
                        "source_reference": "transcript.pdf",
                    },
                ],
                "documents": [
                    {
                        "document_type": "resume",
                        "path": str(tmp_path / "resume.pdf"),
                        "filename": "resume.pdf",
                        "autonomous_upload_allowed": False,
                    }
                ],
            },
            scholarship_id=scholarship_id,
            finalize_submission=True,
        )
    )

    rows = list_submission_audit_logs()

    assert result["status"] == "submitted"
    assert len(rows) == 1
    assert str(rows[0]["scholarship_id"]) == scholarship_id
    assert rows[0]["final_url"] == "https://apply.example.org/confirmation"


def test_get_submitter_llm_uses_cloud_primary_when_local_is_disabled(monkeypatch):
    import submitter

    captured: dict[str, object] = {}

    class _FakeChatOpenAI:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setenv("SCOUTSCHOLAR_LOCAL_LLM_ENABLED", "false")
    monkeypatch.setenv("MODEL_PROVIDER", "modelstudio")
    monkeypatch.setenv("MODELSTUDIO_API_KEY", "modelstudio-key")
    monkeypatch.setitem(sys.modules, "browser_use", SimpleNamespace(ChatOpenAI=_FakeChatOpenAI))

    llm = submitter._get_submitter_llm()

    assert llm is not None
    assert captured["model"] == "qwen-vl-max"
