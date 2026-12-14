"""Document summaries (cached in D1, generated with Gemini structured output)."""

import json
import uuid
from typing import Any

from app.db.models import SUMMARY_COLUMNS, Summary
from app.db.session import execute, fetch_all, fetch_one
from app.schemas import SummaryContent, SummaryKind
from app.services.gemini import generate_json

SUMMARY_MODEL = "gemini-2.5-flash"

KIND_INSTRUCTIONS: dict[SummaryKind, str] = {
    "summary": "Provide a clear executive summary of the research paper, covering its motivation, core contribution, and main conclusion.",
    "findings": "Extract the key empirical or theoretical findings, metrics, and results reported in the paper.",
    "limitations": "Identify the limitations, assumptions, failure cases, or future work noted in the paper.",
    "methodology": "Describe the methodology, experimental setup, datasets, architecture, and evaluation metrics used.",
}

SUMMARY_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "overview": {"type": "STRING"},
        "items": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "heading": {"type": "STRING"},
                    "detail": {"type": "STRING"},
                    "page": {"type": "INTEGER", "nullable": True},
                },
                "required": ["heading", "detail"],
            },
        },
    },
    "required": ["overview", "items"],
}


def _api_key(env: Any) -> str:
    return getattr(env, "GEMINI_API_KEY", "") or ""


async def get_or_create_summary(
    env: Any,
    db: Any,
    user_id: uuid.UUID,
    document_id: uuid.UUID,
    kind: SummaryKind,
    regenerate: bool = False,
) -> Summary:
    doc = await fetch_one(
        db,
        "SELECT id, title, status FROM documents WHERE id = ? AND user_id = ?",
        [str(document_id), str(user_id)],
    )
    if doc is None:
        raise LookupError("Document not found")
    if doc["status"] != "ready":
        raise ValueError("Document is not ready for summarization")

    existing_row = await fetch_one(
        db,
        f"SELECT {SUMMARY_COLUMNS} FROM summaries "
        "WHERE document_id = ? AND user_id = ? AND kind = ?",
        [str(document_id), str(user_id), kind],
    )
    if existing_row is not None and not regenerate:
        return Summary.from_row(existing_row)

    chunk_rows = await fetch_all(
        db,
        "SELECT content, page_start FROM chunks "
        "WHERE document_id = ? AND user_id = ? ORDER BY chunk_index ASC",
        [str(document_id), str(user_id)],
    )
    if not chunk_rows:
        raise ValueError("No text chunks found for this document")

    doc_text = "\n\n".join(
        f"[p.{row['page_start']}] {row['content']}" for row in chunk_rows
    )
    if len(doc_text) > 120_000:
        doc_text = doc_text[:120_000]

    prompt = (
        f"Paper Title: {doc['title']}\n"
        f"Task: {KIND_INSTRUCTIONS[kind]}\n"
        "Include the page number (integer) for each item where applicable.\n\n"
        f"Paper Content:\n{doc_text}"
    )

    parsed = await generate_json(
        _api_key(env),
        SUMMARY_MODEL,
        prompt,
        response_schema=SUMMARY_SCHEMA,
        temperature=0.2,
    )
    content = SummaryContent.model_validate(parsed).model_dump(mode="json")
    content_json = json.dumps(content)

    if existing_row is not None:
        await execute(
            db,
            "UPDATE summaries SET content = ? WHERE id = ? AND user_id = ?",
            [content_json, existing_row["id"], str(user_id)],
        )
        summary_id = str(existing_row["id"])
    else:
        summary_id = str(uuid.uuid4())
        await execute(
            db,
            "INSERT INTO summaries (id, document_id, user_id, kind, content) "
            "VALUES (?, ?, ?, ?, ?)",
            [summary_id, str(document_id), str(user_id), kind, content_json],
        )

    row = await fetch_one(
        db,
        f"SELECT {SUMMARY_COLUMNS} FROM summaries WHERE id = ? AND user_id = ?",
        [summary_id, str(user_id)],
    )
    if row is None:  # pragma: no cover - defensive
        raise RuntimeError("Summary could not be reloaded")
    return Summary.from_row(row)
