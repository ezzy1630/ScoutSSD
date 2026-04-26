from __future__ import annotations

import os

from model_router import env_truthy


def browser_use_cloud_enabled() -> bool:
    if env_truthy("SCOUTSCHOLAR_BROWSER_USE_CLOUD", default=False):
        return True
    return bool(os.getenv("BROWSER_USE_API_KEY", "").strip())


def browser_cdp_url() -> str:
    return (
        os.getenv("SCOUTSCHOLAR_BROWSER_CDP_URL", "").strip()
        or os.getenv("BROWSER_USE_CDP_URL", "").strip()
    )


def build_browser_kwargs(headless: bool, storage_state: dict | None = None) -> dict:
    kwargs: dict[str, object] = {
        "headless": headless,
        "disable_security": False,
    }
    if storage_state:
        kwargs["storage_state"] = storage_state

    cdp_url = browser_cdp_url()
    if cdp_url:
        kwargs["cdp_url"] = cdp_url
    elif browser_use_cloud_enabled():
        kwargs["use_cloud"] = True

    return kwargs
