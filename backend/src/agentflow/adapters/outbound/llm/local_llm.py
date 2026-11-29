"""Pluggable LLM adapters implementing LLMPort (Mock, Ollama, Gemini Free Tier)."""

import re

import httpx

from agentflow.domain.value_objects import TokenUsage

_WORD_RE = re.compile(r"\S+")


def _estimate_tokens(text: str) -> int:
    """Rough deterministic token count approximation for offline mock accounting."""
    return max(1, len(_WORD_RE.findall(text)))


class MockLLMAdapter:
    """Deterministic zero-dependency LLM adapter for CI, benchmarks, and offline tests."""

    def __init__(self, prefix: str = "Based on the indexed sources") -> None:
        self._prefix = prefix

    async def generate(self, prompt: str, system_prompt: str = "") -> tuple[str, TokenUsage]:
        """Generate a deterministic grounded response and token usage."""
        sys_tokens = _estimate_tokens(system_prompt) if system_prompt else 0
        prompt_tokens = _estimate_tokens(prompt) + sys_tokens
        # Extract first non-empty line from context if present to make answer informative.
        context_lines = [
            line.strip()
            for line in prompt.splitlines()
            if line.strip() and not line.strip().startswith(("Question:", "Context:"))
        ]
        snippet = context_lines[0][:160] if context_lines else prompt.strip()[:160]
        answer = f"{self._prefix}: {snippet}"
        completion_tokens = _estimate_tokens(answer)
        return answer, TokenUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )


class OllamaLLMAdapter:
    """LLM adapter calling a local Ollama server (/api/generate)."""

    def __init__(
        self,
        model: str = "llama3.2:3b",
        base_url: str = "http://localhost:11434",
        timeout_s: float = 30.0,
    ) -> None:
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._timeout_s = timeout_s

    async def generate(self, prompt: str, system_prompt: str = "") -> tuple[str, TokenUsage]:
        """Generate a completion via Ollama local HTTP API."""
        payload: dict[str, object] = {
            "model": self._model,
            "prompt": prompt,
            "stream": False,
        }
        if system_prompt:
            payload["system"] = system_prompt

        async with httpx.AsyncClient(timeout=self._timeout_s) as client:
            response = await client.post(f"{self._base_url}/api/generate", json=payload)
            response.raise_for_status()
            data = response.json()

        text = str(data.get("response", "")).strip()
        prompt_tokens = int(data.get("prompt_eval_count") or _estimate_tokens(prompt))
        completion_tokens = int(data.get("eval_count") or _estimate_tokens(text))
        return text, TokenUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )


class GeminiLLMAdapter:
    """LLM adapter calling Google Gemini Free Tier REST API."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-3-flash-preview",
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
        timeout_s: float = 30.0,
    ) -> None:
        if not api_key.strip():
            raise ValueError("Gemini API key cannot be empty.")
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._timeout_s = timeout_s

    async def generate(self, prompt: str, system_prompt: str = "") -> tuple[str, TokenUsage]:
        """Generate a completion via Gemini generateContent API."""
        payload: dict[str, object] = {
            "contents": [{"parts": [{"text": prompt}]}],
        }
        if system_prompt:
            payload["systemInstruction"] = {"parts": [{"text": system_prompt}]}

        url = f"{self._base_url}/models/{self._model}:generateContent"
        async with httpx.AsyncClient(timeout=self._timeout_s) as client:
            response = await client.post(url, params={"key": self._api_key}, json=payload)
            response.raise_for_status()
            data = response.json()

        candidates = data.get("candidates", [])
        text = ""
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            if parts:
                text = str(parts[0].get("text", "")).strip()

        usage = data.get("usageMetadata", {})
        prompt_tokens = int(usage.get("promptTokenCount") or _estimate_tokens(prompt))
        completion_tokens = int(usage.get("candidatesTokenCount") or _estimate_tokens(text))
        return text, TokenUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )
