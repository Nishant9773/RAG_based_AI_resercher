from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


# --- Citations ---
class Citation(BaseModel):
    doc_id: UUID
    title: str
    page: int
    snippet: str


# --- Documents ---
class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    title: str
    filename: str
    storage_path: str
    page_count: int
    status: str
    error: str | None = None
    created_at: datetime


class DocumentSignedUrlOut(BaseModel):
    url: str


# --- Summaries ---
SummaryKind = Literal["summary", "findings", "limitations", "methodology"]


class SummaryCardItem(BaseModel):
    heading: str
    detail: str
    page: int | None = None


class SummaryContent(BaseModel):
    overview: str
    items: list[SummaryCardItem]


class SummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    document_id: UUID
    kind: str
    content: dict[str, Any]
    created_at: datetime


# --- Chat ---
class ChatRequest(BaseModel):
    conversation_id: UUID | None = None
    document_ids: list[UUID] = Field(min_length=1, max_length=10)
    message: str = Field(min_length=1, max_length=4000)


# --- Compare ---
class CompareRequest(BaseModel):
    document_ids: list[UUID] = Field(min_length=2, max_length=5)
    aspects: list[str] = Field(
        default_factory=lambda: ["objective", "method", "dataset", "results", "limitations"]
    )


class CompareCell(BaseModel):
    text: str
    citations: list[Citation] = Field(default_factory=list)


class CompareAspectRow(BaseModel):
    aspect: str
    papers: dict[str, CompareCell]


class CompareResponse(BaseModel):
    document_titles: dict[str, str]
    rows: list[CompareAspectRow]
    narrative: str


# --- Conversations & Messages ---
class ConversationCreate(BaseModel):
    title: str = "New Chat"
    document_ids: list[UUID] = Field(default_factory=list)


class ConversationRename(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    title: str
    created_at: datetime
    updated_at: datetime
    document_ids: list[UUID] = Field(default_factory=list)


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    conversation_id: UUID
    role: str
    content: str
    citations: list[Citation] = Field(default_factory=list)
    created_at: datetime
