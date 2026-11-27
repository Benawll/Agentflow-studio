"""Dependency container for the FastAPI inbound adapter."""

from dataclasses import dataclass

from agentflow.adapters.inbound.api.metrics import AgentFlowMetrics
from agentflow.adapters.outbound.cache import InMemorySemanticCacheAdapter
from agentflow.adapters.outbound.embeddings.local_embedding import DeterministicEmbeddingAdapter
from agentflow.adapters.outbound.llm import MockLLMAdapter
from agentflow.adapters.outbound.parsers.document_parser import PdfAndMarkdownParser
from agentflow.adapters.outbound.persistence.in_memory_store import InMemoryDocumentStore
from agentflow.adapters.outbound.webhooks import InMemoryWebhookAdapter
from agentflow.application.agent_workflow import RunAgentUseCase
from agentflow.application.ingest import IngestDocumentUseCase
from agentflow.application.search import HybridSearchUseCase


@dataclass(slots=True)
class AppContainer:
    """Holds application use cases and observability dependencies."""

    ingest_use_case: IngestDocumentUseCase
    search_use_case: HybridSearchUseCase
    agent_use_case: RunAgentUseCase
    metrics: AgentFlowMetrics


def build_default_container() -> AppContainer:
    """Build a zero-cost local/in-memory container for development and tests."""
    parser = PdfAndMarkdownParser()
    embedder = DeterministicEmbeddingAdapter()
    store = InMemoryDocumentStore()
    llm = MockLLMAdapter()
    cache = InMemorySemanticCacheAdapter()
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
    )
