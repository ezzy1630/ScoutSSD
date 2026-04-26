"""Telegram notification helpers for review packets."""
from __future__ import annotations

import os
from typing import Dict

import httpx

from repositories import (
    get_preparation_with_draft,
    log_system_event,
    record_telegram_notification,
)


def _bot_token() -> str | None:
    return os.getenv("TELEGRAM_BOT_TOKEN")


def _chat_id() -> str | None:
    return os.getenv("TELEGRAM_CHAT_ID")


def _ops_url() -> str:
    return os.getenv("SCOUTSCHOLAR_OPS_URL", "http://localhost:8001").rstrip("/")


def telegram_enabled() -> bool:
    return bool(_bot_token() and _chat_id())


def _truncate(text: str, max_chars: int = 3500) -> str:
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + "\n...[truncated]"


def _format_review_packet(prep: Dict) -> str:
    ops = _ops_url()
    prep_id = str(prep.get("preparation_id") or prep.get("id") or "")
    title = str(prep.get("title") or "Unknown scholarship")
    source = str(prep.get("source") or "")
    amount = prep.get("amount")
    deadline = prep.get("deadline")
    essay_prompt = str(prep.get("essay_prompt") or "")
    draft = str(prep.get("draft_content") or "")
    current_url = str(prep.get("current_url") or "")
    priority_score = prep.get("priority_score")

    lines: list[str] = [f"Review ready: {title}", ""]

    if amount:
        lines.append(f"Amount: ${amount:,.0f}" if isinstance(amount, (int, float)) else f"Amount: {amount}")
    if deadline:
        lines.append(f"Deadline: {deadline}")
    if source:
        lines.append(f"Source: {source}")
    if priority_score is not None:
        lines.append(f"Score: {priority_score:.1f}/100")
    if current_url:
        lines.append(f"URL: {current_url}")

    if essay_prompt:
        prompt_preview = essay_prompt[:250] + ("..." if len(essay_prompt) > 250 else "")
        lines.extend(["", f"Essay prompt: {prompt_preview}"])

    if draft:
        draft_preview = draft[:1000] + ("\n...[see full draft in UI]" if len(draft) > 1000 else "")
        lines.extend(["", "Draft essay:", draft_preview])

    lines.extend(
        [
            "",
            f"Approve: {ops}/review/{prep_id}/approve",
            f"Deny: {ops}/review/{prep_id}/deny",
            f"UI: {ops}/ops/ui",
        ]
    )
    return _truncate("\n".join(lines))


def _review_reply_markup(preparation_id: str) -> dict:
    ops = _ops_url()
    prep_token = preparation_id[:12]
    return {
        "inline_keyboard": [
            [
                {"text": "Approve", "callback_data": f"approve:{preparation_id}"},
                {"text": "Deny", "callback_data": f"deny:{preparation_id}"},
            ],
            [
                {"text": "Status", "callback_data": "status"},
                {"text": "Queue", "callback_data": "queue_summary"},
            ],
            [
                {"text": "Open UI", "url": f"{ops}/ops/ui"},
                {"text": f"Copy ID {prep_token}", "callback_data": f"prep:{preparation_id}"},
            ],
        ]
    }


async def send_review_notification(preparation_id: str) -> bool:
    """Send a Telegram review packet for the given preparation."""
    if not telegram_enabled():
        log_system_event(
            "telegram_skipped",
            "Telegram not configured - TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID missing",
            {"preparation_id": preparation_id},
        )
        return False

    prep = get_preparation_with_draft(preparation_id)
    if not prep:
        return False

    text = _format_review_packet(prep)
    token = _bot_token()
    chat_id = _chat_id()

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={
                    "chat_id": chat_id,
                    "text": text,
                    "disable_web_page_preview": True,
                    "reply_markup": _review_reply_markup(preparation_id),
                },
            )
            data = response.json()
            ok = bool(data.get("ok"))
            message_id = str(data.get("result", {}).get("message_id", ""))

            record_telegram_notification(
                preparation_id,
                message_id=message_id,
                chat_id=str(chat_id),
                status="sent" if ok else "failed",
                metadata={"response_code": response.status_code, "ok": ok},
            )
            log_system_event(
                "telegram_sent" if ok else "telegram_failed",
                f"Telegram notification {'sent' if ok else 'failed'} for preparation {preparation_id}",
                {"preparation_id": preparation_id, "ok": ok, "message_id": message_id},
            )
            return ok
    except Exception as exc:
        record_telegram_notification(
            preparation_id,
            status="failed",
            metadata={"error": str(exc)},
        )
        log_system_event(
            "telegram_error",
            f"Telegram send error for preparation {preparation_id}: {exc}",
            {"preparation_id": preparation_id, "error": str(exc)},
        )
        return False


async def send_simple_message(text: str) -> bool:
    """Send a plain text message to the configured Telegram chat."""
    if not telegram_enabled():
        return False
    token = _bot_token()
    chat_id = _chat_id()
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": chat_id, "text": _truncate(text), "disable_web_page_preview": True},
            )
            return bool(response.json().get("ok"))
    except Exception:
        return False
