"""Semantic cache adapters implementing SemanticCachePort."""

import hashlib
import json
import math
from dataclasses import dataclass

from redis.asyncio import Redis


def _cosine_similarity(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    """Compute cosine similarity between two equal-length vectors."""
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


@dataclass(slots=True)
class _CacheEntry:
    query_text: str
    embedding: tuple[float, ...]
    answer: str


class InMemorySemanticCacheAdapter:
    """In-memory semantic cache for unit tests and local development without Redis."""

    def __init__(self, similarity_threshold: float = 0.92, max_entries: int = 500) -> None:
        if not (0.0 < similarity_threshold <= 1.0):
            raise ValueError("similarity_threshold must be in (0.0, 1.0].")
        self._threshold = similarity_threshold
        self._max_entries = max_entries
        self._entries: list[_CacheEntry] = []

    async def get_cached_answer(self, query_embedding: tuple[float, ...]) -> str | None:
        """Return cached answer if cosine similarity exceeds threshold."""
        best_score = -1.0
        best_answer: str | None = None
        for entry in self._entries:
            score = _cosine_similarity(query_embedding, entry.embedding)
            if score >= self._threshold and score > best_score:
                best_score = score
                best_answer = entry.answer
        return best_answer

    async def store_answer(
        self,
        query_text: str,
        query_embedding: tuple[float, ...],
        answer: str,
    ) -> None:
        """Store an answer keyed by its embedding."""
        if len(self._entries) >= self._max_entries:
            self._entries.pop(0)
        self._entries.append(
            _CacheEntry(query_text=query_text, embedding=query_embedding, answer=answer)
        )


class RedisSemanticCacheAdapter:
    """Redis-backed semantic cache storing embeddings + answers with TTL."""

    def __init__(
        self,
        redis_client: Redis,
        namespace: str = "agentflow:semcache",
        similarity_threshold: float = 0.92,
        ttl_seconds: int = 3600,
        max_scan: int = 200,
    ) -> None:
        if not (0.0 < similarity_threshold <= 1.0):
            raise ValueError("similarity_threshold must be in (0.0, 1.0].")
        self._redis = redis_client
        self._namespace = namespace
        self._index_key = f"{namespace}:keys"
        self._threshold = similarity_threshold
        self._ttl_seconds = ttl_seconds
        self._max_scan = max_scan

    async def get_cached_answer(self, query_embedding: tuple[float, ...]) -> str | None:
        """Scan recent semantic cache entries in Redis and return best match above threshold."""
        keys: list[bytes | str] = await self._redis.lrange(self._index_key, 0, self._max_scan - 1)
        if not keys:
            return None

        best_score = -1.0
        best_answer: str | None = None
        for raw_key in keys:
            key = raw_key.decode("utf-8") if isinstance(raw_key, bytes) else raw_key
            raw_payload = await self._redis.get(key)
            if raw_payload is None:
                continue
            payload = json.loads(
                raw_payload.decode("utf-8") if isinstance(raw_payload, bytes) else raw_payload
            )
            cached_emb = tuple(float(x) for x in payload["embedding"])
            score = _cosine_similarity(query_embedding, cached_emb)
            if score >= self._threshold and score > best_score:
                best_score = score
                best_answer = str(payload["answer"])
        return best_answer

    async def store_answer(
        self,
        query_text: str,
        query_embedding: tuple[float, ...],
        answer: str,
    ) -> None:
        """Persist query embedding and answer in Redis with TTL."""
        digest = hashlib.blake2b(query_text.encode("utf-8"), digest_size=12).hexdigest()
        entry_key = f"{self._namespace}:item:{digest}"
        payload = json.dumps(
            {
                "query_text": query_text,
                "embedding": list(query_embedding),
                "answer": answer,
            }
        )
        await self._redis.set(entry_key, payload, ex=self._ttl_seconds)
        await self._redis.lpush(self._index_key, entry_key)
        await self._redis.ltrim(self._index_key, 0, self._max_scan - 1)
