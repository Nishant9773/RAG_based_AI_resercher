import asyncio
import json
import logging
import re
import uuid
from collections.abc import AsyncGenerator
from typing import Any

from google import genai
from google.genai import types
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models import Conversation, ConversationDocument, Message
from app.schemas import Citation
from app.services.retrieval import RetrievedChunk, retrieve_top_chunks

logger = logging.getLogger(__name__)

CHAT_MODEL = "gemini-2.5-flash"

SYSTEM_PROMPT = """You are an AI Research Assistant. Answer the user's question ONLY using the provided context excerpts from their research papers.
Rules:
1. If the answer is not supported by the provided context, say: "Not found in documents."
2. Cite every factual claim inline using bracketed numbers like [1], [2] corresponding to the numbered context excerpts.
3. Do not invent citations, page numbers, or external facts.
4. Be concise, accurate, and clear."""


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


async def stream_chat_response(
    db: AsyncSession,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID | None,
    document_ids: list[uuid.UUID],
    user_message: str,
) -> AsyncGenerator[str, None]:
    # Resolve or create conversation
    conv: Conversation | None = None
    if conversation_id is not None:
        res = await db.execute(
            select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user_id)
        )
        conv = res.scalar_one_or_none()

    if conv is None:
        conv = Conversation(user_id=user_id, title="New Chat")
        db.add(conv)
        await db.flush()
        for doc_id in document_ids:
            db.add(ConversationDocument(conversation_id=conv.id, document_id=doc_id))

    # Persist user message
    user_msg = Message(
        conversation_id=conv.id,
        role="user",
        content=user_message,
        citations=[],
    )
    db.add(user_msg)
    await db.commit()

    chunks = await retrieve_top_chunks(db, user_id, document_ids, user_message, top_k=8)

    if not chunks:
        fallback = "Not found in documents."
        assistant_msg = Message(
            conversation_id=conv.id,
            role="assistant",
            content=fallback,
            citations=[],
        )
        db.add(assistant_msg)
        await db.commit()
        yield _sse_event({"type": "token", "text": fallback})
        yield _sse_event(
            {"type": "done", "conversation_id": str(conv.id), "citations": []}
        )
        return

    context_block = _build_context_block(chunks)
    prompt = f"Context:\n{context_block}\n\nQuestion: {user_message}"

    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    full_answer_parts: list[str] = []

    try:
        stream = client.models.generate_content_stream(
            model=CHAT_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                temperature=0.2,
            ),
        )
        for chunk in stream:
            text = getattr(chunk, "text", None)
            if text:
                full_answer_parts.append(text)
                yield _sse_event({"type": "token", "text": text})
    except Exception as exc:
        logger.exception("Gemini streaming error: %s", exc)
        yield _sse_event({"type": "error", "message": "Failed to generate response."})
        return

    full_answer = "".join(full_answer_parts).strip()
    citations = extract_citations(full_answer, chunks)
    citations_json = [c.model_dump(mode="json") for c in citations]

    assistant_msg = Message(
        conversation_id=conv.id,
        role="assistant",
        content=full_answer,
        citations=citations_json,
    )
    db.add(assistant_msg)

    if conv.title == "New Chat":
        try:
            title_resp = await asyncio.to_thread(
                client.models.generate_content,
                model=CHAT_MODEL,
                contents=(
                    "Generate a concise 3 to 6 word title for this research Q&A exchange. "
                    "Return only the title text without quotes.\n\n"
                    f"Question: {user_message}\nAnswer: {full_answer[:400]}"
                ),
            )
            generated_title = (title_resp.text or "").strip().strip('"').strip("'")
            if generated_title:
                conv.title = generated_title[:120]
        except Exception as exc:
            logger.warning("Auto-title generation failed: %s", exc)

    await db.commit()

    yield _sse_event(
        {
            "type": "done",
            "conversation_id": str(conv.id),
            "title": conv.title,
            "citations": citations_json,
        }
    )
