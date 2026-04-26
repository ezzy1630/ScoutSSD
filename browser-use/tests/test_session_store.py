from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path


def test_session_store_encrypts_blob_on_disk(tmp_path: Path):
    from session_store import SessionStore

    key = SessionStore.generate_key()
    store = SessionStore(tmp_path, key_provider=lambda: key)

    session_path = store.save_session("fastweb", {"cookies": [{"name": "session"}]})

    assert session_path.exists()
    raw = session_path.read_bytes()
    assert b"cookies" not in raw

    payload = store.load_session("fastweb")
    assert payload["cookies"][0]["name"] == "session"


def test_session_store_uses_injectable_key_provider(tmp_path: Path):
    from session_store import SessionStore

    observed: list[str] = []
    key = SessionStore.generate_key()

    def provider() -> bytes:
        observed.append("called")
        return key

    store = SessionStore(tmp_path, key_provider=provider)
    store.save_session("bold_org", {"state": "connected"})
    loaded = store.load_session("bold_org")

    assert observed
    assert loaded["state"] == "connected"


def test_source_connection_status_reports_expired_when_past_due():
    from session_store import derive_connection_status

    now = datetime(2026, 3, 27, 16, 0, tzinfo=timezone.utc)
    status = derive_connection_status(
        {
            "status": "connected",
            "expires_at": now - timedelta(minutes=1),
            "last_error": None,
        },
        now=now,
    )

    assert status == "expired"


def test_source_connection_status_reports_reauth_required_on_error():
    from session_store import derive_connection_status

    now = datetime(2026, 3, 27, 16, 0, tzinfo=timezone.utc)
    status = derive_connection_status(
        {
            "status": "connected",
            "expires_at": now + timedelta(hours=1),
            "last_error": "login expired",
        },
        now=now,
    )

    assert status == "reauth_required"


def test_load_saved_session_returns_none_when_missing(tmp_path: Path):
    from session_store import load_saved_session

    assert load_saved_session("scholarships360", root_dir=tmp_path) is None


def test_load_saved_session_returns_payload_when_present(tmp_path: Path):
    from session_store import SessionStore, load_saved_session

    key = SessionStore.generate_key()
    store = SessionStore(tmp_path, key_provider=lambda: key)
    store.save_session("bold_org", {"cookies": [{"name": "session", "value": "abc"}]})

    payload = load_saved_session("bold_org", root_dir=tmp_path, key_provider=lambda: key)

    assert payload == {"cookies": [{"name": "session", "value": "abc"}]}


def test_load_session_key_prefers_explicit_env(monkeypatch):
    from session_store import load_encryption_key

    monkeypatch.setenv("SCOUTSCHOLAR_SESSION_KEY", "test-key")

    assert load_encryption_key() == "test-key"


def test_load_encryption_key_persists_to_file_on_windows(tmp_path, monkeypatch):
    monkeypatch.delenv("SCOUTSCHOLAR_SESSION_KEY", raising=False)
    monkeypatch.setattr("session_store._windows_credential_password", lambda _: None)
    monkeypatch.setattr("session_store._set_windows_credential_password", lambda _a, _v: None)
    key_file = tmp_path / "session.key"
    monkeypatch.setattr("session_store.LINUX_KEY_PATH", key_file)

    from session_store import load_encryption_key

    key1 = load_encryption_key("win32")
    key2 = load_encryption_key("win32")
    assert key1 == key2, "Key should be stable across calls when persisted to file"
    assert key_file.exists(), "Key file should be written"
