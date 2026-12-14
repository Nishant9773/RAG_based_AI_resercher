"""Multi-document comparison (Gemini 2.5 Pro structured output)."""

import json
import uuid
from typing import Any

from pydantic import BaseModel

from app.db.session import fetch_all
from app.schemas import CompareAspectRow, CompareCell, CompareResponse
from app.services.chat_service import extract_citations
from app.services.gemini import generate_json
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


COMPARE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "aspects": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "aspect": {"type": "STRING"},
                    "entries": {
                        "type": "ARRAY",
                        "items": {
                            "type": "OBJECT",
                            "properties": {
                                "doc_id": {"type": "STRING"},
                                "summary": {"type": "STRING"},
                            },
                            "required": ["doc_id", "summary"],
                        },
                    },
                },
                "required": ["aspect", "entries"],
            },
        },
        "narrative": {"type": "STRING"},
    },
    "required": ["aspects", "narrative"],
}


def _api_key(env: Any) -> str:
    return getattr(env, "GEMINI_API_KEY", "") or ""


async def compare_documents(
    env: Any,
    db: Any,
    user_id: uuid.UUID,
    document_ids: list[uuid.UUID],
    aspects: list[str],
) -> CompareResponse:
    placeholders = ", ".join("?" for _ in document_ids)
    rows = await fetch_all(
        db,
        "SELECT id, title FROM documents "
        f"WHERE user_id = ? AND status = 'ready' AND id IN ({placeholders})",
        [str(user_id), *[str(doc_id) for doc_id in document_ids]],
    )
    if len(rows) < 2:
        raise ValueError("At least 2 ready documents are required for comparison.")

    doc_titles = {str(row["id"]): str(row["title"]) for row in rows}

    all_chunks: list[RetrievedChunk] = []
    context_sections: list[str] = []
    chunk_counter = 1

    for aspect in aspects:
        aspect_lines = [f"### Aspect: {aspect}"]
        for row in rows:
            doc_id = uuid.UUID(str(row["id"]))
            chunks = await retrieve_top_chunks(
                env=env,
                user_id=user_id,
                document_ids=[doc_id],
                query=aspect,
                top_k=3,
            )
            for chunk in chunks:
                all_chunks.append(chunk)
                aspect_lines.append(
                    f"[{chunk_counter}] ({doc_titles[str(doc_id)]}, doc_id={doc_id}, "
                    f"p.{chunk.page_start}): {chunk.content}"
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

    parsed = await generate_json(
        _api_key(env),
        COMPARE_MODEL,
        prompt,
        response_schema=COMPARE_SCHEMA,
        temperature=0.2,
    )
    output = _CompareLLMOutput.model_validate(parsed)

    result_rows: list[CompareAspectRow] = []
    for item in output.aspects:
        papers_map: dict[str, CompareCell] = {}
        for entry in item.entries:
            citations = extract_citations(entry.summary, all_chunks)
            papers_map[entry.doc_id] = CompareCell(
                text=entry.summary,
                citations=citations,
            )
        result_rows.append(CompareAspectRow(aspect=item.aspect, papers=papers_map))

    return CompareResponse(
        document_titles=doc_titles,
        rows=result_rows,
        narrative=output.narrative,
    )
