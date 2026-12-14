"""PDF object storage backed by the R2 binding ``DOCS_BUCKET``.

R2 payloads crossing the Workers/Pyodide boundary are JavaScript ``ArrayBuffer``
/ ``Uint8Array`` objects, hence the ``js`` imports inside the functions (so the
module stays importable under CPython for tests).
"""

from typing import Any


async def upload_pdf(env: Any, storage_path: str, content: bytes) -> None:
    """Store a PDF in R2 under ``storage_path``."""
    from js import Uint8Array

    await env.DOCS_BUCKET.put(
        storage_path,
        Uint8Array.new(content),
        {"httpMetadata": {"contentType": "application/pdf"}},
    )


async def get_pdf(env: Any, storage_path: str) -> bytes | None:
    """Return the stored PDF bytes, or ``None`` when the object is missing."""
    obj = await env.DOCS_BUCKET.get(storage_path)
    if obj is None:
        return None
    return bytes(await obj.arrayBuffer())


async def delete_pdf(env: Any, storage_path: str) -> None:
    """Delete a PDF from R2 (no-op when it does not exist)."""
    await env.DOCS_BUCKET.delete(storage_path)
