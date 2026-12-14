"""Vector search over Cloudflare Vectorize with D1 hydration.

Only chunk ids and small metadata live in Vectorize; the chunk text stays in D1
so citations can be rendered without extra API calls.
"""

import uuid
from dataclasses import dataclass
from typing import Any, Mapping

from app.db.session import fetch_all
from app.services.embeddings import embed_query


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    page_start: int
    page_end: int
    content: str


def _field(obj: Any, name: str, default: Any = None) -> Any:
    """Read a field from a Python dict or a JS object returned by the runtime."""
    if isinstance(obj, Mapping):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _match_ids(result: Any) -> list[str]:
    matches = _field(result, "matches", []) or []
    ids: list[str] = []
    for match in matches:
        match_id = _field(match, "id")
        if match_id:
            ids.append(str(match_id))
    return ids


async def retrieve_top_chunks(
    env: Any,
    user_id: uuid.UUID,
    document_ids: list[uuid.UUID],
    query: str,
    top_k: int = 8,
) -> list[RetrievedChunk]:
    """Return the closest ready-document chunks for ``query``."""
    if not document_ids or top_k <= 0:
        return []

    query_vector = await embed_query(env, query)

    result = await env.VECTOR_INDEX.query(
        query_vector,
        {
            "topK": top_k,
            "returnMetadata": "all",
            "returnValues": False,
            "filter": {
                "user_id": str(user_id),
                "document_id": {"$in": [str(doc_id) for doc_id in document_ids]},
            },
        },
    )

    chunk_ids = _match_ids(result)
    if not chunk_ids:
        return []

    placeholders = ", ".join("?" for _ in chunk_ids)
    rows = await fetch_all(
        env.DB,
        (
            "SELECT c.id, c.document_id, c.content, c.page_start, c.page_end, d.title "
            "FROM chunks c JOIN documents d ON d.id = c.document_id "
            f"WHERE c.user_id = ? AND d.user_id = ? AND d.status = 'ready' "
            f"AND c.id IN ({placeholders})"
        ),
        [str(user_id), str(user_id), *chunk_ids],
    )

    by_id = {str(row["id"]): row for row in rows}
    chunks: list[RetrievedChunk] = []
    for chunk_id in chunk_ids:
        row = by_id.get(chunk_id)
        if row is None:
            continue
        chunks.append(
            RetrievedChunk(
                chunk_id=uuid.UUID(str(row["id"])),
                document_id=uuid.UUID(str(row["document_id"])),
                document_title=str(row["title"]),
                page_start=int(row["page_start"]),
                page_end=int(row["page_end"]),
                content=str(row["content"]),
            )
        )
    return chunks


async def delete_vectors(env: Any, chunk_ids: list[str]) -> None:
    """Delete chunk vectors in batches (Vectorize caps ids per call)."""
    batch_size = 100
    for start in range(0, len(chunk_ids), batch_size):
        await env.VECTOR_INDEX.deleteByIds(chunk_ids[start : start + batch_size])
