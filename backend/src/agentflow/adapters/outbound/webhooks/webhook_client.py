"""Webhook adapters implementing WebhookPort with idempotency, retry, and DLQ."""

import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import httpx
from redis.asyncio import Redis

SleepFn = Callable[[float], Awaitable[None]]


@dataclass(slots=True)
class RecordedWebhook:
    """Recorded webhook call for in-memory testing and inspection."""

    event_type: str
    payload: dict[str, Any]
    idempotency_key: str


@dataclass(slots=True)
class InMemoryWebhookAdapter:
    """In-memory idempotent webhook adapter for unit/integration tests."""

    should_fail: bool = False
    delivered: list[RecordedWebhook] = field(default_factory=list)
    dlq: list[RecordedWebhook] = field(default_factory=list)
    _seen_keys: set[str] = field(default_factory=set)

    async def dispatch(
        self,
        event_type: str,
        payload: dict[str, Any],
        idempotency_key: str,
    ) -> bool:
        """Dispatch webhook once per idempotency_key; record to DLQ if configured to fail."""
        if idempotency_key in self._seen_keys:
            return True
        record = RecordedWebhook(
            event_type=event_type,
            payload=payload,
            idempotency_key=idempotency_key,
        )
        if self.should_fail:
            self.dlq.append(record)
            return False
        self._seen_keys.add(idempotency_key)
        self.delivered.append(record)
        return True


class RedisWebhookAdapter:
    """HTTP webhook dispatcher with Redis idempotency keys, exponential backoff, and DLQ."""

    def __init__(
        self,
        redis_client: Redis,
        target_url: str,
        *,
        max_retries: int = 3,
        base_delay_s: float = 0.25,
        idempotency_ttl_s: int = 86400,
        namespace: str = "agentflow:webhook",
        timeout_s: float = 10.0,
        http_client: httpx.AsyncClient | None = None,
        sleep_fn: SleepFn = asyncio.sleep,
    ) -> None:
        self._redis = redis_client
        self._target_url = target_url
        self._max_retries = max_retries
        self._base_delay_s = base_delay_s
        self._idempotency_ttl_s = idempotency_ttl_s
        self._namespace = namespace
        self._timeout_s = timeout_s
        self._http_client = http_client
        self._sleep_fn = sleep_fn

    @property
    def dlq_key(self) -> str:
        """Redis list key for dead-lettered webhook payloads."""
        return f"{self._namespace}:dlq"

    async def dispatch(
        self,
        event_type: str,
        payload: dict[str, Any],
        idempotency_key: str,
    ) -> bool:
        """Deliver webhook with Redis idempotency guard and exponential backoff retry."""
        idem_key = f"{self._namespace}:idem:{idempotency_key}"
        acquired = await self._redis.set(idem_key, "in_flight", nx=True, ex=self._idempotency_ttl_s)
        if not acquired:
            return True

        body = {
            "event_type": event_type,
            "idempotency_key": idempotency_key,
            "payload": payload,
        }

        last_error = ""
        for attempt in range(self._max_retries):
            try:
                if self._http_client is not None:
                    resp = await self._http_client.post(self._target_url, json=body)
                else:
                    async with httpx.AsyncClient(timeout=self._timeout_s) as client:
                        resp = await client.post(self._target_url, json=body)
                if 200 <= resp.status_code < 300:
                    await self._redis.set(idem_key, "delivered", ex=self._idempotency_ttl_s)
                    return True
                last_error = f"HTTP {resp.status_code}"
            except httpx.HTTPError as exc:
                last_error = str(exc)

            if attempt < self._max_retries - 1:
                delay = self._base_delay_s * (2**attempt)
                await self._sleep_fn(delay)

        # Permanent failure: release idempotency lock and push to DLQ
        await self._redis.delete(idem_key)
        dlq_entry = json.dumps(
            {
                "event_type": event_type,
                "idempotency_key": idempotency_key,
                "payload": payload,
                "error": last_error,
            }
        )
        await self._redis.lpush(self.dlq_key, dlq_entry)
        return False
