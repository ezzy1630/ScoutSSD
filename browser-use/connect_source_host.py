from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from dotenv import load_dotenv

from session_store import SessionStore
from source_connect import run_interactive_source_connect


REPO_ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = REPO_ROOT / "source_configs"
DATA_DIR = REPO_ROOT / "docker-data/browser-use"
SESSION_DIR = DATA_DIR / "sessions"

load_dotenv(REPO_ROOT / ".env")


async def main() -> int:
    if len(sys.argv) != 2:
        return 1

    source_name = sys.argv[1]
    config_path = SOURCE_DIR / f"{source_name}.json"
    if not config_path.exists():
        return 1

    session_store = SessionStore(SESSION_DIR)
    await run_interactive_source_connect(source_name, config_path, session_store)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
