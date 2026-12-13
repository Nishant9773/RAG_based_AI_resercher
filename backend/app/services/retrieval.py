import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Chunk, Document
from app.services.embeddings import embed_query


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    page_start: int
    page_end: int
    content: str


async def retrieve_top_chunks(
    db: AsyncSession,
    user_id: uuid.UUID,
    document_ids: list[uuid.UUID],
    query: str,
    top_k: int = 8,
) -> list[RetrievedChunk]:
    if not document_ids:
        return []

    query_embedding = await embed_query(query)
    distance = Chunk.embedding.cosine_distance(query_embedding)

    stmt = (
        select(Chunk, Document.title)
        .join(Document, Chunk.document_id == Document.id)
        .where(
            Chunk.user_id == user_id,
            Document.user_id == user_id,
            Document.status == "ready",
            Chunk.document_id.in_(document_ids),
        )
        .order_by(distance.asc())
        .limit(top_k)
    )

    result = await db.execute(stmt)
    rows = result.all()

    return [
        RetrievedChunk(
            chunk_id=chunk.id,
            document_id=chunk.document_id,
            document_title=title,
            page_start=chunk.page_start,
            page_end=chunk.page_end,
            content=chunk.content,
        )
        for chunk, title in rows
    ]
