"""Row models for the D1 (SQLite) schema.

No ORM and no declarative base: D1 returns plain Python dicts (via the Workers
runtime SDK) and these dataclasses map a row to typed attributes. Query strings
live next to the code that runs them; the column lists below keep ``SELECT`` and
``from_row`` in sync.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping

DOCUMENT_COLUMNS = (
    "id, user_id, title, filename, storage_path, page_count, status, error, created_at"
)
CHUNK_COLUMNS = (
    "id, document_id, user_id, content, page_start, page_end, chunk_index, created_at"
)
CONVERSATION_COLUMNS = "id, user_id, title, created_at, updated_at"
MESSAGE_COLUMNS = "id, conversation_id, role, content, citations, created_at"
SUMMARY_COLUMNS = "id, document_id, user_id, kind, content, created_at"


def _to_uuid(value: Any) -> uuid.UUID:
    return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))


def _to_datetime(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, tz=timezone.utc)
    if value is None:
        return datetime.now(timezone.utc)
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return datetime.now(timezone.utc)


def _to_json(value: Any, default: Any) -> Any:
    if value is None:
        return default
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(str(value))
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True, slots=True)
class Document:
    id: uuid.UUID
    user_id: uuid.UUID
    title: str
    filename: str
    storage_path: str
    page_count: int
    status: str
    error: str | None
    created_at: datetime

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> "Document":
        return cls(
            id=_to_uuid(row["id"]),
            user_id=_to_uuid(row["user_id"]),
            title=str(row["title"]),
            filename=str(row["filename"]),
            storage_path=str(row["storage_path"]),
            page_count=int(row["page_count"] or 0),
            status=str(row["status"]),
            error=row["error"],
            created_at=_to_datetime(row["created_at"]),
        )


@dataclass(frozen=True, slots=True)
class Chunk:
    id: uuid.UUID
    document_id: uuid.UUID
    user_id: uuid.UUID
    content: str
    page_start: int
    page_end: int
    chunk_index: int
    created_at: datetime

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> "Chunk":
        return cls(
            id=_to_uuid(row["id"]),
            document_id=_to_uuid(row["document_id"]),
            user_id=_to_uuid(row["user_id"]),
            content=str(row["content"]),
            page_start=int(row["page_start"]),
            page_end=int(row["page_end"]),
            chunk_index=int(row["chunk_index"]),
            created_at=_to_datetime(row["created_at"]),
        )


@dataclass(frozen=True, slots=True)
class Conversation:
    id: uuid.UUID
    user_id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> "Conversation":
        return cls(
            id=_to_uuid(row["id"]),
            user_id=_to_uuid(row["user_id"]),
            title=str(row["title"]),
            created_at=_to_datetime(row["created_at"]),
            updated_at=_to_datetime(row["updated_at"]),
        )


@dataclass(frozen=True, slots=True)
class Message:
    id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    citations: list[dict[str, Any]]
    created_at: datetime

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> "Message":
        return cls(
            id=_to_uuid(row["id"]),
            conversation_id=_to_uuid(row["conversation_id"]),
            role=str(row["role"]),
            content=str(row["content"]),
            citations=_to_json(row["citations"], []),
            created_at=_to_datetime(row["created_at"]),
        )


@dataclass(frozen=True, slots=True)
class Summary:
    id: uuid.UUID
    document_id: uuid.UUID
    user_id: uuid.UUID
    kind: str
    content: dict[str, Any]
    created_at: datetime

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> "Summary":
        return cls(
            id=_to_uuid(row["id"]),
            document_id=_to_uuid(row["document_id"]),
            user_id=_to_uuid(row["user_id"]),
            kind=str(row["kind"]),
            content=_to_json(row["content"], {}),
            created_at=_to_datetime(row["created_at"]),
        )
