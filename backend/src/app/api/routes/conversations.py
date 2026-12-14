import uuid
from typing import Any, Mapping

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_current_user
from app.db.models import CONVERSATION_COLUMNS, MESSAGE_COLUMNS, Conversation, Message
from app.db.session import execute, execute_batch, fetch_all, fetch_one, get_db
from app.schemas import ConversationCreate, ConversationOut, ConversationRename, MessageOut

router = APIRouter(prefix="/conversations", tags=["conversations"])


def _to_conv_out(row: Mapping[str, Any], document_ids: list[uuid.UUID]) -> ConversationOut:
    conv = Conversation.from_row(row)
    return ConversationOut(
        id=conv.id,
        user_id=conv.user_id,
        title=conv.title,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        document_ids=document_ids,
    )


async def _document_ids_by_conversation(
    db: Any, user_id: uuid.UUID
) -> dict[str, list[uuid.UUID]]:
    links = await fetch_all(
        db,
        "SELECT cd.conversation_id, cd.document_id FROM conversation_documents cd "
        "JOIN conversations c ON c.id = cd.conversation_id WHERE c.user_id = ?",
        [str(user_id)],
    )
    grouped: dict[str, list[uuid.UUID]] = {}
    for link in links:
        grouped.setdefault(str(link["conversation_id"]), []).append(
            uuid.UUID(str(link["document_id"]))
        )
    return grouped


@router.get("", response_model=list[ConversationOut])
async def list_conversations(
    user_id: uuid.UUID = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> list[ConversationOut]:
    rows = await fetch_all(
        db,
        f"SELECT {CONVERSATION_COLUMNS} FROM conversations WHERE user_id = ? "
        "ORDER BY updated_at DESC",
        [str(user_id)],
    )
    grouped = await _document_ids_by_conversation(db, user_id)
    return [_to_conv_out(row, grouped.get(str(row["id"]), [])) for row in rows]


@router.post("", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    body: ConversationCreate,
    user_id: uuid.UUID = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> ConversationOut:
    conv_id = uuid.uuid4()
    await execute(
        db,
        "INSERT INTO conversations (id, user_id, title) VALUES (?, ?, ?)",
        [str(conv_id), str(user_id), body.title],
    )
    links = [
        db.prepare(
            "INSERT OR IGNORE INTO conversation_documents (conversation_id, document_id) "
            "VALUES (?, ?)"
        ).bind(str(conv_id), str(doc_id))
        for doc_id in body.document_ids
    ]
    await execute_batch(db, links)

    row = await fetch_one(
        db,
        f"SELECT {CONVERSATION_COLUMNS} FROM conversations WHERE id = ? AND user_id = ?",
        [str(conv_id), str(user_id)],
    )
    if row is None:  # pragma: no cover - defensive
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Conversation could not be created",
        )
    return _to_conv_out(row, list(body.document_ids))


@router.patch("/{conversation_id}", response_model=ConversationOut)
async def rename_conversation(
    conversation_id: uuid.UUID,
    body: ConversationRename,
    user_id: uuid.UUID = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> ConversationOut:
    existing = await fetch_one(
        db,
        f"SELECT {CONVERSATION_COLUMNS} FROM conversations WHERE id = ? AND user_id = ?",
        [str(conversation_id), str(user_id)],
    )
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    await execute(
        db,
        "UPDATE conversations SET title = ?, "
        "updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id = ? AND user_id = ?",
        [body.title.strip(), str(conversation_id), str(user_id)],
    )

    row = await fetch_one(
        db,
        f"SELECT {CONVERSATION_COLUMNS} FROM conversations WHERE id = ? AND user_id = ?",
        [str(conversation_id), str(user_id)],
    )
    if row is None:  # pragma: no cover - defensive
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    grouped = await _document_ids_by_conversation(db, user_id)
    return _to_conv_out(row, grouped.get(str(conversation_id), []))


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> None:
    existing = await fetch_one(
        db,
        "SELECT id FROM conversations WHERE id = ? AND user_id = ?",
        [str(conversation_id), str(user_id)],
    )
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    await execute(
        db, "DELETE FROM messages WHERE conversation_id = ?", [str(conversation_id)]
    )
    await execute(
        db,
        "DELETE FROM conversation_documents WHERE conversation_id = ?",
        [str(conversation_id)],
    )
    await execute(
        db, "DELETE FROM conversations WHERE id = ? AND user_id = ?", [str(conversation_id), str(user_id)]
    )


@router.get("/{conversation_id}/messages", response_model=list[MessageOut])
async def get_conversation_messages(
    conversation_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> list[MessageOut]:
    existing = await fetch_one(
        db,
        "SELECT id FROM conversations WHERE id = ? AND user_id = ?",
        [str(conversation_id), str(user_id)],
    )
    if existing is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    rows = await fetch_all(
        db,
        f"SELECT {MESSAGE_COLUMNS} FROM messages WHERE conversation_id = ? "
        "ORDER BY created_at ASC, id ASC",
        [str(conversation_id)],
    )
    return [MessageOut.model_validate(Message.from_row(row)) for row in rows]
