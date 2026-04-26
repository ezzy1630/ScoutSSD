from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
import os
import secrets
import subprocess
import sys
from pathlib import Path
from typing import Callable, Dict, Optional

from cryptography.fernet import Fernet

logger = logging.getLogger(__name__)


KEYCHAIN_SERVICE = "ScoutScholar Session Vault"
WINDOWS_CREDENTIAL_TARGET = "ScoutScholarSessionVault"
LINUX_KEY_PATH = Path.home() / ".config" / "scoutscholar" / "session.key"


def derive_connection_status(connection: Dict[str, object] | None, *, now: datetime | None = None) -> str:
    if not connection:
        return "never_connected"

    reference_now = now or datetime.now(timezone.utc)
    status = str(connection.get("status") or "never_connected")
    expires_at = connection.get("expires_at")
    last_error = connection.get("last_error")

    if status == "connecting":
        return "connecting"
    if last_error:
        return "reauth_required"
    if expires_at:
        expires_dt = expires_at if isinstance(expires_at, datetime) else datetime.fromisoformat(str(expires_at)).replace(tzinfo=timezone.utc) if str(expires_at) else None
        if expires_dt and expires_dt <= reference_now:
            return "expired"
    return status


class SessionStore:
    def __init__(
        self,
        root_dir: Path,
        *,
        key_provider: Callable[[], bytes] | None = None,
    ):
        self.root_dir = root_dir
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self._key_provider = key_provider or self._default_key_provider

    @staticmethod
    def generate_key() -> bytes:
        return Fernet.generate_key()

    def session_path(self, source_name: str) -> Path:
        return self.root_dir / f"{source_name}.session"

    def save_session(self, source_name: str, payload: Dict[str, object]) -> Path:
        encrypted = self._fernet().encrypt(json.dumps(payload).encode("utf-8"))
        path = self.session_path(source_name)
        path.write_bytes(encrypted)
        return path

    def load_session(self, source_name: str) -> Dict[str, object]:
        path = self.session_path(source_name)
        raw = path.read_bytes()
        decrypted = self._fernet().decrypt(raw)
        return json.loads(decrypted.decode("utf-8"))

    def clear_session(self, source_name: str) -> None:
        path = self.session_path(source_name)
        if path.exists():
            path.unlink()

    def _fernet(self) -> Fernet:
        return Fernet(self._key_provider())

    def _default_key_provider(self) -> bytes:
        return load_encryption_key().encode("utf-8")

    def _keychain_password(self, account_name: str) -> Optional[str]:
        try:
            completed = subprocess.run(
                [
                    "security",
                    "find-generic-password",
                    "-a",
                    account_name,
                    "-s",
                    KEYCHAIN_SERVICE,
                    "-w",
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            return completed.stdout.strip() or None
        except subprocess.CalledProcessError:
            return None

    def _set_keychain_password(self, account_name: str, value: str) -> None:
        subprocess.run(
            [
                "security",
                "add-generic-password",
                "-a",
                account_name,
                "-s",
                KEYCHAIN_SERVICE,
                "-w",
                value,
                "-U",
            ],
            check=True,
            capture_output=True,
            text=True,
        )


def load_saved_session(
    source_name: str,
    *,
    root_dir: Path,
    key_provider: Callable[[], bytes] | None = None,
) -> Dict[str, object] | None:
    store = SessionStore(root_dir, key_provider=key_provider)
    path = store.session_path(source_name)
    if not path.exists():
        return None
    try:
        return store.load_session(source_name)
    except Exception:
        logger.error("Failed to load saved session for %s", source_name, exc_info=True)
        return None


def load_encryption_key(platform_name: str | None = None) -> str:
    env_key = os.getenv("SCOUTSCHOLAR_SESSION_KEY")
    if env_key:
        return env_key

    account_name = f"{os.getenv('USER', 'default')}-local"
    normalized_platform = (platform_name or sys.platform).lower()

    if normalized_platform.startswith("win"):
        existing = _windows_credential_password(account_name)
        if existing:
            return existing
        if LINUX_KEY_PATH.exists():
            return LINUX_KEY_PATH.read_text().strip()
        LINUX_KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
        generated = SessionStore.generate_key().decode("utf-8")
        LINUX_KEY_PATH.write_text(generated)
    try:
        _set_windows_credential_password(account_name, generated)
    except Exception:
        logger.warning("Failed to set Windows credential for session key", exc_info=True)
        return generated

    if normalized_platform == "darwin":
        store = SessionStore(Path("/tmp/scoutscholar-session-vault"))
        existing = store._keychain_password(account_name)
        if existing:
            return existing
        generated = SessionStore.generate_key().decode("utf-8")
        store._set_keychain_password(account_name, generated)
        return generated

    if LINUX_KEY_PATH.exists():
        return LINUX_KEY_PATH.read_text().strip()

    LINUX_KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    generated = SessionStore.generate_key().decode("utf-8")
    LINUX_KEY_PATH.write_text(generated)
    return generated


def _windows_credential_password(account_name: str) -> Optional[str]:
    try:
        completed = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                (
                    f"$credential = Get-StoredCredential -Target '{WINDOWS_CREDENTIAL_TARGET}:{account_name}' "
                    "2>$null; if ($credential) { $credential.Password }"
                ),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        return completed.stdout.strip() or None
    except Exception:
        logger.warning("Failed to read Windows credential for account %s", account_name, exc_info=True)
        return None


def _set_windows_credential_password(account_name: str, value: str) -> None:
    try:
        subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                (
                    "Import-Module CredentialManager -ErrorAction SilentlyContinue; "
                    f"New-StoredCredential -Target '{WINDOWS_CREDENTIAL_TARGET}:{account_name}' "
                    f"-UserName '{account_name}' -Password '{value}' -Persist LocalMachine | Out-Null"
                ),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
    except Exception:
        logger.warning("Failed to set Windows credential password for account %s", account_name, exc_info=True)
