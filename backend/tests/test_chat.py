import json
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.chat_service import extract_citations, stream_chat_response
from app.services.retrieval import RetrievedChunk


class _FakeStatement:
    """Minimal stand-in for a D1 prepared statement."""

    def __init__(self, sql: str) -> None:
        self.sql = sql
        self.params: tuple[object, ...] = ()

    def bind(self, *params: object) -> "_FakeStatement":
        self.params = params
        return self

    async def first(self) -> None:
        return None

    async def all(self) -> SimpleNamespace:
        return SimpleNamespace(results=[])

    async def run(self) -> None:
        return None


class _FakeD1:
    """Just enough of the D1 binding for the chat service write path."""

    def __init__(self) -> None:
        self.statements: list[_FakeStatement] = []

    def prepare(self, sql: str) -> _FakeStatement:
        statement = _FakeStatement(sql)
        self.statements.append(statement)
        return statement

    async def batch(self, statements: list[_FakeStatement]) -> None:
        return None


def test_extract_citations_maps_referenced_chunks_only() -> None:
    doc1 = uuid.uuid4()
    doc2 = uuid.uuid4()
    chunks = [
        RetrievedChunk(
            chunk_id=uuid.uuid4(),
            document_id=doc1,
            document_title="Attention Is All You Need",
            page_start=3,
            page_end=3,
            content="Scaled dot-product attention computes weights via softmax.",
        ),
        RetrievedChunk(
            chunk_id=uuid.uuid4(),
            document_id=doc2,
            document_title="BERT",
            page_start=5,
            page_end=5,
            content="Masked language modeling pretrains deep bidirectional representations.",
        ),
    ]

    citations = extract_citations("Transformers use scaled dot-product attention [1].", chunks)
    assert len(citations) == 1
    assert citations[0].doc_id == doc1
    assert citations[0].title == "Attention Is All You Need"
    assert citations[0].page == 3


def test_chat_requires_auth() -> None:
    client = TestClient(app)
    resp = client.post(
        "/api/chat",
        json={"document_ids": [str(uuid.uuid4())], "message": "What is the method?"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_stream_chat_response_mocked_gemini() -> None:
    user_id = uuid.uuid4()
    doc_id = uuid.uuid4()

    db = _FakeD1()
    env = SimpleNamespace(GEMINI_API_KEY="test-key")

    chunks = [
        RetrievedChunk(
            chunk_id=uuid.uuid4(),
            document_id=doc_id,
            document_title="Test Paper",
            page_start=2,
            page_end=2,
            content="The model achieved 94.5% accuracy on the benchmark.",
        )
    ]

    async def fake_stream(*args: object, **kwargs: object):
        yield "The model achieved 94.5% accuracy "
        yield "[1]."

    with (
        patch("app.services.chat_service.retrieve_top_chunks", new=AsyncMock(return_value=chunks)),
        patch("app.services.chat_service.stream_text", new=fake_stream),
        patch(
            "app.services.chat_service.generate_text",
            new=AsyncMock(return_value="Benchmark Accuracy Results"),
        ),
    ):
        events: list[dict] = []
        async for raw in stream_chat_response(
            env=env,
            db=db,
            user_id=user_id,
            conversation_id=None,
            document_ids=[doc_id],
            user_message="What accuracy did the model achieve?",
        ):
            assert raw.startswith("data: ")
            events.append(json.loads(raw[6:].strip()))

    tokens = [e["text"] for e in events if e["type"] == "token"]
    assert "".join(tokens) == "The model achieved 94.5% accuracy [1]."

    done_event = next(e for e in events if e["type"] == "done")
    assert done_event["title"] == "Benchmark Accuracy Results"
    assert len(done_event["citations"]) == 1
    assert done_event["citations"][0]["doc_id"] == str(doc_id)
    assert done_event["citations"][0]["page"] == 2

    # Conversation link + user/assistant messages + title update were written.
    assert any("INSERT INTO conversations" in stmt.sql for stmt in db.statements)
    assert any("INSERT INTO messages" in stmt.sql for stmt in db.statements)
    assert any("UPDATE conversations SET title" in stmt.sql for stmt in db.statements)
