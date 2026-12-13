import asyncio
import json
import uuid

from google import genai
from google.genai import types
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models import Chunk, Document, Summary
from app.schemas import SummaryContent, SummaryKind

SUMMARY_MODEL = "gemini-2.5-flash"

KIND_INSTRUCTIONS: dict[SummaryKind, str] = {
    "summary": "Provide a clear executive summary of the research paper, covering its motivation, core contribution, and main conclusion.",
    "findings": "Extract the key empirical or theoretical findings, metrics, and results reported in the paper.",
    "limitations": "Identify the limitations, assumptions, failure cases, or future work noted in the paper.",
    "methodology": "Describe the methodology, experimental setup, datasets, architecture, and evaluation metrics used.",
}


async def get_or_create_summary(
    db: AsyncSession,
    user_id: uuid.UUID,
    document_id: uuid.UUID,
    kind: SummaryKind,
    regenerate: bool = False,
) -> Summary:
    doc_res = await db.execute(
        select(Document).where(Document.id == document_id, Document.user_id == user_id)
    )
    doc = doc_res.scalar_one_or_none()
    if doc is None:
        raise LookupError("Document not found")
    if doc.status != "ready":
        raise ValueError("Document is not ready for summarization")

    existing_res = await db.execute(
        select(Summary).where(
            Summary.document_id == document_id,
            Summary.user_id == user_id,
            Summary.kind == kind,
        )
    )
    existing = existing_res.scalar_one_or_none()
    if existing is not None and not regenerate:
        return existing

    chunks_res = await db.execute(
        select(Chunk)
        .where(Chunk.document_id == document_id, Chunk.user_id == user_id)
        .order_by(Chunk.chunk_index.asc())
    )
    chunks = list(chunks_res.scalars().all())
    if not chunks:
        raise ValueError("No text chunks found for this document")

    # Single Gemini call: concatenate chunks (bounded to fit context comfortably)
    doc_text = "\n\n".join(f"[p.{c.page_start}] {c.content}" for c in chunks)
    if len(doc_text) > 120_000:
        doc_text = doc_text[:120_000]

    prompt = (
        f"Paper Title: {doc.title}\n"
        f"Task: {KIND_INSTRUCTIONS[kind]}\n"
        f"Include the page number (integer) for each item where applicable.\n\n"
        f"Paper Content:\n{doc_text}"
    )

    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    response = await asyncio.to_thread(
        client.models.generate_content,
        model=SUMMARY_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=SummaryContent,
            temperature=0.2,
        ),
    )

    parsed = json.loads(response.text)

    if existing is not None:
        existing.content = parsed
        await db.commit()
        await db.refresh(existing)
        return existing

    summary = Summary(
        document_id=document_id,
        user_id=user_id,
        kind=kind,
        content=parsed,
    )
    db.add(summary)
    await db.commit()
    await db.refresh(summary)
    return summary
