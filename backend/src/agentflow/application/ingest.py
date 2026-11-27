"""Document ingestion use case."""

from agentflow.domain.entities import Document
from agentflow.domain.ports import DocumentParserPort, DocumentStorePort, EmbeddingPort
from agentflow.domain.services.chunking import ChunkingConfig, chunk_text
from agentflow.domain.value_objects import SourceType


class IngestDocumentUseCase:
    """Parse, chunk, embed, and persist a document in the hybrid store."""

    def __init__(
        self,
        parser: DocumentParserPort,
        embedder: EmbeddingPort,
        store: DocumentStorePort,
        chunking_config: ChunkingConfig | None = None,
    ) -> None:
        self._parser = parser
        self._embedder = embedder
        self._store = store
        self._chunking_config = chunking_config

    async def execute(
        self,
        title: str,
        source_type: SourceType,
        raw_content: bytes | str,
    ) -> Document:
        """Ingest raw PDF or Markdown content and return the indexed Document."""
        extracted_text = await self._parser.extract_text(raw_content, source_type)
        document = Document(title=title, source_type=source_type, content=extracted_text)

        chunk_texts = chunk_text(extracted_text, source_type, self._chunking_config)
        embeddings = await self._embedder.embed_batch(chunk_texts)
        for text, embedding in zip(chunk_texts, embeddings, strict=True):
            document.add_chunk(content=text, embedding=embedding)

        await self._store.save_document(document)
        return document
