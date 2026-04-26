from __future__ import annotations

import os
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


def _clear_module():
    mods = [k for k in sys.modules if k.startswith("discord_bot")]
    for m in mods:
        del sys.modules[m]


def test_is_discord_configured_true():
    _clear_module()
    with patch.dict(os.environ, {"DISCORD_BOT_TOKEN": "test-token", "DISCORD_REVIEW_CHANNEL_ID": "12345"}, clear=False):
        from discord_bot import is_discord_configured

        assert is_discord_configured() is True


def test_is_discord_configured_false():
    _clear_module()
    env = os.environ.copy()
    env.pop("DISCORD_BOT_TOKEN", None)
    env.pop("DISCORD_REVIEW_CHANNEL_ID", None)
    with patch.dict(os.environ, env, clear=True):
        from discord_bot import is_discord_configured

        assert is_discord_configured() is False


@pytest.mark.asyncio
async def test_send_review_notification_not_configured():
    _clear_module()
    env = os.environ.copy()
    env.pop("DISCORD_BOT_TOKEN", None)
    env.pop("DISCORD_REVIEW_CHANNEL_ID", None)
    with patch.dict(os.environ, env, clear=True):
        from discord_bot import send_review_notification

        result = await send_review_notification("test-id")
        assert result is False


def test_build_review_embed():
    _clear_module()
    with patch.dict(os.environ, {"DISCORD_BOT_TOKEN": "t", "DISCORD_REVIEW_CHANNEL_ID": "1"}):
        from discord_bot import _build_review_embed

        prep = {"title": "Test Scholarship", "amount": 5000, "source": "test", "priority_score": 85.0, "status": "ready_for_review", "essay_status": "drafted", "deadline": "2025-12-01"}
        embed = _build_review_embed(prep)
        assert embed.title == "Test Scholarship"


def test_build_review_embed_minimal():
    _clear_module()
    with patch.dict(os.environ, {"DISCORD_BOT_TOKEN": "t", "DISCORD_REVIEW_CHANNEL_ID": "1"}):
        from discord_bot import _build_review_embed

        prep = {"title": "Minimal Prep", "source": "src", "priority_score": 50.0}
        embed = _build_review_embed(prep)
        assert embed.title == "Minimal Prep"


def test_load_channel_ids():
    _clear_module()
    with patch.dict(os.environ, {"DISCORD_BOT_TOKEN": "t", "DISCORD_REVIEW_CHANNEL_ID": "111", "DISCORD_ERROR_CHANNEL_ID": "222", "DISCORD_DIGEST_CHANNEL_ID": "333"}):
        from discord_bot import _load_channel_ids, _channel_cache

        _channel_cache.clear()
        ids = _load_channel_ids()
        assert ids["review"] == 111
        assert ids["errors"] == 222
        assert ids["digest"] == 333


def test_load_channel_ids_missing():
    _clear_module()
    env = os.environ.copy()
    env["DISCORD_BOT_TOKEN"] = "t"
    env["DISCORD_REVIEW_CHANNEL_ID"] = "111"
    env.pop("DISCORD_ERROR_CHANNEL_ID", None)
    env.pop("DISCORD_DIGEST_CHANNEL_ID", None)
    with patch.dict(os.environ, env, clear=True):
        from discord_bot import _load_channel_ids, _channel_cache

        _channel_cache.clear()
        ids = _load_channel_ids()
        assert ids["review"] == 111
        assert ids["errors"] is None
        assert ids["digest"] is None


def test_parse_int():
    _clear_module()
    with patch.dict(os.environ, {"DISCORD_BOT_TOKEN": "t", "DISCORD_REVIEW_CHANNEL_ID": "1"}):
        from discord_bot import _parse_int

        assert _parse_int("12345") == 12345
        assert _parse_int(None) is None
        assert _parse_int("") is None
        assert _parse_int("not-a-number") is None


@pytest.mark.asyncio
async def test_send_simple_message_no_channel():
    _clear_module()
    env = os.environ.copy()
    env.pop("DISCORD_BOT_TOKEN", None)
    env.pop("DISCORD_REVIEW_CHANNEL_ID", None)
    env.pop("DISCORD_ERROR_CHANNEL_ID", None)
    with patch.dict(os.environ, env, clear=True):
        from discord_bot import send_simple_message

        result = await send_simple_message("test", channel="errors")
        assert result is False


@pytest.mark.asyncio
async def test_send_submission_result_not_configured():
    _clear_module()
    env = os.environ.copy()
    env.pop("DISCORD_BOT_TOKEN", None)
    env.pop("DISCORD_REVIEW_CHANNEL_ID", None)
    with patch.dict(os.environ, env, clear=True):
        from discord_bot import send_submission_result

        result = await send_submission_result("prep-123", True, "details")
        assert result is False
