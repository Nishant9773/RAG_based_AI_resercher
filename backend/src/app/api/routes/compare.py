import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_current_user
from app.db.session import get_db, get_env
from app.schemas import CompareRequest, CompareResponse
from app.services.compare_service import compare_documents

router = APIRouter(prefix="/compare", tags=["compare"])


@router.post("", response_model=CompareResponse)
async def compare(
    body: CompareRequest,
    user_id: uuid.UUID = Depends(get_current_user),
    env: Any = Depends(get_env),
    db: Any = Depends(get_db),
) -> CompareResponse:
    try:
        return await compare_documents(
            env=env,
            db=db,
            user_id=user_id,
            document_ids=body.document_ids,
            aspects=body.aspects,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
