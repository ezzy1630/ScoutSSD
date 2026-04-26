from __future__ import annotations

from pathlib import Path


def test_state_has_auth_artifacts_with_cookies():
    from source_connect import state_has_auth_artifacts

    assert state_has_auth_artifacts({"cookies": [{"name": "session"}], "origins": []}) is True


def test_state_has_auth_artifacts_with_origins_only():
    from source_connect import state_has_auth_artifacts

    assert state_has_auth_artifacts({"cookies": [], "origins": [{"origin": "https://example.com"}]}) is True


def test_state_has_auth_artifacts_false_when_empty():
    from source_connect import state_has_auth_artifacts

    assert state_has_auth_artifacts({"cookies": [], "origins": []}) is False


def test_state_has_fastweb_auth_cookie_requires_fastweb_session_cookie():
    from source_connect import state_has_authenticated_session

    assert (
        state_has_authenticated_session(
            "fastweb",
            {"cookies": [{"name": "_fastweb_session", "value": "abc"}], "origins": []},
        )
        is True
    )
    assert (
        state_has_authenticated_session(
            "fastweb",
            {"cookies": [{"name": "OptanonConsent", "value": "abc"}], "origins": []},
        )
        is False
    )


def test_persist_connected_session_writes_encrypted_session(tmp_path: Path, monkeypatch):
    from session_store import SessionStore
    from source_connect import persist_connected_session

    key = SessionStore.generate_key()
    store = SessionStore(tmp_path, key_provider=lambda: key)
    observed: dict[str, object] = {}

    monkeypatch.setattr(
        "source_connect.upsert_source_connection",
        lambda source_name, **kwargs: observed.update({"source_name": source_name, **kwargs}),
    )
    monkeypatch.setattr(
        "source_connect.log_system_event",
        lambda event_type, message, metadata=None: observed.update({"event_type": event_type, "metadata": metadata or {}}),
    )

    persist_connected_session(
        "fastweb",
        {"cookies": [{"name": "session", "value": "abc"}], "origins": []},
        store,
        "2026-03-27T23:00:00Z",
    )

    payload = store.load_session("fastweb")
    assert payload["cookies"][0]["name"] == "session"
    assert observed["source_name"] == "fastweb"
    assert observed["status"] == "connected"
    assert observed["event_type"] == "source_connected"


def test_active_connect_pid_returns_live_pid_only_for_connecting_state(monkeypatch):
    from source_connect import active_connect_pid

    monkeypatch.setattr("source_connect.pid_is_running", lambda pid: pid == 4321)

    assert active_connect_pid({"status": "connecting", "metadata": {"connect_pid": 4321}}) == 4321
    assert active_connect_pid({"status": "connecting", "metadata": {"connect_pid": 9999}}) is None
    assert active_connect_pid({"status": "connected", "metadata": {"connect_pid": 4321}}) is None


def test_spawn_connect_helper_reuses_existing_live_process(monkeypatch, tmp_path: Path):
    from source_connect import spawn_connect_helper

    helper_path = tmp_path / "connect_source_host.py"
    helper_path.write_text("print('helper')\n")
    observed = {"spawned": False}

    monkeypatch.setattr(
        "source_connect.get_source_connection",
        lambda source_name: {"status": "connecting", "metadata": {"connect_pid": 4321}},
    )
    monkeypatch.setattr("source_connect.pid_is_running", lambda pid: pid == 4321)
    monkeypatch.setattr(
        "source_connect.subprocess.Popen",
        lambda *args, **kwargs: observed.update({"spawned": True}),
    )

    result = spawn_connect_helper("fastweb", helper_path=helper_path, python_bin="python3")

    assert result["status"] == "connecting"
    assert result["pid"] == 4321
    assert observed["spawned"] is False


def test_spawn_connect_helper_records_new_pid(monkeypatch, tmp_path: Path):
    from source_connect import spawn_connect_helper

    helper_path = tmp_path / "connect_source_host.py"
    helper_path.write_text("print('helper')\n")
    observed: dict[str, object] = {}

    class FakeProcess:
        pid = 8765

    monkeypatch.setattr("source_connect.get_source_connection", lambda source_name: None)
    monkeypatch.setattr("source_connect.pid_is_running", lambda pid: False)
    monkeypatch.setattr(
        "source_connect.upsert_source_connection",
        lambda source_name, **kwargs: observed.update({"source_name": source_name, "upsert_kwargs": kwargs}),
    )
    monkeypatch.setattr(
        "source_connect.log_system_event",
        lambda event_type, message, metadata=None: observed.update(
            {"event_type": event_type, "message": message, "event_metadata": metadata or {}}
        ),
    )
    monkeypatch.setattr(
        "source_connect.subprocess.Popen",
        lambda *args, **kwargs: FakeProcess(),
    )

    result = spawn_connect_helper("fastweb", helper_path=helper_path, python_bin="python3")

    assert result["status"] == "connecting"
    assert result["pid"] == 8765
    assert observed["source_name"] == "fastweb"
    assert observed["upsert_kwargs"]["status"] == "connecting"
    assert observed["upsert_kwargs"]["metadata"]["connect_pid"] == 8765
    assert observed["event_type"] == "source_connect_requested"


def test_finish_connect_keeps_connected_status_once_session_saved(monkeypatch, tmp_path: Path):
    from session_store import SessionStore
    from source_connect import finalize_connect_attempt

    key = SessionStore.generate_key()
    store = SessionStore(tmp_path, key_provider=lambda: key)
    observed: dict[str, object] = {}

    monkeypatch.setattr(
        "source_connect.upsert_source_connection",
        lambda source_name, **kwargs: observed.update({"source_name": source_name, **kwargs}),
    )
    monkeypatch.setattr(
        "source_connect.log_system_event",
        lambda event_type, message, metadata=None: observed.update({"event_type": event_type}),
    )

    state = {"cookies": [{"name": "_fastweb_session", "value": "abc"}], "origins": []}
    finalize_connect_attempt(
        source_name="fastweb",
        best_state=state,
        session_saved=True,
        session_store=store,
        connected_at="2026-03-27T23:00:00Z",
    )

    assert observed == {}


def test_bootstrap_profile_from_chrome_copies_profile_snapshot(monkeypatch, tmp_path: Path):
    from source_connect import bootstrap_profile_from_chrome

    chrome_root = tmp_path / "Chrome"
    source_profile = chrome_root / "Default"
    source_profile.mkdir(parents=True)
    (chrome_root / "Local State").write_text("{}")
    (source_profile / "Cookies").write_text("cookie-db")
    (source_profile / "Preferences").write_text("{}")
    (source_profile / "Cache").mkdir()
    (source_profile / "Cache" / "ignored").write_text("cache")

    destination = tmp_path / "scout-profile"
    destination.mkdir()

    monkeypatch.setattr("source_connect.chrome_is_running", lambda: False)

    copied = bootstrap_profile_from_chrome(destination, chrome_root=chrome_root)

    assert copied is True
    assert (destination / "Local State").read_text() == "{}"
    assert (destination / "Default" / "Cookies").read_text() == "cookie-db"
    assert (destination / "Default" / "Preferences").read_text() == "{}"
    assert not (destination / "Default" / "Cache").exists()


def test_bootstrap_profile_from_chrome_skips_non_empty_destination(monkeypatch, tmp_path: Path):
    from source_connect import bootstrap_profile_from_chrome

    chrome_root = tmp_path / "Chrome"
    source_profile = chrome_root / "Default"
    source_profile.mkdir(parents=True)
    (source_profile / "Cookies").write_text("cookie-db")

    destination = tmp_path / "scout-profile"
    destination.mkdir()
    (destination / "Existing").write_text("keep")

    monkeypatch.setattr("source_connect.chrome_is_running", lambda: False)

    copied = bootstrap_profile_from_chrome(destination, chrome_root=chrome_root)

    assert copied is False
    assert not (destination / "Cookies").exists()


def test_bootstrap_profile_from_chrome_refuses_while_chrome_is_running(monkeypatch, tmp_path: Path):
    from source_connect import bootstrap_profile_from_chrome

    chrome_root = tmp_path / "Chrome"
    source_profile = chrome_root / "Default"
    source_profile.mkdir(parents=True)
    destination = tmp_path / "scout-profile"
    destination.mkdir()

    monkeypatch.setattr("source_connect.chrome_is_running", lambda: True)

    try:
        bootstrap_profile_from_chrome(destination, chrome_root=chrome_root)
    except RuntimeError as exc:
        assert "close chrome" in str(exc).lower()
    else:
        raise AssertionError("Expected RuntimeError when Chrome is running")


def test_chrome_is_running_wsl_fallback(monkeypatch):
    from unittest.mock import MagicMock

    calls = {"count": 0}

    def fake_run(cmd, **kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            return MagicMock(returncode=1, stdout="")
        return MagicMock(returncode=0, stdout="chrome.exe\n")

    monkeypatch.setattr("source_connect.subprocess.run", fake_run)
    monkeypatch.setattr("source_connect._is_wsl", lambda: True)

    from source_connect import chrome_is_running

    result = chrome_is_running()
    assert result is True


def test_detect_chrome_profile_root_for_windows(monkeypatch):
    from platform_host import chrome_profile_root

    monkeypatch.setenv("LOCALAPPDATA", r"C:\\Users\\YOUR_USERNAME\\AppData\\Local")

    assert str(chrome_profile_root("windows")).replace("/", "\\").endswith(r"Google\Chrome\User Data")
