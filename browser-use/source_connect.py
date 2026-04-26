from __future__ import annotations

import asyncio
import json
import logging
import os
import signal
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
import shutil

logger = logging.getLogger(__name__)

from platform_host import chrome_profile_root
from model_router import env_truthy
from repositories import get_source_connection, log_system_event, upsert_source_connection
from session_store import SessionStore


CHROME_PROFILE_ROOT = chrome_profile_root()
CHROME_PROFILE_EXCLUDES = shutil.ignore_patterns(
    "Cache",
    "Code Cache",
    "GPUCache",
    "GrShaderCache",
    "GraphiteDawnCache",
    "ShaderCache",
    "Crashpad",
)


def state_has_auth_artifacts(state: dict | None) -> bool:
    if not state:
        return False
    return bool(state.get("cookies") or state.get("origins"))


def state_has_authenticated_session(source_name: str, state: dict | None) -> bool:
    if not state_has_auth_artifacts(state):
        return False
    cookies = state.get("cookies", []) if state else []
    cookie_names = {str(cookie.get("name")) for cookie in cookies if cookie.get("name")}
    if source_name == "fastweb":
        return "_fastweb_session" in cookie_names
    return True


def persist_connected_session(
    source_name: str,
    state: dict,
    session_store: SessionStore,
    connected_at: str,
) -> None:
    session_path = session_store.save_session(source_name, state)
    upsert_source_connection(
        source_name,
        status="connected",
        session_path=str(session_path),
        connected_at=connected_at,
        last_verified_at=connected_at,
        expires_at=None,
        last_error=None,
        metadata={
            "cookie_count": len(state.get("cookies", [])),
            "origin_count": len(state.get("origins", [])),
        },
    )
    log_system_event(
        "source_connected",
        f"Saved authenticated session for {source_name}",
        {"source": source_name, "session_path": str(session_path)},
    )


def chrome_is_running() -> bool:
    try:
        completed = subprocess.run(
            ["pgrep", "-x", "Google Chrome"],
            check=False,
            capture_output=True,
            text=True,
        )
        if completed.returncode == 0 and completed.stdout.strip():
            return True
    except Exception:
        logger.warning("Failed to check if Chrome is running via pgrep", exc_info=True)
    try:
        from platform_host import _is_wsl
        if _is_wsl():
            completed = subprocess.run(
                ["powershell.exe", "-NoProfile", "-Command", "Get-Process -Name chrome -ErrorAction SilentlyContinue"],
                check=False,
                capture_output=True,
                text=True,
            )
            return completed.returncode == 0 and bool(completed.stdout.strip())
    except Exception:
        logger.warning("Failed to check if Chrome is running via PowerShell", exc_info=True)
    return False


def _chrome_profile_dir(chrome_root: Path | None = None, profile_name: str | None = None) -> Path | None:
    root = chrome_root or CHROME_PROFILE_ROOT
    candidate = root / (profile_name or os.getenv("SCOUTSCHOLAR_CHROME_PROFILE_NAME", "Default"))
    if candidate.exists() and candidate.is_dir():
        return candidate
    return None


def bootstrap_profile_from_chrome(
    destination_profile_dir: Path,
    *,
    chrome_root: Path | None = None,
    profile_name: str | None = None,
) -> bool:
    result = seed_source_profile_from_chrome(
        destination_profile_dir,
        chrome_root=chrome_root,
        profile_name=profile_name,
    )
    if result["reason"] == "chrome_running":
        raise RuntimeError("Close Chrome before importing an existing Chrome session snapshot.")
    return bool(result["seeded"])


def seed_source_profile_from_chrome(
    destination_root: Path,
    *,
    chrome_root: Path | None = None,
    profile_name: str | None = None,
) -> dict[str, object]:
    destination_root.mkdir(parents=True, exist_ok=True)
    if any(destination_root.iterdir()):
        return {"seeded": False, "reason": "target_not_empty"}
    if chrome_is_running():
        return {"seeded": False, "reason": "chrome_running"}

    root = chrome_root or CHROME_PROFILE_ROOT
    resolved_profile_name = profile_name or os.getenv("SCOUTSCHOLAR_CHROME_PROFILE_NAME", "Default")
    source_profile = _chrome_profile_dir(chrome_root=root, profile_name=resolved_profile_name)
    if source_profile is None:
        return {"seeded": False, "reason": "no_source_profile"}

    local_state = root / "Local State"
    if local_state.exists() and local_state.is_file():
        shutil.copy2(local_state, destination_root / "Local State")

    target_profile = destination_root / resolved_profile_name
    shutil.copytree(source_profile, target_profile, ignore=CHROME_PROFILE_EXCLUDES, dirs_exist_ok=True)
    return {"seeded": True, "reason": "seeded", "profile_name": resolved_profile_name}


def finalize_connect_attempt(
    *,
    source_name: str,
    best_state: dict | None,
    session_saved: bool,
    session_store: SessionStore,
    connected_at: str | None,
) -> None:
    if best_state and not session_saved:
        persist_connected_session(
            source_name,
            best_state,
            session_store,
            connected_at or datetime.now(timezone.utc).isoformat(),
        )
        return
    if session_saved:
        return
    upsert_source_connection(
        source_name,
        status="reauth_required",
        last_error="No usable authenticated session captured",
    )
    log_system_event(
        "source_connect_failed",
        f"No authenticated session captured for {source_name}",
        {"source": source_name},
    )


def pid_is_running(pid: int | str | None) -> bool:
    if pid is None:
        return False
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except (TypeError, ValueError):
        return False
    return True


def active_connect_pid(connection: dict | None) -> int | None:
    if not connection or connection.get("status") != "connecting":
        return None
    metadata = connection.get("metadata") or {}
    if not isinstance(metadata, dict):
        return None
    pid = metadata.get("connect_pid")
    if not pid_is_running(pid):
        return None
    return int(pid)


def spawn_connect_helper(
    source_name: str,
    *,
    helper_path: Path,
    python_bin: str | None = None,
) -> dict[str, object]:
    connection = get_source_connection(source_name)
    existing_pid = active_connect_pid(connection)
    if existing_pid is not None:
        return {"status": "connecting", "pid": existing_pid}

    if not helper_path.exists():
        raise FileNotFoundError(f"Connect helper not found: {helper_path}")

    process = subprocess.Popen(
        [python_bin or sys.executable, str(helper_path), source_name],
        cwd=str(helper_path.parent),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    metadata = dict(connection.get("metadata") or {}) if connection else {}
    metadata.update(
        {
            "connect_pid": process.pid,
            "connect_started_at": datetime.now(timezone.utc).isoformat(),
        }
    )
    upsert_source_connection(
        source_name,
        status="connecting",
        last_error=None,
        metadata=metadata,
    )
    log_system_event(
        "source_connect_requested",
        f"Started interactive source connect for {source_name}",
        {"source": source_name, "pid": process.pid},
    )
    return {"status": "connecting", "pid": process.pid}


async def run_interactive_source_connect(
    source_name: str,
    config_path: Path,
    session_store: SessionStore,
    *,
    browser_channel: str = "chrome",
) -> None:
    from playwright.async_api import async_playwright

    config = json.loads(config_path.read_text())
    connect_url = config.get("connect_url") or config["url"]
    best_state: dict | None = None
    context = None
    page = None
    connected_at: str | None = None
    session_saved = False
    profile_name = os.getenv("SCOUTSCHOLAR_CHROME_PROFILE_NAME", "Default")
    profile_dir = session_store.root_dir.parent / "profiles" / source_name
    profile_dir.mkdir(parents=True, exist_ok=True)
    if env_truthy("SCOUTSCHOLAR_BOOTSTRAP_FROM_CHROME_PROFILE", default=True):
        result = seed_source_profile_from_chrome(profile_dir, profile_name=profile_name)
        if result["seeded"]:
            log_system_event(
                "source_connect_bootstrap",
                f"Bootstrapped {source_name} profile from local Chrome snapshot",
                {"source": source_name, "profile_dir": str(profile_dir), "profile_name": profile_name},
            )
        elif result["reason"] == "chrome_running":
            log_system_event(
                "source_connect_bootstrap_skipped",
                f"Skipped Chrome profile bootstrap for {source_name}",
                {"source": source_name, "reason": "Close Chrome before importing an existing Chrome session snapshot."},
            )

    upsert_source_connection(source_name, status="connecting", last_error=None)
    log_system_event(
        "source_connect_started",
        f"Opened interactive login for {source_name}",
        {"source": source_name, "url": connect_url},
    )

    try:
        async with async_playwright() as playwright:
            context = await playwright.chromium.launch_persistent_context(
                user_data_dir=str(profile_dir),
                channel=browser_channel,
                headless=False,
                args=["--no-first-run", "--no-default-browser-check", f"--profile-directory={profile_name}"],
                viewport=None,
            )
            page = context.pages[0] if context.pages else await context.new_page()
            if page.url in {"", "about:blank"}:
                await page.goto(str(connect_url), wait_until="domcontentloaded", timeout=30000)

        for _ in range(300):
            await asyncio.sleep(2)
            try:
                state = await context.storage_state()
            except Exception:
                logger.warning("Failed to get storage state during interactive connect for %s", source_name, exc_info=True)
                break
            if state_has_authenticated_session(source_name, state):
                best_state = state
                connected_at = datetime.now(timezone.utc).isoformat()
                if not session_saved:
                    persist_connected_session(
                        source_name,
                        best_state,
                        session_store,
                        connected_at,
                    )
                    session_saved = True
                break
            if not context.pages:
                break

            finalize_connect_attempt(
                source_name=source_name,
                best_state=best_state,
                session_saved=session_saved,
                session_store=session_store,
                connected_at=connected_at,
            )
    except Exception as exc: # pragma: no cover - runtime protection
        logger.error("Interactive connect failed for %s: %s", source_name, exc, exc_info=True)
        if best_state and not session_saved:
            persist_connected_session(
                source_name,
                best_state,
                session_store,
                connected_at or datetime.now(timezone.utc).isoformat(),
            )
        else:
            upsert_source_connection(source_name, status="failed", last_error=str(exc))
            log_system_event(
                "source_connect_failed",
                f"Interactive login failed for {source_name}",
                {"source": source_name, "error": str(exc)},
            )
    finally:
        if context is not None:
            try:
                await context.close()
            except Exception:
                logger.warning("Failed to close Playwright context for %s", source_name, exc_info=True)
