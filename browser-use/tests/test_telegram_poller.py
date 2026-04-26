"""Tests for telegram_poller.py — parse_command and reconcile utilities."""
from __future__ import annotations


def test_parse_approve_url_from_message_text():
    from telegram_poller import parse_command

    text = "✅ Approve: http://localhost:8001/review/3fa85f64-5717-4562-b3fc-2c963f66afa6/approve"
    result = parse_command(text)

    assert result is not None
    assert result["action"] == "approve"
    assert result["preparation_id"] == "3fa85f64-5717-4562-b3fc-2c963f66afa6"


def test_parse_deny_url_from_message_text():
    from telegram_poller import parse_command

    text = "❌ http://localhost:8001/review/aaaabbbb-cccc-dddd-eeee-ffffffffffff/deny"
    result = parse_command(text)

    assert result is not None
    assert result["action"] == "deny"
    assert result["preparation_id"] == "aaaabbbb-cccc-dddd-eeee-ffffffffffff"


def test_parse_status_command():
    from telegram_poller import parse_command

    assert parse_command("/status") == {"action": "status"}
    assert parse_command("/STATUS") == {"action": "status"}
    assert parse_command("  /status  ") == {"action": "status"}


def test_parse_queue_and_sources_commands():
    from telegram_poller import parse_command

    assert parse_command("/queue") == {"action": "queue_summary"}
    assert parse_command("sources") == {"action": "source_summary"}


def test_parse_command_returns_none_for_unrelated_text():
    from telegram_poller import parse_command

    assert parse_command("Hello there!") is None
    assert parse_command("") is None
    assert parse_command("    ") is None


def test_parse_command_handles_path_only_approve():
    """A bare path (no host) should still be parsed."""
    from telegram_poller import parse_command

    text = "/review/11111111-2222-3333-4444-555555555555/approve"
    result = parse_command(text)

    assert result is not None
    assert result["action"] == "approve"
    assert result["preparation_id"] == "11111111-2222-3333-4444-555555555555"


def test_parse_command_handles_callback_style_approve():
    from telegram_poller import parse_command

    result = parse_command("approve:22222222-3333-4444-5555-666666666666")

    assert result == {
        "action": "approve",
        "preparation_id": "22222222-3333-4444-5555-666666666666",
    }


def test_parse_command_handles_connect_and_repair():
    from telegram_poller import parse_command

    assert parse_command("CONNECT bold_org") == {"action": "connect_source", "source_name": "bold_org"}
    assert parse_command("repair fastweb") == {"action": "repair_source", "source_name": "fastweb"}


def test_is_allowed_permits_any_when_no_env_set(monkeypatch):
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    from telegram_poller import _is_allowed

    assert _is_allowed("12345") is True
    assert _is_allowed(0) is True


def test_is_allowed_filters_by_configured_chat_id(monkeypatch):
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "99999")
    from telegram_poller import _is_allowed

    assert _is_allowed("99999") is True
    assert _is_allowed("11111") is False
