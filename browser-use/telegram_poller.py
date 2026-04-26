"""Long-polling Telegram bot for ScoutScholar review approvals."""
from __future__ import annotations

import asyncio
import logging
import os
import re
import sys
from typing import Any, Dict, List

import httpx
from fastapi import FastAPI, Header, HTTPException
from dotenv import load_dotenv

from model_router import env_truthy

load_dotenv()

logger = logging.getLogger("telegram_poller")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

OPERATOR_TOKEN_HEADER = "X-ScoutScholar-Operator-Token"
TELEGRAM_WEBHOOK_SECRET_HEADER = "X-Telegram-Bot-Api-Secret-Token"
_TELEGRAM_BASE = "https://api.telegram.org/bot{token}/{method}"
webhook_app = FastAPI(title="ScoutScholar Telegram Webhook")


def _bot_token() -> str:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    if not token:
        logger.error("TELEGRAM_BOT_TOKEN is not set - poller cannot start.")
        sys.exit(1)
    return token


def _allowed_chat_id() -> str | None:
    return os.getenv("TELEGRAM_CHAT_ID")


def _ops_url() -> str:
    return os.getenv("SCOUTSCHOLAR_OPS_URL", "http://localhost:8001").rstrip("/")


def _webhook_mode_enabled() -> bool:
    return env_truthy("SCOUTSCHOLAR_TELEGRAM_WEBHOOK_MODE", default=False)


def _webhook_url() -> str:
    return os.getenv("SCOUTSCHOLAR_TELEGRAM_WEBHOOK_URL", "").strip()


def _webhook_secret() -> str:
    return os.getenv("SCOUTSCHOLAR_TELEGRAM_WEBHOOK_SECRET", "").strip()


def _webhook_port() -> int:
    return int(os.getenv("SCOUTSCHOLAR_TELEGRAM_WEBHOOK_PORT", "8010"))


def _operator_token() -> str:
    return os.getenv("SCOUTSCHOLAR_OPERATOR_TOKEN", "").strip()


def _api_headers() -> Dict[str, str]:
    token = _operator_token()
    return {OPERATOR_TOKEN_HEADER: token} if token else {}


async def _tg_post(client: httpx.AsyncClient, method: str, payload: Dict[str, Any]) -> Dict:
    token = _bot_token()
    url = _TELEGRAM_BASE.format(token=token, method=method)
    try:
        response = await client.post(url, json=payload, timeout=20)
        return response.json()
    except Exception as exc:
        logger.warning("Telegram %s failed: %s", method, exc)
        return {"ok": False}


async def _tg_get_updates(
    client: httpx.AsyncClient,
    offset: int | None,
    timeout: int = 30,
) -> Dict:
    token = _bot_token()
    params: Dict[str, Any] = {
        "timeout": timeout,
        "limit": 100,
        "allowed_updates": ["message", "callback_query"],
    }
    if offset is not None:
        params["offset"] = offset
    url = _TELEGRAM_BASE.format(token=token, method="getUpdates")
    try:
        response = await client.get(url, params=params, timeout=timeout + 5)
        return response.json()
    except Exception as exc:
        logger.warning("getUpdates failed: %s", exc)
        return {"ok": False, "result": []}


async def _reply(
    client: httpx.AsyncClient,
    chat_id: int | str,
    text: str,
    *,
    reply_markup: dict | None = None,
) -> None:
    payload: Dict[str, Any] = {
        "chat_id": chat_id,
        "text": text,
        "disable_web_page_preview": True,
    }
    if reply_markup is not None:
        payload["reply_markup"] = reply_markup
    await _tg_post(client, "sendMessage", payload)


UUID_RE = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
    re.IGNORECASE,
)

APPROVE_RE = re.compile(
    r"/review/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/approve",
    re.IGNORECASE,
)

DENY_RE = re.compile(
    r"/review/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/deny",
    re.IGNORECASE,
)


def _extract_uuid(text: str) -> str | None:
    match = UUID_RE.search(text)
    return match.group(0) if match else None


def parse_command(text: str) -> Dict[str, str] | None:
    """Return a normalized action payload or None."""
    text = text.strip()
    if not text:
        return None

    lowered = text.lower()
    if lowered in {"/status", "/status@scoutscholarbot", "status"}:
        return {"action": "status"}
    if lowered in {"/queue", "/queue@scoutscholarbot", "queue", "summary", "queue_summary"}:
        return {"action": "queue_summary"}
    if lowered in {"/sources", "/sources@scoutscholarbot", "sources", "source_summary"}:
        return {"action": "source_summary"}

    if lowered.startswith("approve:"):
        uuid = _extract_uuid(text)
        if uuid:
            return {"action": "approve", "preparation_id": uuid}
    if lowered.startswith("deny:"):
        uuid = _extract_uuid(text)
        if uuid:
            return {"action": "deny", "preparation_id": uuid}
    if lowered.startswith("prep:"):
        uuid = _extract_uuid(text)
        if uuid:
            return {"action": "prep", "preparation_id": uuid}

    match = APPROVE_RE.search(text)
    if match:
        return {"action": "approve", "preparation_id": match.group(1)}
    match = DENY_RE.search(text)
    if match:
        return {"action": "deny", "preparation_id": match.group(1)}

    parts = text.split()
    if len(parts) >= 2:
        verb = parts[0].lower()
        tail = " ".join(parts[1:]).strip()
        if verb in {"approve", "/approve"}:
            uuid = _extract_uuid(tail)
            if uuid:
                return {"action": "approve", "preparation_id": uuid}
        if verb in {"deny", "/deny"}:
            uuid = _extract_uuid(tail)
            if uuid:
                return {"action": "deny", "preparation_id": uuid}
        if verb in {"connect", "/connect"}:
            return {"action": "connect_source", "source_name": tail}
        if verb in {"repair", "/repair"}:
            return {"action": "repair_source", "source_name": tail}

    return None


async def api_approve(client: httpx.AsyncClient, preparation_id: str) -> Dict:
    url = f"{_ops_url()}/review/{preparation_id}/approve"
    try:
        resp = await client.post(url, json={}, timeout=15, headers=_api_headers())
        return resp.json()
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


async def api_deny(client: httpx.AsyncClient, preparation_id: str, comment: str | None = None) -> Dict:
    url = f"{_ops_url()}/review/{preparation_id}/deny"
    payload: Dict[str, Any] = {}
    if comment:
        payload["comment"] = comment
    try:
        resp = await client.post(url, json=payload, timeout=15, headers=_api_headers())
        return resp.json()
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


async def api_status(client: httpx.AsyncClient) -> str:
    try:
        supervisor_resp = await client.get(f"{_ops_url()}/supervisor/status", timeout=10, headers=_api_headers())
        supervisor = supervisor_resp.json()
        openclaw_resp = await client.get(f"{_ops_url()}/openclaw/status", timeout=10, headers=_api_headers())
        openclaw = openclaw_resp.json()
        counts = supervisor.get("counts", {})
        build_mode = openclaw.get("build_mode", False)
        safe_mode = openclaw.get("safe_mode", False)
        running = supervisor.get("running", False)
        last_action = supervisor.get("last_action", {})
        lines = [
            "ScoutScholar status",
            "",
            f"Supervisor: {'running' if running else 'stopped'}",
            f"Build mode: {'on' if build_mode else 'off'}",
            f"Safe mode: {'on' if safe_mode else 'off'}",
            f"Total scholarships: {counts.get('scholarship_count', '—')}",
            f"Ready for review: {counts.get('ready_for_review', 0)}",
            f"Research ready: {counts.get('research_ready', 0)}",
            f"Approved to submit: {counts.get('approved_to_submit', 0)}",
            f"Blocked: {counts.get('blocked_action_needed', 0)}",
            f"Submitted: {counts.get('submitted', 0)}",
            f"Last action: {last_action.get('type', 'idle')}",
        ]
        return "\n".join(lines)
    except Exception as exc:
        return f"Could not reach ScoutScholar API: {exc}"


async def api_source_summary(client: httpx.AsyncClient) -> str:
    try:
        resp = await client.get(f"{_ops_url()}/sources/status", timeout=10, headers=_api_headers())
        data = resp.json()
        sources = data.get("sources", [])
        if not sources:
            return "No source status rows were returned."
        lines = ["Source status", ""]
        for source in sources[:20]:
            name = str(source.get("source_name") or "unknown")
            status = str(source.get("status") or "unknown")
            connected_at = str(source.get("connected_at") or "")
            suffix = f" (connected {connected_at})" if connected_at else ""
            lines.append(f"- {name}: {status}{suffix}")
        if len(sources) > 20:
            lines.append(f"... and {len(sources) - 20} more")
        return "\n".join(lines)
    except Exception as exc:
        return f"Could not read source status: {exc}"


async def api_connect_source(client: httpx.AsyncClient, source_name: str) -> Dict:
    url = f"{_ops_url()}/sources/connect"
    try:
        resp = await client.post(
            url,
            json={"source": source_name},
            timeout=15,
            headers={**_api_headers(), "Content-Type": "application/json"},
        )
        return resp.json()
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


async def api_reconcile(client: httpx.AsyncClient) -> Dict:
    try:
        resp = await client.post(f"{_ops_url()}/ops/reconcile", timeout=15, headers=_api_headers())
        return resp.json()
    except Exception as exc:
        logger.warning("Reconcile call failed: %s", exc)
        return {"ok": False, "error": str(exc)}


async def api_set_webhook(client: httpx.AsyncClient, webhook_url: str) -> Dict:
    payload: Dict[str, Any] = {"url": webhook_url}
    secret = _webhook_secret()
    if secret:
        payload["secret_token"] = secret
    try:
        resp = await client.post(
            f"{_TELEGRAM_BASE.format(token=_bot_token(), method='setWebhook')}",
            json=payload,
            timeout=15,
        )
        return resp.json()
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


async def api_delete_webhook(client: httpx.AsyncClient) -> Dict:
    try:
        resp = await client.post(
            f"{_TELEGRAM_BASE.format(token=_bot_token(), method='deleteWebhook')}",
            json={"drop_pending_updates": True},
            timeout=15,
        )
        return resp.json()
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _is_allowed(chat_id: int | str) -> bool:
    allowed = _allowed_chat_id()
    if not allowed:
        return True
    return str(chat_id) == str(allowed)


def _startup_markup() -> dict:
    return {
        "inline_keyboard": [
            [
                {"text": "Status", "callback_data": "status"},
                {"text": "Queue", "callback_data": "queue_summary"},
                {"text": "Sources", "callback_data": "source_summary"},
            ]
        ]
    }


async def _send_startup_notice(client: httpx.AsyncClient) -> None:
    chat_id = _allowed_chat_id()
    if not chat_id:
        return
    status_text = await api_status(client)
    source_text = await api_source_summary(client)
    await _reply(
        client,
        chat_id,
        f"{status_text}\n\n{source_text}",
        reply_markup=_startup_markup(),
    )


@webhook_app.post("/telegram/webhook")
async def telegram_webhook(update: Dict[str, Any], x_telegram_bot_api_secret_token: str | None = Header(default=None)):
    expected = _webhook_secret()
    if expected and x_telegram_bot_api_secret_token != expected:
        raise HTTPException(403, "Invalid Telegram webhook secret token")

    async with httpx.AsyncClient() as client:
        await handle_update(client, update)
    return {"ok": True}


async def handle_update(client: httpx.AsyncClient, update: Dict) -> None:
    message = update.get("message") or update.get("callback_query", {}).get("message")
    callback_query = update.get("callback_query")

    if callback_query:
        chat_id = callback_query.get("from", {}).get("id") or (message or {}).get("chat", {}).get("id")
        text = callback_query.get("data", "")
        callback_id = callback_query.get("id")
        if callback_id:
            await _tg_post(client, "answerCallbackQuery", {"callback_query_id": callback_id})
    elif message:
        chat_id = message.get("chat", {}).get("id")
        text = message.get("text") or ""
    else:
        return

    if not chat_id or not _is_allowed(chat_id):
        logger.debug("Ignoring update from unauthorized chat_id: %s", chat_id)
        return

    command = parse_command(text)
    if not command:
        return

    action = command["action"]

    if action == "status":
        await _reply(client, chat_id, await api_status(client), reply_markup=_startup_markup())
        return

    if action == "queue_summary":
        await _reply(client, chat_id, await api_status(client), reply_markup=_startup_markup())
        return

    if action == "source_summary":
        await _reply(client, chat_id, await api_source_summary(client), reply_markup=_startup_markup())
        return

    if action == "prep":
        prep_id = command["preparation_id"]
        await _reply(client, chat_id, f"Preparation id: `{prep_id}`")
        return

    if action == "connect_source":
        source_name = command.get("source_name", "").strip()
        if not source_name:
            await _reply(client, chat_id, "Missing source name.")
            return
        result = await api_connect_source(client, source_name)
        if result.get("ok") or result.get("status") == "connecting":
            await _reply(client, chat_id, f"Connecting source `{source_name}`.")
        else:
            err = result.get("error") or result.get("detail") or "unknown error"
            await _reply(client, chat_id, f"Could not connect `{source_name}`: {err}")
        return

    if action == "repair_source":
        source_name = command.get("source_name", "").strip()
        await _reply(
            client,
            chat_id,
            f"Repair mode is not exposed yet for `{source_name or 'this source'}`. Open the dashboard or use the source connect flow.",
        )
        return

    if action == "approve":
        prep_id = command["preparation_id"]
        result = await api_approve(client, prep_id)
        if result.get("ok"):
            await _reply(client, chat_id, f"Approved `{prep_id[:8]}...` for submission.")
        else:
            err = result.get("error") or result.get("detail") or "unknown error"
            await _reply(client, chat_id, f"Approval failed for `{prep_id[:8]}...`: {err}")
        return

    if action == "deny":
        prep_id = command["preparation_id"]
        result = await api_deny(client, prep_id)
        if result.get("ok"):
            await _reply(client, chat_id, f"Denied `{prep_id[:8]}...`.")
        else:
            err = result.get("error") or result.get("detail") or "unknown error"
            await _reply(client, chat_id, f"Deny failed for `{prep_id[:8]}...`: {err}")
        return


async def run_poller() -> None:
    logger.info("ScoutScholar Telegram poller starting...")
    logger.info("  Ops URL: %s", _ops_url())
    logger.info("  Allowed chat_id: %s", _allowed_chat_id() or "(any)")

    offset: int | None = None
    consecutive_errors = 0

    async with httpx.AsyncClient() as client:
        recon = await api_reconcile(client)
        logger.info("Startup reconcile: %s", recon)
        await _send_startup_notice(client)

        while True:
            try:
                data = await _tg_get_updates(client, offset)
                consecutive_errors = 0

                if not data.get("ok"):
                    logger.warning("getUpdates returned not-ok: %s", data)
                    await asyncio.sleep(5)
                    continue

                updates: List[Dict] = data.get("result", [])
                for update in updates:
                    update_id = int(update.get("update_id", 0))
                    offset = update_id + 1
                    try:
                        await handle_update(client, update)
                    except Exception as exc:
                        logger.error("Error handling update %d: %s", update_id, exc)

            except asyncio.CancelledError:
                logger.info("Poller cancelled - shutting down.")
                break
            except Exception as exc:
                consecutive_errors += 1
                backoff = min(120, 2**consecutive_errors)
                logger.error("Polling error (attempt %d): %s - retrying in %ds", consecutive_errors, exc, backoff)
                await asyncio.sleep(backoff)


async def run_webhook_mode() -> None:
    webhook_url = _webhook_url()
    if not webhook_url:
        raise RuntimeError("SCOUTSCHOLAR_TELEGRAM_WEBHOOK_URL must be set in webhook mode.")

    async with httpx.AsyncClient() as client:
        recon = await api_reconcile(client)
        logger.info("Startup reconcile: %s", recon)
        webhook_result = await api_set_webhook(client, webhook_url)
        logger.info("Webhook configured: %s", webhook_result)
        await _send_startup_notice(client)

    import uvicorn

    uvicorn.run(
        webhook_app,
        host="0.0.0.0",
        port=_webhook_port(),
        log_level="info",
    )


def main() -> None:
    try:
        if _webhook_mode_enabled():
            asyncio.run(run_webhook_mode())
        else:
            asyncio.run(run_poller())
    except KeyboardInterrupt:
        logger.info("Poller stopped by user.")


if __name__ == "__main__":
    main()
