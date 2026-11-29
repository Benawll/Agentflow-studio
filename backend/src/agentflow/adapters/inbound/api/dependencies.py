"""Dependency container for the FastAPI inbound adapter."""

import logging
from dataclasses import dataclass

from pydantic_settings import BaseSettings, SettingsConfigDict
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from agentflow.adapters.inbound.api.metrics import AgentFlowMetrics
from agentflow.adapters.outbound.cache import (
    InMemorySemanticCacheAdapter,
    RedisSemanticCacheAdapter,
)
from agentflow.adapters.outbound.embeddings.local_embedding import DeterministicEmbeddingAdapter
from agentflow.adapters.outbound.llm import (
    GeminiLLMAdapter,
    MockLLMAdapter,
    OllamaLLMAdapter,
)
from agentflow.adapters.outbound.parsers.document_parser import PdfAndMarkdownParser
from agentflow.adapters.outbound.persistence.in_memory_store import InMemoryDocumentStore
from agentflow.adapters.outbound.persistence.postgres_store import PostgresDocumentStore
from agentflow.adapters.outbound.webhooks import InMemoryWebhookAdapter
from agentflow.application.agent_workflow import RunAgentUseCase
from agentflow.application.ingest import IngestDocumentUseCase
from agentflow.application.search import HybridSearchUseCase
from agentflow.domain.ports import DocumentStorePort, LLMPort, SemanticCachePort

logger = logging.getLogger(__name__)


class LLMSettings(BaseSettings):
    """Environment-backed LLM provider configuration."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    llm_provider: str = "mock"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3-flash-preview"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:3b"
    semantic_cache_threshold: float = 0.70
    database_url: str = ""
    redis_url: str = ""


def build_llm_adapter(settings: LLMSettings | None = None) -> LLMPort:
    """Select the configured LLM adapter with safe fallback to MockLLMAdapter."""
    resolved = settings or LLMSettings()
    provider = resolved.llm_provider.strip().lower()

    if provider == "gemini":
        api_key = resolved.gemini_api_key.strip()
        if api_key:
            return GeminiLLMAdapter(api_key=api_key, model=resolved.gemini_model)
        logger.warning(
            "LLM_PROVIDER=gemini without GEMINI_API_KEY; falling back to MockLLMAdapter."
        )
        return MockLLMAdapter()

    if provider == "ollama":
        return OllamaLLMAdapter(
            model=resolved.ollama_model,
            base_url=resolved.ollama_base_url,
        )

    if provider != "mock":
        logger.warning("Unknown LLM_PROVIDER=%r; falling back to MockLLMAdapter.", provider)

    return MockLLMAdapter()


@dataclass(slots=True)
class AppContainer:
    """Holds application use cases and observability dependencies."""

    ingest_use_case: IngestDocumentUseCase
    search_use_case: HybridSearchUseCase
    agent_use_case: RunAgentUseCase
    metrics: AgentFlowMetrics
    postgres_store: PostgresDocumentStore | None = None
    db_engine: AsyncEngine | None = None
    redis_client: Redis | None = None


def build_default_container(settings: LLMSettings | None = None) -> AppContainer:
    """Build an application container wired from environment settings.

    Uses PostgreSQL/pgvector when ``DATABASE_URL`` is configured and Redis when
    ``REDIS_URL`` is configured; falls back to in-memory adapters otherwise.
    """
    resolved = settings or LLMSettings()
    parser = PdfAndMarkdownParser()
    embedder = DeterministicEmbeddingAdapter()

    db_engine: AsyncEngine | None = None
    postgres_store: PostgresDocumentStore | None = None
    store: DocumentStorePort
    db_url = resolved.database_url.strip()
    if db_url.startswith("postgresql"):
        db_engine = create_async_engine(db_url, pool_pre_ping=True)
        postgres_store = PostgresDocumentStore(db_engine)
        store = postgres_store
    else:
        store = InMemoryDocumentStore()

    redis_client: Redis | None = None
    cache: SemanticCachePort
    redis_url = resolved.redis_url.strip()
    if redis_url.startswith(("redis://", "rediss://")):
        redis_client = Redis.from_url(redis_url)
        cache = RedisSemanticCacheAdapter(
            redis_client=redis_client,
            similarity_threshold=resolved.semantic_cache_threshold,
        )
    else:
        cache = InMemorySemanticCacheAdapter(
            similarity_threshold=resolved.semantic_cache_threshold,
        )

    llm = build_llm_adapter(resolved)
    webhook = InMemoryWebhookAdapter()

    return AppContainer(
        ingest_use_case=IngestDocumentUseCase(parser=parser, embedder=embedder, store=store),
        search_use_case=HybridSearchUseCase(embedder=embedder, store=store),
        agent_use_case=RunAgentUseCase(
            embedder=embedder,
            store=store,
            llm=llm,
            cache=cache,
            webhook=webhook,
        ),
        metrics=AgentFlowMetrics(),
        postgres_store=postgres_store,
        db_engine=db_engine,
        redis_client=redis_client,
    )
