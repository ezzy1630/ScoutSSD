from __future__ import annotations

import os
import sys
from pathlib import Path


def _is_wsl() -> bool:
    try:
        version_text = Path("/proc/version").read_text().lower()
        return "microsoft" in version_text or "wsl" in version_text
    except FileNotFoundError:
        return False


def _wsl_windows_username() -> str:
    wsl_localappdata = os.getenv("WSL_LOCALAPPDATA", "")
    if wsl_localappdata:
        parts = Path(wsl_localappdata).parts
        if len(parts) >= 4 and parts[2] == "Users":
            return parts[3]
    try:
        import subprocess

        result = subprocess.run(
            ["cmd.exe", "/c", "echo", "%USERNAME%"],
            capture_output=True,
            text=True,
            check=False,
        )
        username = result.stdout.strip()
        if username and username != "%USERNAME%":
            return username
    except Exception:
        pass
    return os.getenv("USER", "unknown")


def chrome_profile_root(platform_name: str | None = None) -> Path:
    platform_name = (platform_name or sys.platform).lower()
    if platform_name.startswith("win"):
        local_appdata = os.environ.get("LOCALAPPDATA")
        if not local_appdata:
            raise RuntimeError("LOCALAPPDATA is required to resolve the Windows Chrome profile root")
        return Path(local_appdata) / "Google" / "Chrome" / "User Data"
    if platform_name == "darwin":
        return Path.home() / "Library" / "Application Support" / "Google" / "Chrome"
    if _is_wsl():
        username = _wsl_windows_username()
        windows_path = Path(f"/mnt/c/Users/{username}/AppData/Local/Google/Chrome/User Data")
        if windows_path.exists():
            return windows_path
    return Path.home() / ".config" / "google-chrome"
