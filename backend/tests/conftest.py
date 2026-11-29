"""Shared pytest fixtures to keep test runs deterministic and offline by default."""

import pytest


@pytest.fixture(autouse=True)
def _force_mock_llm_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure local .env does not leak live LLM or DB/Redis connections into offline tests."""
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("REDIS_URL", "")
