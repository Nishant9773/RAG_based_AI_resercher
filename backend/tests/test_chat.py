import json
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.chat_service import extract_citations, stream_chat_response
from app.services.retrieval import RetrievedChunk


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
        "/chat",
        json={"document_ids": [str(uuid.uuid4())], "message": "What is the method?"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_stream_chat_response_mocked_gemini() -> None:
    user_id = uuid.uuid4()
    doc_id = uuid.uuid4()

    mock_db = MagicMock()
    mock_db.add = MagicMock()
    mock_db.flush = AsyncMock()
    mock_db.commit = AsyncMock()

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

    mock_client = MagicMock()
    mock_client.models.generate_content_stream.return_value = [
        SimpleNamespace(text="The model achieved 94.5% accuracy "),
        SimpleNamespace(text="[1]."),
    ]
    mock_client.models.generate_content.return_value = SimpleNamespace(
        text="Benchmark Accuracy Results"
    )

    with (
        patch("app.services.chat_service.retrieve_top_chunks", new=AsyncMock(return_value=chunks)),
        patch("app.services.chat_service.genai.Client", return_value=mock_client),
    ):
        events: list[dict] = []
        async for raw in stream_chat_response(
            db=mock_db,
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
