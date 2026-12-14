import logging
import uuid
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.db.models import DOCUMENT_COLUMNS, Document
from app.db.session import execute, fetch_all, fetch_one, get_db, get_env
from app.schemas import DocumentOut, SummaryKind, SummaryOut
from app.services.ingestion import process_document
from app.services.retrieval import delete_vectors
from app.services.storage import delete_pdf, get_pdf, upload_pdf
from app.services.summary_service import get_or_create_summary

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/documents", tags=["documents"])


def _validate_pdf(filename: str, content_type: str | None, content: bytes, max_mb: int) -> None:
    if content_type not in ("application/pdf", "application/octet-stream"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{filename}: invalid content type '{content_type}'. Only PDF is allowed.",
        )
    if not content.startswith(b"%PDF-"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{filename}: file does not appear to be a valid PDF.",
        )
    max_bytes = max_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"{filename}: exceeds {max_mb}MB limit.",
        )


def _to_out(row: Any) -> DocumentOut:
    return DocumentOut.model_validate(Document.from_row(row))


@router.post("", response_model=list[DocumentOut], status_code=status.HTTP_202_ACCEPTED)
async def upload_documents(
    files: list[UploadFile] = File(...),
    user_id: uuid.UUID = Depends(get_current_user),
    env: Any = Depends(get_env),
    db: Any = Depends(get_db),
) -> list[DocumentOut]:
    if not files:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No files provided.")

    settings = get_settings(env)
    created_ids: list[str] = []

    for file in files:
        content = await file.read()
        filename = file.filename or f"{uuid.uuid4()}.pdf"
        _validate_pdf(filename, file.content_type, content, settings.max_file_size_mb)

        doc_id = uuid.uuid4()
        title = filename.rsplit(".", 1)[0]
        storage_path = f"{user_id}/{doc_id}.pdf"

        await upload_pdf(env, storage_path, content)
        await execute(
            db,
            "INSERT INTO documents "
            "(id, user_id, title, filename, storage_path, page_count, status) "
            "VALUES (?, ?, ?, ?, ?, 0, 'uploading')",
            [str(doc_id), str(user_id), title, filename, storage_path],
        )
        created_ids.append(str(doc_id))

        await process_document(
            env,
            doc_id,
            user_id,
            content,
            max_pages=settings.max_pdf_pages,
        )

    docs: list[DocumentOut] = []
    for doc_id in created_ids:
        row = await fetch_one(
            db,
            f"SELECT {DOCUMENT_COLUMNS} FROM documents WHERE id = ? AND user_id = ?",
            [doc_id, str(user_id)],
        )
        if row is not None:
            docs.append(_to_out(row))
    return docs


@router.get("", response_model=list[DocumentOut])
async def list_documents(
    user_id: uuid.UUID = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> list[DocumentOut]:
    rows = await fetch_all(
        db,
        f"SELECT {DOCUMENT_COLUMNS} FROM documents WHERE user_id = ? ORDER BY created_at DESC",
        [str(user_id)],
    )
    return [_to_out(row) for row in rows]


@router.get("/{document_id}", response_model=DocumentOut)
async def get_document(
    document_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> DocumentOut:
    row = await fetch_one(
        db,
        f"SELECT {DOCUMENT_COLUMNS} FROM documents WHERE id = ? AND user_id = ?",
        [str(document_id), str(user_id)],
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    return _to_out(row)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user),
    env: Any = Depends(get_env),
    db: Any = Depends(get_db),
) -> Response:
    row = await fetch_one(
        db,
        f"SELECT {DOCUMENT_COLUMNS} FROM documents WHERE id = ? AND user_id = ?",
        [str(document_id), str(user_id)],
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    doc = Document.from_row(row)

    chunk_rows = await fetch_all(
        db,
        "SELECT id FROM chunks WHERE document_id = ? AND user_id = ?",
        [str(document_id), str(user_id)],
    )
    chunk_ids = [str(chunk["id"]) for chunk in chunk_rows]
    if chunk_ids:
        try:
            await delete_vectors(env, chunk_ids)
        except Exception as exc:
            logger.warning("Failed to delete vectors for %s: %s", document_id, exc)

    try:
        await delete_pdf(env, doc.storage_path)
    except Exception as exc:
        logger.warning("Failed to delete storage object %s: %s", doc.storage_path, exc)

    await execute(
        db, "DELETE FROM chunks WHERE document_id = ? AND user_id = ?", [str(document_id), str(user_id)]
    )
    await execute(
        db, "DELETE FROM documents WHERE id = ? AND user_id = ?", [str(document_id), str(user_id)]
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{document_id}/file")
async def get_document_file(
    document_id: uuid.UUID,
    user_id: uuid.UUID = Depends(get_current_user),
    env: Any = Depends(get_env),
    db: Any = Depends(get_db),
) -> Response:
    row = await fetch_one(
        db,
        f"SELECT {DOCUMENT_COLUMNS} FROM documents WHERE id = ? AND user_id = ?",
        [str(document_id), str(user_id)],
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    doc = Document.from_row(row)
    content = await get_pdf(env, doc.storage_path)
    if content is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="PDF file not found in storage"
        )

    safe_name = doc.filename.replace('"', "").replace("\r", "").replace("\n", "")
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{safe_name}"'},
    )


@router.post("/{document_id}/summary", response_model=SummaryOut)
async def summarize_document(
    document_id: uuid.UUID,
    kind: SummaryKind = Query("summary"),
    regenerate: bool = Query(False),
    user_id: uuid.UUID = Depends(get_current_user),
    env: Any = Depends(get_env),
    db: Any = Depends(get_db),
) -> SummaryOut:
    try:
        summary = await get_or_create_summary(
            env=env,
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
