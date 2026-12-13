import asyncio
import json
import uuid

from google import genai
from google.genai import types
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models import Document
from app.schemas import CompareAspectRow, CompareCell, CompareResponse
from app.services.chat_service import extract_citations
from app.services.retrieval import RetrievedChunk, retrieve_top_chunks

COMPARE_MODEL = "gemini-2.5-pro"


class _PaperAspectEntry(BaseModel):
    doc_id: str
    summary: str


class _AspectComparison(BaseModel):
    aspect: str
    entries: list[_PaperAspectEntry]


class _CompareLLMOutput(BaseModel):
    aspects: list[_AspectComparison]
    narrative: str


async def compare_documents(
    db: AsyncSession,
    user_id: uuid.UUID,
    document_ids: list[uuid.UUID],
    aspects: list[str],
) -> CompareResponse:
    res = await db.execute(
        select(Document).where(
            Document.user_id == user_id,
            Document.id.in_(document_ids),
            Document.status == "ready",
        )
    )
    docs = list(res.scalars().all())
    if len(docs) < 2:
        raise ValueError("At least 2 ready documents are required for comparison.")

    doc_titles = {str(d.id): d.title for d in docs}

    all_chunks: list[RetrievedChunk] = []
    context_sections: list[str] = []
    chunk_counter = 1

    for aspect in aspects:
        aspect_lines = [f"### Aspect: {aspect}"]
        for doc in docs:
            chunks = await retrieve_top_chunks(
                db=db,
                user_id=user_id,
                document_ids=[doc.id],
                query=aspect,
                top_k=3,
            )
            for chunk in chunks:
                all_chunks.append(chunk)
                aspect_lines.append(
                    f"[{chunk_counter}] ({doc.title}, doc_id={doc.id}, p.{chunk.page_start}): {chunk.content}"
                )
                chunk_counter += 1
        context_sections.append("\n".join(aspect_lines))

    prompt = (
        "Compare the following research papers across the requested aspects using ONLY the provided excerpts.\n"
        "For each aspect and each doc_id, provide a concise summary citing the excerpt numbers like [1], [2]. "
        "If an aspect is not mentioned for a paper, state 'Not found in documents.'\n"
        "Also provide an overall comparative narrative.\n\n"
        f"Papers:\n{json.dumps(doc_titles, indent=2)}\n\n"
        f"Aspects: {', '.join(aspects)}\n\n"
        "Excerpts:\n" + "\n\n".join(context_sections)
    )

    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    response = await asyncio.to_thread(
        client.models.generate_content,
        model=COMPARE_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=_CompareLLMOutput,
            temperature=0.2,
        ),
    )

    parsed = _CompareLLMOutput.model_validate_json(response.text)

    rows: list[CompareAspectRow] = []
    for item in parsed.aspects:
        papers_map: dict[str, CompareCell] = {}
        for entry in item.entries:
            citations = extract_citations(entry.summary, all_chunks)
            papers_map[entry.doc_id] = CompareCell(
                text=entry.summary,
                citations=citations,
            )
        rows.append(CompareAspectRow(aspect=item.aspect, papers=papers_map))

    return CompareResponse(
        document_titles=doc_titles,
        rows=rows,
        narrative=parsed.narrative,
    )
