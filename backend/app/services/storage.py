import httpx

from app.core.config import settings


def _headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {settings.SUPABASE_SERVICE_KEY}",
        "apikey": settings.SUPABASE_SERVICE_KEY,
    }


async def upload_pdf(storage_path: str, content: bytes) -> None:
    url = f"{settings.SUPABASE_URL}/storage/v1/object/{settings.SUPABASE_STORAGE_BUCKET}/{storage_path}"
    headers = {**_headers(), "Content-Type": "application/pdf", "x-upsert": "true"}
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(url, headers=headers, content=content)
        resp.raise_for_status()


async def create_signed_url(storage_path: str, expires_in: int = 3600) -> str:
    url = f"{settings.SUPABASE_URL}/storage/v1/object/sign/{settings.SUPABASE_STORAGE_BUCKET}/{storage_path}"
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(url, headers=_headers(), json={"expiresIn": expires_in})
        resp.raise_for_status()
        data = resp.json()
        signed_path = data["signedURL"]
        if signed_path.startswith("http"):
            return signed_path
        return f"{settings.SUPABASE_URL}/storage/v1{signed_path}"


async def delete_pdf(storage_path: str) -> None:
    url = f"{settings.SUPABASE_URL}/storage/v1/object/{settings.SUPABASE_STORAGE_BUCKET}"
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.request("DELETE", url, headers=_headers(), json={"prefixes": [storage_path]})
        resp.raise_for_status()
