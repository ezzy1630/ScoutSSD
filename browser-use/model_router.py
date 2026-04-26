from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass
class ModelRoute:
    primary: str
    fallbacks: list[str]


def env_truthy(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    value = raw.strip().lower()
    if value in {"1", "true", "yes", "on", "y"}:
        return True
    if value in {"0", "false", "no", "off", "n", ""}:
        return False
    return default


def model_provider_name(model_name: str) -> str:
    return model_name.split("/", 1)[0].lower()


def local_llm_enabled() -> bool:
    return env_truthy("SCOUTSCHOLAR_LOCAL_LLM_ENABLED", default=False)


def provider_api_key(provider_name: str) -> str:
    normalized = provider_name.lower()
    if normalized == "browser-use":
        return os.getenv("BROWSER_USE_API_KEY", "")
    if normalized == "openai":
        return os.getenv("OPENAI_API_KEY", "")
    if normalized == "google":
        return os.getenv("GOOGLE_API_KEY", os.getenv("GEMINI_API_KEY", ""))
    if normalized == "openrouter":
        return os.getenv("OPENROUTER_API_KEY", "")
    if normalized == "modelstudio":
        return os.getenv("MODELSTUDIO_API_KEY", "")
    if normalized == "minimax":
        return os.getenv("MINIMAX_API_KEY", "")
    return ""


def provider_base_url(provider_name: str) -> str:
    normalized = provider_name.lower()
    if normalized == "browser-use":
        return ""
    if normalized == "openai":
        return os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    if normalized == "google":
        return os.getenv("GOOGLE_BASE_URL", "https://generativelanguage.googleapis.com/v1beta")
    if normalized == "openrouter":
        return os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
    if normalized == "modelstudio":
        return os.getenv("MODELSTUDIO_BASE_URL", "https://api.modelstudio.ai/v1")
    if normalized == "minimax":
        return os.getenv("MINIMAX_BASE_URL", "https://api.minimax.chat/v1")
    if normalized == "mlx":
        mlx_url = os.getenv(
            "MLX_MODEL_SERVER_URL",
            "http://host.docker.internal:8080/v1/chat/completions",
        )
        return mlx_url.replace("/chat/completions", "").rstrip("/")
    return ""


def _available_provider_candidates() -> list[str]:
    candidates: list[str] = []

    if provider_api_key("browser-use"):
        candidates.extend(["browser-use/bu-latest", "browser-use/bu-2-0"])

    if provider_api_key("openai"):
        candidates.extend(["openai/o3", "openai/gpt-5", "openai/gpt-4.1"])

    if provider_api_key("google"):
        candidates.extend(["google/gemini-2.5-flash", "google/gemini-2.5-flash-lite"])
        custom_flash = os.getenv("GEMINI_FLASH_MODEL", "").strip()
        if custom_flash and custom_flash != "gemini-2.5-flash":
            candidates.append(f"google/{custom_flash}")
        custom_flash_lite = os.getenv("GEMINI_FLASH_LITE_MODEL", "").strip()
        if custom_flash_lite and custom_flash_lite != "gemini-2.5-flash-lite":
            candidates.append(f"google/{custom_flash_lite}")

    if provider_api_key("openrouter"):
        openrouter_model = os.getenv("OPENROUTER_MODEL", "deepseek/deepseek-r1:free").strip()
        if openrouter_model:
            candidates.append(f"openrouter/{openrouter_model}")

    if provider_api_key("modelstudio"):
        candidates.extend(["modelstudio/qwen-vl-max", "modelstudio/qwen3.5-plus", "modelstudio/qwen-flash"])

    if provider_api_key("minimax"):
        candidates.extend(["minimax/MiniMax-M2.7", "minimax/MiniMax-M2.0"])

    if local_llm_enabled():
        candidates.append(f"mlx/{os.getenv('MLX_MODEL_NAME', 'mlx-community/phi-4-4bit')}")

    deduped: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        if candidate in seen:
            continue
        seen.add(candidate)
        deduped.append(candidate)
    return deduped


def choose_model_route(*, task: str, budget_tier: str) -> ModelRoute:
    candidates = browser_model_candidates(task=task, budget_tier=budget_tier)
    if not candidates:
        return ModelRoute(primary="mlx/mlx-community/phi-4-4bit", fallbacks=[])
    return ModelRoute(primary=candidates[0], fallbacks=candidates[1:])


def browser_model_candidates(*, task: str, budget_tier: str) -> list[str]:
    candidates = _available_provider_candidates()

    preferred_provider = os.getenv("MODEL_PROVIDER", "").strip().lower()
    if task == "extract":
        priority = {"browser-use": 0, "google": 1, "openrouter": 2, "modelstudio": 3, "openai": 4, "minimax": 5, "mlx": 6}
    elif budget_tier == "cheap":
        priority = {"browser-use": 0, "google": 1, "openrouter": 2, "modelstudio": 3, "openai": 4, "minimax": 5, "mlx": 6}
    else:
        priority = {"browser-use": 0, "openai": 1, "google": 2, "openrouter": 3, "modelstudio": 4, "minimax": 5, "mlx": 6}

    if preferred_provider:
        candidates.sort(
            key=lambda candidate: (
                0 if model_provider_name(candidate) == preferred_provider else 1,
                priority.get(model_provider_name(candidate), 99),
            )
        )
    else:
        candidates.sort(key=lambda candidate: priority.get(model_provider_name(candidate), 99))

    return candidates


def is_transient_model_failure(error: object) -> bool:
    if isinstance(error, TimeoutError):
        return True
    error_type = getattr(error, "__class__", type(error))
    if getattr(error_type, "__name__", "").lower() in {"timeouterror", "asynciotimeouterror"}:
        return True

    text = str(error).lower()
    return any(
        marker in text
        for marker in (
            "rate limit",
            "too many requests",
            "quota",
            "insufficient quota",
            "billing",
            "out of tokens",
            "token limit",
            "context length",
            "timeout",
            "timed out",
            "service unavailable",
            "temporarily unavailable",
            "model unavailable",
        )
    )


def build_llm(candidate: str, *, temperature: float = 0):
    provider = model_provider_name(candidate)

    if provider == "browser-use":
        from browser_use import ChatBrowserUse

        model = candidate.split("/", 1)[1] if "/" in candidate else ""
        return ChatBrowserUse(model=model) if model else ChatBrowserUse()

    if provider == "google":
        from browser_use import ChatGoogle

        api_key = provider_api_key(provider)
        if not api_key:
            raise RuntimeError("Missing GOOGLE_API_KEY or GEMINI_API_KEY")
        return ChatGoogle(
            model=candidate.split("/", 1)[1],
            api_key=api_key,
            temperature=temperature,
        )

    from browser_use import ChatOpenAI

    api_key = "not-needed" if provider == "mlx" else provider_api_key(provider)
    if provider != "mlx" and not api_key:
        raise RuntimeError(f"Missing API key for provider {provider}")

    base_url = provider_base_url(provider).rstrip("/")
    kwargs = {
        "api_key": api_key,
        "model": candidate.split("/", 1)[1] if "/" in candidate else candidate,
        "timeout": 120,
    }
    if base_url:
        kwargs["base_url"] = base_url + "/"
    return ChatOpenAI(**kwargs)
