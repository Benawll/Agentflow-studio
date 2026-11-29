"""Unit tests for API dependency container and LLM provider selection."""

from pathlib import Path

import pytest

from agentflow.adapters.inbound.api.dependencies import (
    LLMSettings,
    build_default_container,
    build_llm_adapter,
)
from agentflow.adapters.outbound.cache import RedisSemanticCacheAdapter
from agentflow.adapters.outbound.llm import (
    GeminiLLMAdapter,
    MockLLMAdapter,
    OllamaLLMAdapter,
)
from agentflow.adapters.outbound.persistence.postgres_store import PostgresDocumentStore


def test_build_llm_adapter_selects_gemini_when_key_present() -> None:
    settings = LLMSettings(llm_provider="gemini", gemini_api_key="AIza-test-key")
    adapter = build_llm_adapter(settings)
    assert isinstance(adapter, GeminiLLMAdapter)


def test_build_llm_adapter_falls_back_to_mock_when_gemini_key_missing() -> None:
    settings = LLMSettings(llm_provider="gemini", gemini_api_key="   ")
    adapter = build_llm_adapter(settings)
    assert isinstance(adapter, MockLLMAdapter)


def test_build_llm_adapter_selects_ollama_with_custom_base_url() -> None:
    settings = LLMSettings(
        llm_provider="ollama",
        ollama_base_url="http://127.0.0.1:11434",
        ollama_model="qwen2.5:3b",
    )
    adapter = build_llm_adapter(settings)
    assert isinstance(adapter, OllamaLLMAdapter)


def test_build_llm_adapter_falls_back_to_mock_on_unknown_provider() -> None:
    settings = LLMSettings(llm_provider="unknown-provider")
    adapter = build_llm_adapter(settings)
    assert isinstance(adapter, MockLLMAdapter)


def test_build_default_container_loads_dotenv_settings(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    (tmp_path / ".env").write_text(
        "LLM_PROVIDER=gemini\nGEMINI_API_KEY=AIza-from-dotenv\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)

    container = build_default_container()
    assert isinstance(container.agent_use_case._llm, GeminiLLMAdapter)


def test_build_default_container_wires_postgres_and_redis_when_configured() -> None:
    settings = LLMSettings(
        llm_provider="mock",
        database_url="postgresql+asyncpg://user:pass@localhost:5432/agentflow",
        redis_url="redis://localhost:6379/0",
    )
    container = build_default_container(settings)
    assert isinstance(container.agent_use_case._store, PostgresDocumentStore)
    assert isinstance(container.agent_use_case._cache, RedisSemanticCacheAdapter)
    assert container.postgres_store is not None
    assert container.db_engine is not None
    assert container.redis_client is not None
