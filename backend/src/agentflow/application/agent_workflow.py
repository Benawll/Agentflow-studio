"""LangGraph 3-node agentic workflow (Router -> Hybrid RAG | Webhook Tool)."""

import time
from typing import Any, TypedDict
from uuid import UUID

from langgraph.graph import END, START, StateGraph

from agentflow.domain.entities import AgentRoute, AgentRun, Query, TraceStep
from agentflow.domain.exceptions import CitationRequiredError
from agentflow.domain.ports import (
    DocumentStorePort,
    EmbeddingPort,
    LLMPort,
    SemanticCachePort,
    WebhookPort,
)
from agentflow.domain.value_objects import Citation

_WEBHOOK_KEYWORDS = (
    "webhook",
    "ticket",
    "alert",
    "alerte",
    "notify",
    "notifier",
    "crm",
    "trigger",
    "escalate",
    "escalader",
)

_RAG_SYSTEM_PROMPT = (
    "You are AgentFlow Studio, a grounded AI assistant. "
    "Answer strictly using the provided context excerpts and cite your sources."
)


class _AgentGraphState(TypedDict):
    query_id: str
    query_text: str
    top_k: int
    route: str
    cache_hit: bool
    answer: str
    citations: list[Citation]
    steps: list[TraceStep]
    error: str | None


def classify_route(query_text: str) -> AgentRoute:
    """Deterministically route a query to RAG or WEBHOOK based on intent keywords."""
    lowered = query_text.lower()
    if any(keyword in lowered for keyword in _WEBHOOK_KEYWORDS):
        return AgentRoute.WEBHOOK
    return AgentRoute.RAG


class RunAgentUseCase:
    """Orchestrate a Query through the 3-node LangGraph workflow and return an AgentRun."""

    def __init__(
        self,
        embedder: EmbeddingPort,
        store: DocumentStorePort,
        llm: LLMPort,
        cache: SemanticCachePort,
        webhook: WebhookPort,
    ) -> None:
        self._embedder = embedder
        self._store = store
        self._llm = llm
        self._cache = cache
        self._webhook = webhook
        self._graph: Any = self._build_graph()

    def _build_graph(self) -> Any:
        graph = StateGraph(_AgentGraphState)
        graph.add_node("router", self._router_node)
        graph.add_node("hybrid_rag", self._hybrid_rag_node)
        graph.add_node("webhook_tool", self._webhook_node)

        graph.add_edge(START, "router")
        graph.add_conditional_edges(
            "router",
            lambda state: state["route"],
            {
                AgentRoute.RAG.value: "hybrid_rag",
                AgentRoute.WEBHOOK.value: "webhook_tool",
            },
        )
        graph.add_edge("hybrid_rag", END)
        graph.add_edge("webhook_tool", END)
        return graph.compile()

    async def _router_node(self, state: _AgentGraphState) -> dict[str, Any]:
        t0 = time.perf_counter()
        route = classify_route(state["query_text"])
        latency_ms = (time.perf_counter() - t0) * 1000.0
        step = TraceStep(
            node_name="router",
            latency_ms=latency_ms,
            detail=f"route={route.value}",
        )
        return {
            "route": route.value,
            "steps": [*state["steps"], step],
        }

    async def _hybrid_rag_node(self, state: _AgentGraphState) -> dict[str, Any]:
        t0 = time.perf_counter()
        query_text = state["query_text"]
        query_embedding = await self._embedder.embed_text(query_text)

        results = await self._store.hybrid_search(
            query_text=query_text,
            query_embedding=query_embedding,
            top_k=state["top_k"],
        )

        if not results:
            latency_ms = (time.perf_counter() - t0) * 1000.0
            step = TraceStep(
                node_name="hybrid_rag",
                latency_ms=latency_ms,
                detail="chunks=0; citation_guard=blocked",
            )
            return {
                "citations": [],
                "steps": [*state["steps"], step],
                "error": "No source documents found to ground the RAG answer (citation required).",
            }

        titles_by_doc: dict[UUID, str] = {}
        citations: list[Citation] = []
        context_blocks: list[str] = []

        for chunk, score in results:
            if chunk.document_id not in titles_by_doc:
                doc = await self._store.get_document(chunk.document_id)
                titles_by_doc[chunk.document_id] = (
                    doc.title if doc is not None else f"document-{str(chunk.document_id)[:8]}"
                )
            title = titles_by_doc[chunk.document_id]
            clamped_score = min(1.0, max(0.0, float(score)))
            citations.append(
                Citation(
                    document_id=chunk.document_id,
                    chunk_id=chunk.id,
                    document_title=title,
                    excerpt=chunk.content[:240],
                    score=clamped_score,
                )
            )
            context_blocks.append(f"[{title}] {chunk.content}")

        cached_answer = await self._cache.get_cached_answer(query_embedding)
        if cached_answer is not None:
            latency_ms = (time.perf_counter() - t0) * 1000.0
            step = TraceStep(
                node_name="hybrid_rag",
                latency_ms=latency_ms,
                detail=f"cache_hit=True; chunks={len(citations)}",
            )
            return {
                "cache_hit": True,
                "answer": cached_answer,
                "citations": citations,
                "steps": [*state["steps"], step],
            }

        prompt = "Context:\n" + "\n\n".join(context_blocks) + f"\n\nQuestion: {query_text}"
        answer, token_usage = await self._llm.generate(
            prompt=prompt,
            system_prompt=_RAG_SYSTEM_PROMPT,
        )
        await self._cache.store_answer(
            query_text=query_text,
            query_embedding=query_embedding,
            answer=answer,
        )

        latency_ms = (time.perf_counter() - t0) * 1000.0
        step = TraceStep(
            node_name="hybrid_rag",
            latency_ms=latency_ms,
            detail=f"cache_hit=False; chunks={len(citations)}",
            token_usage=token_usage,
        )
        return {
            "cache_hit": False,
            "answer": answer,
            "citations": citations,
            "steps": [*state["steps"], step],
        }

    async def _webhook_node(self, state: _AgentGraphState) -> dict[str, Any]:
        t0 = time.perf_counter()
        idempotency_key = f"query-{state['query_id']}"
        delivered = await self._webhook.dispatch(
            event_type="agent.action",
            payload={
                "query_id": state["query_id"],
                "query_text": state["query_text"],
            },
            idempotency_key=idempotency_key,
        )
        latency_ms = (time.perf_counter() - t0) * 1000.0
        step = TraceStep(
            node_name="webhook_tool",
            latency_ms=latency_ms,
            detail=f"delivered={delivered}; idempotency_key={idempotency_key}",
        )
        if not delivered:
            return {
                "steps": [*state["steps"], step],
                "error": f"Webhook delivery failed after retries (key={idempotency_key}).",
            }
        return {
            "answer": f"Webhook action dispatched (idempotency_key={idempotency_key}).",
            "steps": [*state["steps"], step],
        }

    async def execute(self, query: Query) -> AgentRun:
        """Run the LangGraph workflow for a Query and return the completed or failed AgentRun."""
        run = AgentRun(query_id=query.id)
        initial_state: _AgentGraphState = {
            "query_id": str(query.id),
            "query_text": query.text,
            "top_k": query.top_k,
            "route": AgentRoute.RAG.value,
            "cache_hit": False,
            "answer": "",
            "citations": [],
            "steps": [],
            "error": None,
        }
        final_state: _AgentGraphState = await self._graph.ainvoke(initial_state)

        route = AgentRoute(final_state["route"])
        run.start(route)
        for step in final_state["steps"]:
            run.record_step(step)

        if final_state.get("error"):
            run.fail(str(final_state["error"]))
            return run

        try:
            run.complete(
                answer=final_state["answer"],
                citations=final_state["citations"],
                cache_hit=final_state["cache_hit"],
            )
        except CitationRequiredError as exc:
            run.fail(str(exc))
        return run
