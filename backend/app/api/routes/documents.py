import logging
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import settings
from app.db.models import Document
from app.db.session import get_db
from app.schemas import DocumentOut, DocumentSignedUrlOut, SummaryKind, SummaryOut
from app.services.ingestion import process_document
from app.services.storage import create_signed_url, delete_pdf, upload_pdf
from app.services.summary_service import get_or_create_summary

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/documents", tags=["documents"])


def _validate_pdf(file: UploadFile, content: bytes) -> None:
    if file.content_type not in ("application/pdf", "application/octet-stream"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{file.filename}: invalid content type '{file.content_type}'. Only PDF is allowed.",
        )
    if not content.startswith(b"%PDF-"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{file.filename}: file does not appear to be a valid PDF.",
        )
    max_bytes = settings.MAX_FILE_SIZE_MB * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"{file.filename}: exceeds {settings.MAX_FILE_SIZE_MB}MB limit.",
        )


@router.post("", response_model=list[DocumentOut], status_code=status.HTTP_202_ACCEPTED)
async def upload_documents(
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...),
    user_id: uuid.UUID = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[Document]:
    if not files:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No files provided.")

    created_docs: list[Document] = []
    pending_jobs: list[tuple[uuid.UUID, bytes]] = []

    for file in files:
        content = await file.read()
        _validate_pdf(file, content)

        doc_id = uuid.uuid4()
        filename = file.filename or f"{doc_id}.pdf"
        title = filename.rsplit(".", 1)[0]
        storage_path = f"{user_id}/{doc_id}.pdf"

        await upload_pdf(storage_path, content)

        doc = Document(
            id=doc_id,
            user_id=user_id,
            title=title,
            filename=filename,
            storage_path=storage_path,
            status="uploading",
        )
        db.add(doc)
        created_docs.append(doc)
        pending_jobs.append((doc_id, content))

    await db.commit()
    for doc in created_docs:
        await db.refresh(doc)

    for doc_id, content in pending_jobs:
        background_tasks.add_task(process_document, doc_id, user_id, content)

    return created_docs


@router.get("", response_model=list[DocumentOut])
async def list_documents(
    user_id: uuid.UUID = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[Document]:
    result = await db.execute(
        select(Document).where(Document.user_id == user_id).order_by(Document.created_at.desc())
    )
    return list(result.scalars().all())


@router.get("/{document_id}", response_model=DocumentOut)
async def get_document(
    document_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Document:
    result = await db.execute(
        select(Document).where(Document.id == document_id, Document.user_id == user_id)
    )
    doc = result.scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return doc


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    result = await db.execute(
        select(Document).where(Document.id == document_id, Document.user_id == user_id)
    )
    doc = result.scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    try:
        await delete_pdf(doc.storage_path)
    except Exception as exc:
        logger.warning("Failed to delete storage object %s: %s", doc.storage_path, exc)

    await db.delete(doc)
    await db.commit()


@router.get("/{document_id}/file", response_model=DocumentSignedUrlOut)
async def get_document_file(
    document_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DocumentSignedUrlOut:
    result = await db.execute(
        select(Document).where(Document.id == document_id, Document.user_id == user_id)
    )
    doc = result.scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    signed_url = await create_signed_url(doc.storage_path)
    return DocumentSignedUrlOut(url=signed_url)


@router.post("/{document_id}/summary", response_model=SummaryOut)
async def summarize_document(
    document_id: uuid.UUID,
    kind: SummaryKind = Query("summary"),
    regenerate: bool = Query(False),
    user_id: uuid.UUID = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SummaryOut:
    try:
        summary = await get_or_create_summary(
            db=db,
            user_id=user_id,
            document_id=document_id,
            kind=kind,
            regenerate=regenerate,
        )
        return SummaryOut.model_validate(summary)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
