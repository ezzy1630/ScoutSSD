from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient


def test_state_has_auth_artifacts_with_cookies():
    from main import _state_has_auth_artifacts

    assert _state_has_auth_artifacts({"cookies": [{"name": "session"}], "origins": []}) is True


def test_state_has_auth_artifacts_with_origins_only():
    from main import _state_has_auth_artifacts

    assert _state_has_auth_artifacts({"cookies": [], "origins": [{"origin": "https://example.com"}]}) is True


def test_state_has_auth_artifacts_false_when_empty():
    from main import _state_has_auth_artifacts

    assert _state_has_auth_artifacts({"cookies": [], "origins": []}) is False


def test_resolve_submission_url_prefers_verified_live_target():
    from main import _resolve_submission_url

    scholarship = {
        "source_url": "https://scholarships360.org/scholarships/computer-science-scholarships/",
        "application_url": "https://scholarships360.org/scholarships/computer-science-scholarships/",
        "verified_live_url": "https://apply.example.org/submit",
    }

    assert (
    _resolve_submission_url(
        scholarship,
    )
    == "https://apply.example.org/submit"
    )


def test_resolve_submission_url_rejects_unverified_submission_target():
    from main import _resolve_submission_url

    scholarship = {
        "source_url": "https://scholarships360.org/scholarships/computer-science-scholarships/",
        "application_url": "https://scholarships360.org/scholarships/computer-science-scholarships/",
        "verified_live_url": None,
    }

    try:
        _resolve_submission_url(
            scholarship,
        )
    except ValueError as exc:
        assert "verified live application target" in str(exc).lower()
    else:
        raise AssertionError("Expected ValueError for unverified submission target")


def test_build_submitter_packet_prefers_structured_packet_over_raw_draft():
    from main import _build_submitter_packet

    packet = _build_submitter_packet(
        {"title": "Dan Herbatschek Scholarship", "essay_prompt": "Describe your goals."},
        {
            "fields": [
                {"field_name": "full_name", "value": "Your Name", "source_type": "fact_ledger"},
            ],
            "draft_content": "Grounded essay",
        },
        "fallback draft",
    )

    assert packet["scholarship_title"] == "Dan Herbatschek Scholarship"
    assert packet["essay_prompt"] == "Describe your goals."
    assert packet["draft_content"] == "Grounded essay"
    assert packet["fields"][0]["field_name"] == "full_name"


def test_build_submitter_packet_falls_back_to_request_draft_when_no_saved_packet_exists():
    from main import _build_submitter_packet

    packet = _build_submitter_packet(
        {"title": "Destination STEM Scholarship", "essay_prompt": None},
        None,
        "fallback draft",
    )

    assert packet["scholarship_title"] == "Destination STEM Scholarship"
    assert packet["draft_content"] == "fallback draft"
    assert packet["fields"] == []
    assert packet["documents"] == []


def test_build_submitter_packet_attaches_discovered_documents():
    from main import _build_submitter_packet

    packet = _build_submitter_packet(
        {"title": "Destination STEM Scholarship", "essay_prompt": None},
        None,
        "fallback draft",
        documents=[
            {"document_type": "resume", "path": "/tmp/resume.pdf", "filename": "resume.pdf"},
        ],
    )

    assert packet["documents"] == [
        {"document_type": "resume", "path": "/tmp/resume.pdf", "filename": "resume.pdf"},
    ]


def test_discover_standard_documents_classifies_known_files(tmp_path: Path):
    from main import _discover_standard_documents

    (tmp_path / "ORIGINAL_NAME Resume.pdf").write_text("resume")
    (tmp_path / "Unofficial Transcript.pdf").write_text("transcript")
    (tmp_path / "notes.txt").write_text("ignore")

    documents = _discover_standard_documents(tmp_path)

    assert [document["document_type"] for document in documents] == ["resume", "transcript"]
    assert [document["filename"] for document in documents] == ["ORIGINAL_NAME Resume.pdf", "Unofficial Transcript.pdf"]
    assert [document["path"] for document in documents] == [
        str(tmp_path / "ORIGINAL_NAME Resume.pdf"),
        str(tmp_path / "Unofficial Transcript.pdf"),
    ]


def test_discover_standard_documents_returns_manifest_metadata(tmp_path: Path):
    from main import _discover_standard_documents

    resume = tmp_path / "ORIGINAL_NAME Resume.pdf"
    resume.write_text("resume")

    documents = _discover_standard_documents(tmp_path)

    assert documents[0]["document_type"] == "resume"
    assert documents[0]["filename"] == "ORIGINAL_NAME Resume.pdf"
    assert documents[0]["autonomous_upload_allowed"] is False
    assert documents[0]["last_modified_at"]


def test_source_supports_interactive_connect_when_connect_url_present():
    from main import _source_supports_interactive_connect

    assert _source_supports_interactive_connect({"name": "bold_org", "connect_url": "https://app.bold.org/login"}) is True
    assert _source_supports_interactive_connect({"name": "scholarships360", "supports_auth": True}) is True
    assert _source_supports_interactive_connect({"name": "ucsc_financial_aid"}) is False


def test_supervisor_enabled_defaults_true(monkeypatch):
    from main import supervisor_enabled

    monkeypatch.delenv("SCOUTSCHOLAR_SUPERVISOR_ENABLED", raising=False)

    assert supervisor_enabled() is True


def test_supervisor_enabled_can_be_disabled(monkeypatch):
    from main import supervisor_enabled

    monkeypatch.setenv("SCOUTSCHOLAR_SUPERVISOR_ENABLED", "false")

    assert supervisor_enabled() is False


def test_openclaw_bridge_exposes_read_only_operator_status(monkeypatch):
    import main

    monkeypatch.setattr(main, "apply_schema", lambda: None)
    monkeypatch.setattr(main, "supervisor_enabled", lambda: False)
    monkeypatch.setattr(main, "interactive_connect_enabled", lambda: True)
    monkeypatch.setattr(main, "final_submit_enabled", lambda: False)
    monkeypatch.setattr(main, "fetch_supervisor_counts", lambda: {"research_ready": 4, "ready_for_review": 2})

    with TestClient(main.app) as client:
        response = client.get("/openclaw/status")

    assert response.status_code == 200
    assert "services" in response.json()
    assert "queues" in response.json()


def test_openclaw_status_exposes_build_and_safe_mode_flags(monkeypatch):
    import main

    monkeypatch.setattr(main, "apply_schema", lambda: None)
    monkeypatch.setattr(main, "fetch_supervisor_counts", lambda: {"ready_for_review": 1})
    monkeypatch.setenv("SCOUTSCHOLAR_BUILD_MODE", "true")
    monkeypatch.setenv("SCOUTSCHOLAR_SAFE_MODE", "true")

    with TestClient(main.app) as client:
        payload = client.get("/openclaw/status").json()

    assert payload["build_mode"] is True
    assert payload["safe_mode"] is True


def test_openclaw_actions_require_build_mode(monkeypatch):
    import main

    monkeypatch.setattr(main, "apply_schema", lambda: None)
    monkeypatch.setattr(main, "supervisor_enabled", lambda: False)
    monkeypatch.setenv("SCOUTSCHOLAR_BUILD_MODE", "false")

    with TestClient(main.app) as client:
        response = client.post("/openclaw/actions/run-supervisor-tick")

    assert response.status_code == 503


def test_approve_endpoint_exists(monkeypatch):
    import main

    monkeypatch.setattr(main, "apply_schema", lambda: None)
    monkeypatch.setattr(main, "mark_preparation_approved", lambda *a, **k: None)

    with TestClient(main.app) as client:
        resp = client.post("/api/preparations/test-id/approve", json={"comment": "test"})

    assert resp.status_code != 404


def test_deny_endpoint_exists(monkeypatch):
    import main

    monkeypatch.setattr(main, "apply_schema", lambda: None)
    monkeypatch.setattr(main, "mark_preparation_denied", lambda *a, **k: None)

    with TestClient(main.app) as client:
        resp = client.post("/api/preparations/test-id/deny", json={"comment": "test"})

    assert resp.status_code != 404


def test_submit_endpoint_exists(monkeypatch):
    import main

    monkeypatch.setattr(main, "apply_schema", lambda: None)
    monkeypatch.setattr(main, "fetch_preparation", lambda pid: None)

    with TestClient(main.app) as client:
        resp = client.post("/api/preparations/test-id/submit")

        assert resp.status_code != 404


def test_html_escape_helper():
    from main import _h

    assert _h("<script>alert('xss')</script>") == "&lt;script&gt;alert(&#x27;xss&#x27;)&lt;/script&gt;"
    assert _h(None) == ""
    assert _h(42) == "42"


def test_render_prep_card_escapes_user_data():
    from main import _render_prep_card

    card = _render_prep_card({
        "preparation_id": 'xss";alert(1)//',
        "title": "<script>alert('title')</script>",
        "source": "<img src=x onerror=alert(1)>",
        "status": "ready_for_review<script>",
        "amount": 5000,
        "deadline": "2025-12-31",
        "priority_score": 8.5,
        "essay_prompt": "<b>Prompt</b><script>alert(1)</script>",
        "draft_content": "<script>steal()</script> essay text",
        "current_url": 'https://evil.com" onclick="alert(1)',
    })

    assert "<script>" not in card
    assert "<img" not in card
    assert "onerror=" not in card
    assert 'onclick="' not in card
    assert "&lt;script&gt;" in card
    assert "&quot;" in card


def test_verify_callback_secret_allows_when_no_secret_configured(monkeypatch):
    from main import _verify_callback_secret
    from unittest.mock import MagicMock

    monkeypatch.delenv("SCOUTSCHOLAR_CALLBACK_SECRET", raising=False)

    req = MagicMock()
    req.headers = {}
    req.query_params = {}

    assert _verify_callback_secret(req) is True


def test_verify_callback_secret_checks_bearer_header(monkeypatch):
    from main import _verify_callback_secret
    from unittest.mock import MagicMock

    monkeypatch.setenv("SCOUTSCHOLAR_CALLBACK_SECRET", "test-secret")

    req_wrong = MagicMock()
    req_wrong.headers = {"authorization": "Bearer wrong-secret"}
    req_wrong.query_params = {}
    assert _verify_callback_secret(req_wrong) is False

    req_right = MagicMock()
    req_right.headers = {"authorization": "Bearer test-secret"}
    req_right.query_params = {}
    assert _verify_callback_secret(req_right) is True


def test_verify_callback_secret_falls_back_to_query_param(monkeypatch):
    from main import _verify_callback_secret
    from unittest.mock import MagicMock

    monkeypatch.setenv("SCOUTSCHOLAR_CALLBACK_SECRET", "test-secret")

    req = MagicMock()
    req.headers = {}
    req.query_params = {"secret": "test-secret"}
    assert _verify_callback_secret(req) is True

    req_bad = MagicMock()
    req_bad.headers = {}
    req_bad.query_params = {"secret": "wrong"}
    assert _verify_callback_secret(req_bad) is False
