import logging
import uuid

import fitz  # PyMuPDF
from sqlalchemy import select

from app.core.config import settings
from app.db.models import Chunk, Document
from app.db.session import AsyncSessionLocal
from app.services.chunker import PageText, chunk_pages
from app.services.embeddings import embed_documents

logger = logging.getLogger(__name__)


def extract_pages_from_pdf(pdf_bytes: bytes) -> tuple[list[PageText], int]:
    """Extract text per page using PyMuPDF. Returns (pages, total_page_count)."""
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        page_count = len(doc)
        if page_count > settings.MAX_PDF_PAGES:
            raise ValueError(
                f"PDF has {page_count} pages, exceeding the {settings.MAX_PDF_PAGES}-page limit."
            )
        pages: list[PageText] = []
        for idx, page in enumerate(doc, start=1):
            text = page.get_text("text") or ""
            pages.append(PageText(page_number=idx, text=text))
        return pages, page_count


async def process_document(document_id: uuid.UUID, user_id: uuid.UUID, pdf_bytes: bytes) -> None:
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Document).where(Document.id == document_id, Document.user_id == user_id)
        )
        doc_row = result.scalar_one_or_none()
        if doc_row is None:
            logger.error("Document %s not found for ingestion", document_id)
            return

        try:
            doc_row.status = "processing"
            await db.commit()

            pages, page_count = extract_pages_from_pdf(pdf_bytes)
            doc_row.page_count = page_count

            chunks = chunk_pages(pages, target_tokens=800, overlap_tokens=100)
            if not chunks:
                raise ValueError(
                    "No extractable text found in PDF. Scanned or image-only PDFs are not supported."
                )

            vectors = await embed_documents([c.content for c in chunks])
            if len(vectors) != len(chunks):
                raise RuntimeError("Embedding count mismatch during ingestion")

            chunk_rows = [
                Chunk(
                    document_id=document_id,
                    user_id=user_id,
                    content=chunk.content,
                    page_start=chunk.page_start,
                    page_end=chunk.page_end,
                    chunk_index=chunk.chunk_index,
                    embedding=vector,
                )
                for chunk, vector in zip(chunks, vectors)
            ]
            db.add_all(chunk_rows)
            doc_row.status = "ready"
            doc_row.error = None
            await db.commit()
            logger.info("Document %s ingested (%d pages, %d chunks)", document_id, page_count, len(chunks))

        except Exception as exc:
            logger.exception("Ingestion failed for document %s: %s", document_id, exc)
            doc_row.status = "failed"
            doc_row.error = str(exc)[:500]
            await db.commit()
