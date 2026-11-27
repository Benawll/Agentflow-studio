# ADR-002: LangGraph Orchestration & Mandatory Citation Guardrail

- **Status:** Accepted
- **Date:** 2026-11-27
- **Context:** AgentFlow Studio must route user requests between documentary question answering (RAG) and operational SaaS actions (webhooks) while preventing ungrounded LLM hallucinations and exposing step-by-step execution traces.

## Decision

Model the agent runtime as a **3-node LangGraph `StateGraph`** (`router` -> `hybrid_rag` | `webhook_tool`) inside `RunAgentUseCase`, paired with a **domain-level mandatory citation guardrail**:

1. `router` deterministically classifies intent into `AgentRoute.RAG` or `AgentRoute.WEBHOOK` and appends a `TraceStep` with latency.
2. `hybrid_rag` checks the semantic cache, runs hybrid search (`top_k`), builds `Citation` value objects from retrieved chunks, calls `LLMPort.generate()`, and finalizes `AgentRun.complete_rag(...)`.
3. `AgentRun.complete_rag()` enforces that at least one valid `Citation` is present; otherwise it raises `CitationRequiredError` and transitions the run to `RunStatus.FAILED`.

## Alternatives Considered

1. **Unstructured prompt-chaining without a state graph**
   - *Pros:* Slightly less boilerplate for a single linear call.
   - *Cons:* Harder to stream per-node SSE events (`step`, `answer`, `done`), trace per-node latency, or extend with conditional branches.
2. **Soft prompting ("please cite sources") without domain enforcement**
   - *Pros:* Never fails on empty retrieval.
   - *Cons:* Allows silent hallucinations when retrieval returns zero relevant chunks.

## Consequences

- **100.0% Routing Accuracy** and **100.0% Citation Faithfulness** on the evaluation suite (`scripts/benchmark.py`).
- Real-time SSE streaming (`/query/stream`) naturally maps each LangGraph node transition to a UI trace step in `TraceInspector`.
