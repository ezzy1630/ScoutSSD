from __future__ import annotations


def test_env_truthy_recognizes_truthy_and_falsey_values(monkeypatch):
    from model_router import env_truthy

    monkeypatch.setenv("SCOUTSCHOLAR_TEST_FLAG", "yes")
    assert env_truthy("SCOUTSCHOLAR_TEST_FLAG") is True

    monkeypatch.setenv("SCOUTSCHOLAR_TEST_FLAG", "0")
    assert env_truthy("SCOUTSCHOLAR_TEST_FLAG", default=True) is False

    monkeypatch.delenv("SCOUTSCHOLAR_TEST_FLAG", raising=False)
    assert env_truthy("SCOUTSCHOLAR_TEST_FLAG", default=True) is True


def test_provider_api_key_prefers_google_api_key(monkeypatch):
    from model_router import provider_api_key

    monkeypatch.setenv("GOOGLE_API_KEY", "google-key")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    assert provider_api_key("google") == "google-key"


def test_browser_model_candidates_include_openrouter(monkeypatch):
    from model_router import browser_model_candidates

    monkeypatch.setenv("OPENROUTER_API_KEY", "router-key")
    monkeypatch.setenv("OPENROUTER_MODEL", "deepseek/deepseek-r1:free")
    monkeypatch.delenv("MODEL_PROVIDER", raising=False)
    monkeypatch.delenv("BROWSER_USE_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("MODELSTUDIO_API_KEY", raising=False)
    monkeypatch.delenv("MINIMAX_API_KEY", raising=False)
    monkeypatch.delenv("SCOUTSCHOLAR_LOCAL_LLM_ENABLED", raising=False)

    candidates = browser_model_candidates(task="extract", budget_tier="cheap")

    assert "openrouter/deepseek/deepseek-r1:free" in candidates
