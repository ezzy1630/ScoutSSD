from __future__ import annotations

from pathlib import Path
import os


REPO_ROOT = Path(__file__).resolve().parents[1]


def repo_root() -> Path:
    return REPO_ROOT


def runtime_data_dir() -> Path:
    env_value = (
        os.getenv("SCOUTSCHOLAR_DATA_DIR")
        or os.getenv("SCOUTSCHOLAR_BROWSER_DATA_DIR")
        or ""
    ).strip()
    candidates = []
    if env_value:
        candidates.append(Path(env_value).expanduser())
    if Path("/app/data").exists():
        candidates.append(Path("/app/data"))
    candidates.append(REPO_ROOT / "docker-data" / "browser-use")
    candidates.append(Path.home() / ".scoutscholar")
    candidates.append(Path("/tmp") / "scoutscholar")

    for candidate in candidates:
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            return candidate
        except Exception:
            continue

    raise RuntimeError("Unable to resolve a writable ScoutScholar runtime data directory")


def runtime_screenshot_dir() -> Path:
    screenshot_dir = Path(
        os.getenv("SCOUTSCHOLAR_SCREENSHOT_DIR", str(runtime_data_dir() / "screenshots"))
    ).expanduser()
    screenshot_dir.mkdir(parents=True, exist_ok=True)
    return screenshot_dir
