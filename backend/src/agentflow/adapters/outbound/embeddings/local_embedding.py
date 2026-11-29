"""Local embedding adapters (deterministic offline, Ollama, optional sentence-transformers)."""

import hashlib
import math
import re
import unicodedata
from typing import Any

import httpx

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _strip_accents(text: str) -> str:
    """Normalize Unicode text and remove combining diacritical marks."""
    normalized = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


class DeterministicEmbeddingAdapter:
    """Zero-dependency, deterministic L2-normalized local embedding adapter.

    Maps unigrams and character bigrams into a fixed-dimension vector space via
    signed feature hashing. Ideal for CI, unit/integration tests, and offline smoke runs.
    """

    def __init__(self, dimensions: int = 384) -> None:
        if dimensions <= 0:
            raise ValueError("Embedding dimensions must be positive.")
        self._dimensions = dimensions

    async def embed_text(self, text: str) -> tuple[float, ...]:
        """Compute a normalized deterministic embedding for a single text."""
        vec = [0.0] * self._dimensions
        tokens = _TOKEN_RE.findall(_strip_accents(text).lower())
        if not tokens:
            return tuple(vec)

        features: list[str] = list(tokens)
        for token in tokens:
            if len(token) >= 3:
                features.extend(token[i : i + 3] for i in range(len(token) - 2))

        for feat in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            raw_int = int.from_bytes(digest, "little")
            idx = raw_int % self._dimensions
            sign = 1.0 if (raw_int >> 63) == 0 else -1.0
            vec[idx] += sign

        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0.0:
            return tuple(vec)
        return tuple(v / norm for v in vec)

    async def embed_batch(self, texts: list[str]) -> list[tuple[float, ...]]:
        """Compute deterministic embeddings for a batch of texts."""
        return [await self.embed_text(t) for t in texts]


class OllamaEmbeddingAdapter:
    """Embedding adapter calling a local Ollama server (/api/embeddings)."""

    def __init__(
        self,
        model: str = "nomic-embed-text",
        base_url: str = "http://localhost:11434",
        timeout: float = 30.0,
    ) -> None:
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    async def embed_text(self, text: str) -> tuple[float, ...]:
        """Request an embedding from Ollama."""
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            resp = await client.post(
                f"{self._base_url}/api/embeddings",
                json={"model": self._model, "prompt": text},
            )
            resp.raise_for_status()
            data = resp.json()
            return tuple(float(x) for x in data["embedding"])

    async def embed_batch(self, texts: list[str]) -> list[tuple[float, ...]]:
        """Compute embeddings sequentially via Ollama."""
        return [await self.embed_text(t) for t in texts]


class SentenceTransformerEmbeddingAdapter:
    """Optional local embedding adapter backed by sentence-transformers."""

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5") -> None:
        try:
            from sentence_transformers import SentenceTransformer  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "sentence-transformers is not installed. "
                "Install it or use DeterministicEmbeddingAdapter / OllamaEmbeddingAdapter."
            ) from exc
        self._model: Any = SentenceTransformer(model_name)

    async def embed_text(self, text: str) -> tuple[float, ...]:
        """Encode a single text into a normalized embedding."""
        vector = self._model.encode(text, normalize_embeddings=True)
        return tuple(float(x) for x in vector.tolist())

    async def embed_batch(self, texts: list[str]) -> list[tuple[float, ...]]:
        """Encode a batch of texts into normalized embeddings."""
        vectors = self._model.encode(texts, normalize_embeddings=True)
        return [tuple(float(x) for x in row.tolist()) for row in vectors]
