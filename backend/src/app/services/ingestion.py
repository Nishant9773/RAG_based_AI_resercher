"""PDF ingestion: extract text, chunk, embed, persist to D1 and Vectorize.

Runs inline inside the request (no background worker): Pyodide has no threads,
so the caller awaits this coroutine before returning the upload response.
"""

import logging
import uuid
from io import BytesIO
from typing import Any

from app.db.session import execute, execute_batch
from app.services.chunker import PageText, chunk_pages
from app.services.embeddings import embed_documents
from app.services.retrieval import delete_vectors

logger = logging.getLogger(__name__)

D1_BATCH_SIZE = 25
VECTOR_BATCH_SIZE = 100


def extract_pages_from_pdf(pdf_bytes: bytes, max_pages: int) -> tuple[list[PageText], int]:
    """Extract per-page text with pure-Python ``pypdf`` (PyMuPDF cannot run in Pyodide)."""
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(pdf_bytes))
    if reader.is_encrypted:
        raise ValueError("Encrypted PDFs are not supported.")

    page_count = len(reader.pages)
    if page_count > max_pages:
        raise ValueError(f"PDF has {page_count} pages, exceeding the {max_pages}-page limit.")

    pages: list[PageText] = []
    for index, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception as exc:  # malformed page content
            logger.warning("Failed to extract text from page %d: %s", index, exc)
            text = ""
        pages.append(PageText(page_number=index, text=text))
    return pages, page_count


async def _mark_failed(db: Any, document_id: str, user_id: str, message: str) -> None:
    await execute(
        db,
        "UPDATE documents SET status = 'failed', error = ? WHERE id = ? AND user_id = ?",
        [message[:500], document_id, user_id],
    )


async def process_document(
    env: Any,
    document_id: uuid.UUID,
    user_id: uuid.UUID,
    pdf_bytes: bytes,
    *,
    max_pages: int = 150,
) -> None:
    """Ingest one uploaded PDF; sets ``status`` to ``ready`` or ``failed``."""
    db = env.DB
    doc_key = str(document_id)
    user_key = str(user_id)

    await execute(
        db,
        "UPDATE documents SET status = 'processing' WHERE id = ? AND user_id = ?",
        [doc_key, user_key],
    )

    chunk_ids: list[str] = []
    try:
        pages, page_count = extract_pages_from_pdf(pdf_bytes, max_pages)
        chunks = chunk_pages(pages, target_tokens=800, overlap_tokens=100)
        if not chunks:
            raise ValueError(
                "No extractable text found in PDF. Scanned or image-only PDFs are not supported."
            )

        vectors = await embed_documents(env, [chunk.content for chunk in chunks])
        if len(vectors) != len(chunks):
            raise RuntimeError("Embedding count mismatch during ingestion")

        statements = []
        for chunk in chunks:
            chunk_id = str(uuid.uuid4())
            chunk_ids.append(chunk_id)
            statements.append(
                db.prepare(
                    "INSERT INTO chunks "
                    "(id, document_id, user_id, content, page_start, page_end, chunk_index) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)"
                ).bind(
                    chunk_id,
                    doc_key,
                    user_key,
                    chunk.content,
                    chunk.page_start,
                    chunk.page_end,
                    chunk.chunk_index,
                )
            )
        for start in range(0, len(statements), D1_BATCH_SIZE):
            await execute_batch(db, statements[start : start + D1_BATCH_SIZE])

        vector_rows = [
            {
                "id": chunk_id,
                "values": vector,
                "metadata": {
                    "user_id": user_key,
                    "document_id": doc_key,
                    "page_start": chunk.page_start,
                    "page_end": chunk.page_end,
                },
            }
            for chunk_id, chunk, vector in zip(chunk_ids, chunks, vectors)
        ]
        for start in range(0, len(vector_rows), VECTOR_BATCH_SIZE):
            await env.VECTOR_INDEX.upsert(vector_rows[start : start + VECTOR_BATCH_SIZE])

        await execute(
            db,
            "UPDATE documents SET status = 'ready', page_count = ?, error = NULL "
            "WHERE id = ? AND user_id = ?",
            [page_count, doc_key, user_key],
        )
        logger.info(
            "Document %s ingested (%d pages, %d chunks)", doc_key, page_count, len(chunks)
        )
    except Exception as exc:
        logger.exception("Ingestion failed for document %s: %s", doc_key, exc)
        if chunk_ids:
            try:
                await delete_vectors(env, chunk_ids)
            except Exception as vector_exc:  # pragma: no cover - best effort cleanup
                logger.warning("Failed to delete vectors for %s: %s", doc_key, vector_exc)
            try:
                await execute(
                    db, "DELETE FROM chunks WHERE document_id = ? AND user_id = ?", [doc_key, user_key]
                )
            except Exception as chunk_exc:  # pragma: no cover - best effort cleanup
                logger.warning("Failed to delete chunks for %s: %s", doc_key, chunk_exc)
        await _mark_failed(db, doc_key, user_key, str(exc))
