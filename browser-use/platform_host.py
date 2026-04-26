from __future__ import annotations

import os
import sys
from pathlib import Path


def chrome_profile_root(platform_name: str | None = None) -> Path:
    platform_name = (platform_name or sys.platform).lower()
    if platform_name.startswith("win"):
        local_appdata = os.environ.get("LOCALAPPDATA")
        if not local_appdata:
            raise RuntimeError("LOCALAPPDATA is required to resolve the Windows Chrome profile root")
        return Path(local_appdata) / "Google" / "Chrome" / "User Data"
    if platform_name == "darwin":
        return Path.home() / "Library" / "Application Support" / "Google" / "Chrome"
    return Path.home() / ".config" / "google-chrome"
