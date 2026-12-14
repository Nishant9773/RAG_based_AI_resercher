"""Streaming RAG chat over D1 + Vectorize + Gemini."""

import json
import logging
import re
import uuid
from collections.abc import AsyncGenerator
from typing import Any

from app.db.session import execute, execute_batch, fetch_one
from app.schemas import Citation
from app.services.gemini import generate_text, stream_text
from app.services.retrieval import RetrievedChunk, retrieve_top_chunks

logger = logging.getLogger(__name__)

CHAT_MODEL = "gemini-2.5-flash"

SYSTEM_PROMPT = """You are an AI Research Assistant. Answer the user's question ONLY using the provided context excerpts from their research papers.
Rules:
1. If the answer is not supported by the provided context, say: "Not found in documents."
2. Cite every factual claim inline using bracketed numbers like [1], [2] corresponding to the numbered context excerpts.
3. Do not invent citations, page numbers, or external facts.
4. Be concise, accurate, and clear."""


def _api_key(env: Any) -> str:
    return getattr(env, "GEMINI_API_KEY", "") or ""


def _build_context_block(chunks: list[RetrievedChunk]) -> str:
    parts: list[str] = []
    for idx, chunk in enumerate(chunks, start=1):
        parts.append(
            f"[{idx}] Document: {chunk.document_title} (doc_id={chunk.document_id}, page={chunk.page_start})\n"
            f"{chunk.content}"
        )
    return "\n\n".join(parts)


def extract_citations(answer_text: str, chunks: list[RetrievedChunk]) -> list[Citation]:
    referenced = {int(m) for m in re.findall(r"\[(\d+)\]", answer_text)}
    citations: list[Citation] = []
    seen: set[tuple[uuid.UUID, int]] = set()

    for idx in sorted(referenced):
        if 1 <= idx <= len(chunks):
            chunk = chunks[idx - 1]
            key = (chunk.document_id, chunk.page_start)
            if key in seen:
                continue
            seen.add(key)
            snippet = chunk.content[:220].strip()
            if len(chunk.content) > 220:
                snippet += "..."
            citations.append(
                Citation(
                    doc_id=chunk.document_id,
                    title=chunk.document_title,
                    page=chunk.page_start,
                    snippet=snippet,
                )
            )
    return citations


def _sse_event(payload: dict[str, Any]) -> str:
    return f"data: {json.dumps(payload)}\n\n"


async def _resolve_conversation(
    db: Any,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID | None,
    document_ids: list[uuid.UUID],
) -> tuple[uuid.UUID, str]:
    if conversation_id is not None:
        row = await fetch_one(
            db,
            "SELECT id, title FROM conversations WHERE id = ? AND user_id = ?",
            [str(conversation_id), str(user_id)],
        )
        if row is not None:
            return uuid.UUID(str(row["id"])), str(row["title"])

    conv_id = uuid.uuid4()
    await execute(
        db,
        "INSERT INTO conversations (id, user_id, title) VALUES (?, ?, ?)",
        [str(conv_id), str(user_id), "New Chat"],
    )
    links = [
        db.prepare(
            "INSERT OR IGNORE INTO conversation_documents (conversation_id, document_id) "
            "VALUES (?, ?)"
        ).bind(str(conv_id), str(doc_id))
        for doc_id in document_ids
    ]
    await execute_batch(db, links)
    return conv_id, "New Chat"


async def _insert_message(
    db: Any,
    conversation_id: uuid.UUID,
    role: str,
    content: str,
    citations: list[dict[str, Any]],
) -> None:
    await execute(
        db,
        "INSERT INTO messages (id, conversation_id, role, content, citations) "
        "VALUES (?, ?, ?, ?, ?)",
        [str(uuid.uuid4()), str(conversation_id), role, content, json.dumps(citations)],
    )
    await execute(
        db,
        "UPDATE conversations SET updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') "
        "WHERE id = ?",
        [str(conversation_id)],
    )


async def stream_chat_response(
    *,
    env: Any,
    db: Any,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID | None,
    document_ids: list[uuid.UUID],
    user_message: str,
) -> AsyncGenerator[str, None]:
    conv_id, conv_title = await _resolve_conversation(
        db, user_id, conversation_id, document_ids
    )

    await _insert_message(db, conv_id, "user", user_message, [])

    chunks = await retrieve_top_chunks(env, user_id, document_ids, user_message, top_k=8)

    if not chunks:
        fallback = "Not found in documents."
        await _insert_message(db, conv_id, "assistant", fallback, [])
        yield _sse_event({"type": "token", "text": fallback})
        yield _sse_event({"type": "done", "conversation_id": str(conv_id), "citations": []})
        return

    context_block = _build_context_block(chunks)
    prompt = f"Context:\n{context_block}\n\nQuestion: {user_message}"

    full_answer_parts: list[str] = []
    try:
        async for text in stream_text(
            _api_key(env),
            CHAT_MODEL,
            prompt,
            system_instruction=SYSTEM_PROMPT,
            temperature=0.2,
        ):
            if text:
                full_answer_parts.append(text)
                yield _sse_event({"type": "token", "text": text})
    except Exception as exc:
        logger.exception("Gemini streaming error: %s", exc)
        yield _sse_event({"type": "error", "message": "Failed to generate response."})
        return

    full_answer = "".join(full_answer_parts).strip()
    citations = extract_citations(full_answer, chunks)
    citations_json = [citation.model_dump(mode="json") for citation in citations]

    await _insert_message(db, conv_id, "assistant", full_answer, citations_json)

    if conv_title == "New Chat":
        try:
            generated_title = await generate_text(
                _api_key(env),
                CHAT_MODEL,
                (
                    "Generate a concise 3 to 6 word title for this research Q&A exchange. "
                    "Return only the title text without quotes.\n\n"
                    f"Question: {user_message}\nAnswer: {full_answer[:400]}"
                ),
            )
            generated_title = generated_title.strip().strip('"').strip("'")
            if generated_title:
                conv_title = generated_title[:120]
                await execute(
                    db,
                    "UPDATE conversations SET title = ?, "
                    "updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') "
                    "WHERE id = ? AND user_id = ?",
                    [conv_title, str(conv_id), str(user_id)],
                )
        except Exception as exc:
            logger.warning("Auto-title generation failed: %s", exc)

    yield _sse_event(
        {
            "type": "done",
            "conversation_id": str(conv_id),
            "title": conv_title,
            "citations": citations_json,
        }
    )
