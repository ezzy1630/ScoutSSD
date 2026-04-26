from __future__ import annotations

import os
from typing import Callable

from fastapi import HTTPException
from model_router import env_truthy


def build_mode_enabled() -> bool:
    return env_truthy("SCOUTSCHOLAR_BUILD_MODE", default=True)


def safe_mode_enabled() -> bool:
    return env_truthy("SCOUTSCHOLAR_SAFE_MODE", default=True)


def openclaw_status_payload(
    *,
    supervisor_enabled: Callable[[], bool],
    interactive_connect_enabled: Callable[[], bool],
    final_submit_enabled: Callable[[], bool],
    queues: dict[str, int],
) -> dict[str, object]:
    return {
        "services": {
            "supervisor_enabled": supervisor_enabled(),
            "interactive_connect_enabled": interactive_connect_enabled(),
            "final_submit_enabled": final_submit_enabled(),
        },
        "queues": queues,
        "build_mode": build_mode_enabled(),
        "safe_mode": safe_mode_enabled(),
    }


def require_openclaw_action_access(action_name: str) -> None:
    if not build_mode_enabled():
        raise HTTPException(503, f"OpenClaw action '{action_name}' is disabled because build mode is off")
    if not safe_mode_enabled():
        raise HTTPException(503, f"OpenClaw action '{action_name}' is disabled because safe mode is off")
