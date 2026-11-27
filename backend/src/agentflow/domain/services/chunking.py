"""Semantic text chunking for Markdown and PDF/plain-text documents."""

import re
from dataclasses import dataclass

from agentflow.domain.exceptions import InvalidDocumentError
from agentflow.domain.value_objects import SourceType

_HEADING_RE = re.compile(r"(?=^#{1,6}\s+)", re.MULTILINE)
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True, slots=True)
class ChunkingConfig:
    """Configuration for semantic document chunking."""

    chunk_size: int = 500
    chunk_overlap: int = 50
    min_chunk_size: int = 20

    def __post_init__(self) -> None:
        if self.chunk_size <= 0:
            raise InvalidDocumentError("chunk_size must be positive.")
        if self.chunk_overlap < 0 or self.chunk_overlap >= self.chunk_size:
            raise InvalidDocumentError("chunk_overlap must be >= 0 and < chunk_size.")
        if self.min_chunk_size < 0:
            raise InvalidDocumentError("min_chunk_size cannot be negative.")


def chunk_text(
    text: str,
    source_type: SourceType,
    config: ChunkingConfig | None = None,
) -> list[str]:
    """Split raw text into semantically coherent chunks."""
    if not text.strip():
        raise InvalidDocumentError("Cannot chunk empty text.")

    cfg = config or ChunkingConfig()
    if source_type == SourceType.MARKDOWN:
        return _chunk_markdown(text.strip(), cfg)
    return _chunk_prose(text.strip(), cfg)


def _chunk_markdown(text: str, cfg: ChunkingConfig) -> list[str]:
    sections = [s.strip() for s in _HEADING_RE.split(text) if s.strip()]
    chunks: list[str] = []
    for section in sections:
        if len(section) <= cfg.chunk_size:
            chunks.append(section)
        else:
            chunks.extend(_chunk_prose(section, cfg))
    return _merge_tiny_chunks(chunks, cfg)


def _chunk_prose(text: str, cfg: ChunkingConfig) -> list[str]:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    units: list[str] = []
    for para in paragraphs:
        if len(para) <= cfg.chunk_size:
            units.append(para)
        else:
            units.extend(s.strip() for s in _SENTENCE_SPLIT_RE.split(para) if s.strip())

    chunks: list[str] = []
    current = ""
    for unit in units:
        if len(unit) > cfg.chunk_size:
            if current:
                chunks.append(current)
                current = ""
            chunks.extend(_split_hard(unit, cfg))
            continue

        candidate = f"{current} {unit}".strip() if current else unit
        if len(candidate) <= cfg.chunk_size:
            current = candidate
        else:
            chunks.append(current)
            overlap_prefix = _tail_overlap(current, cfg.chunk_overlap)
            combined = f"{overlap_prefix} {unit}".strip() if overlap_prefix else unit
            current = combined if len(combined) <= cfg.chunk_size else unit

    if current:
        chunks.append(current)
    return _merge_tiny_chunks(chunks, cfg)


def _split_hard(text: str, cfg: ChunkingConfig) -> list[str]:
    step = max(1, cfg.chunk_size - cfg.chunk_overlap)
    return [
        chunk for i in range(0, len(text), step) if (chunk := text[i : i + cfg.chunk_size].strip())
    ]


def _tail_overlap(text: str, overlap: int) -> str:
    if overlap <= 0 or not text:
        return ""
    tail = text[-overlap:]
    space_idx = tail.find(" ")
    if 0 < space_idx < len(tail) - 1:
        return tail[space_idx + 1 :].strip()
    return tail.strip()


def _merge_tiny_chunks(chunks: list[str], cfg: ChunkingConfig) -> list[str]:
    if len(chunks) <= 1 or cfg.min_chunk_size <= 0:
        return chunks
    merged: list[str] = []
    for chunk in chunks:
        if (
            merged
            and len(chunk) < cfg.min_chunk_size
            and len(merged[-1]) + 1 + len(chunk) <= cfg.chunk_size
        ):
            merged[-1] = f"{merged[-1]}\n\n{chunk}"
        else:
            merged.append(chunk)
    return merged
