"""PostgreSQL + pgvector + tsvector hybrid DocumentStorePort implementation."""

from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from agentflow.adapters.outbound.persistence.models import Base, DocumentChunkModel, DocumentModel
from agentflow.domain.entities import Document, DocumentChunk
from agentflow.domain.services.rrf import reciprocal_rank_fusion
from agentflow.domain.value_objects import SourceType


class PostgresDocumentStore:
    """Hybrid vector (pgvector) + full-text (tsvector) store backed by PostgreSQL 16."""

    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine
        self._session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
            engine,
            expire_on_commit=False,
        )

    async def init_schema(self) -> None:
        """Enable pgvector extension and create tables if they do not exist."""
        async with self._engine.begin() as conn:
            await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            await conn.run_sync(Base.metadata.create_all)

    async def save_document(self, document: Document) -> None:
        """Persist a document and its embedded chunks."""
        async with self._session_factory() as session, session.begin():
            doc_model = DocumentModel(
                id=document.id,
                title=document.title,
                source_type=document.source_type.value,
                content=document.content,
                created_at=document.created_at,
                chunks=[
                    DocumentChunkModel(
                        id=chunk.id,
                        document_id=document.id,
                        chunk_index=chunk.chunk_index,
                        content=chunk.content,
                        embedding=list(chunk.embedding) if chunk.embedding is not None else None,
                    )
                    for chunk in document.chunks
                ],
            )
            await session.merge(doc_model)

    async def get_document(self, document_id: UUID) -> Document | None:
        """Fetch a document and its ordered chunks by ID."""
        async with self._session_factory() as session:
            stmt = (
                select(DocumentModel)
                .options(selectinload(DocumentModel.chunks))
                .where(DocumentModel.id == document_id)
            )
            row = (await session.execute(stmt)).scalar_one_or_none()
            if row is None:
                return None
            return Document(
                id=row.id,
                title=row.title,
                source_type=SourceType(row.source_type),
                content=row.content,
                created_at=row.created_at,
                chunks=[
                    DocumentChunk(
                        id=c.id,
                        document_id=c.document_id,
                        content=c.content,
                        chunk_index=c.chunk_index,
                        embedding=tuple(c.embedding) if c.embedding is not None else None,
                    )
                    for c in row.chunks
                ],
            )

    async def hybrid_search(
        self,
        query_text: str,
        query_embedding: tuple[float, ...],
        top_k: int = 5,
    ) -> list[tuple[DocumentChunk, float]]:
        """Query pgvector cosine distance and tsvector FTS, then fuse via RRF."""
        candidate_limit = max(top_k * 3, 20)
        embedding_list = list(query_embedding)

        async with self._session_factory() as session:
            distance_expr = DocumentChunkModel.embedding.cosine_distance(embedding_list)
            vec_stmt = (
                select(DocumentChunkModel, (1.0 - distance_expr).label("vec_score"))
                .where(DocumentChunkModel.embedding.is_not(None))
                .order_by(distance_expr.asc())
                .limit(candidate_limit)
            )
            vec_rows = (await session.execute(vec_stmt)).all()

            ts_query = func.plainto_tsquery("english", query_text)
            rank_expr = func.ts_rank_cd(DocumentChunkModel.search_vector, ts_query)
            fts_stmt = (
                select(DocumentChunkModel, rank_expr.label("fts_score"))
                .where(DocumentChunkModel.search_vector.op("@@")(ts_query))
                .order_by(rank_expr.desc())
                .limit(candidate_limit)
            )
            fts_rows = (await session.execute(fts_stmt)).all()

        vector_results = [(_to_domain_chunk(row[0]), float(row[1])) for row in vec_rows]
        fts_results = [(_to_domain_chunk(row[0]), float(row[1])) for row in fts_rows]
        return reciprocal_rank_fusion(vector_results, fts_results, k=60, top_k=top_k)


def _to_domain_chunk(model: DocumentChunkModel) -> DocumentChunk:
    return DocumentChunk(
        id=model.id,
        document_id=model.document_id,
        content=model.content,
        chunk_index=model.chunk_index,
        embedding=tuple(model.embedding) if model.embedding is not None else None,
    )
