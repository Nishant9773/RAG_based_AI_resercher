import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.db.session import get_db, get_env
from app.schemas import ChatRequest
from app.services.chat_service import stream_chat_response

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("")
async def chat(
    body: ChatRequest,
    user_id: uuid.UUID = Depends(get_current_user),
    env: Any = Depends(get_env),
    db: Any = Depends(get_db),
) -> StreamingResponse:
    settings = get_settings(env)
    if len(body.document_ids) > settings.max_docs_per_chat:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Maximum {settings.max_docs_per_chat} documents allowed per chat.",
        )

    return StreamingResponse(
        stream_chat_response(
            env=env,
            db=db,
            user_id=user_id,
            conversation_id=body.conversation_id,
            document_ids=body.document_ids,
            user_message=body.message,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
