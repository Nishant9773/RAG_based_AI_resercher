"""FastAPI app served by the Cloudflare Worker.

The app runs behind Workers Static Assets (``run_worker_first = true``): every
``/api/*`` request hits this app and everything else is proxied to the built
Next.js static export through the ``ASSETS`` binding.
"""

import logging
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.routes import chat, compare, conversations, documents
from app.core.config import DEFAULT_ALLOWED_ORIGINS, get_settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("ai_research_assistant")

app = FastAPI(
    title="AI Research Assistant API",
    version="0.1.0",
)


class WorkerCORSMiddleware:
    """Minimal pure-ASGI CORS.

    Implemented directly on the ASGI interface (instead of a middleware that
    buffers response bodies) so Server-Sent Events from ``/api/chat`` keep
    streaming.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", [])
        }
        origin = headers.get("origin")
        env = scope.get("env")
        try:
            allowed_origins = get_settings(env).allowed_origins if env else DEFAULT_ALLOWED_ORIGINS
        except Exception:  # pragma: no cover - defensive
            allowed_origins = DEFAULT_ALLOWED_ORIGINS

        allow_origin: str | None = None
        if origin:
            if "*" in allowed_origins or origin in allowed_origins:
                allow_origin = origin

        cors_headers: list[tuple[bytes, bytes]] = [
            (b"vary", b"Origin"),
            (b"access-control-allow-credentials", b"true"),
        ]
        if allow_origin:
            cors_headers.append((b"access-control-allow-origin", allow_origin.encode("latin-1")))

        if scope["method"] == "OPTIONS" and "access-control-request-method" in headers:
            preflight = [
                *cors_headers,
                (b"access-control-allow-methods", headers.get("access-control-request-method", "*").encode("latin-1")),
                (b"access-control-allow-headers", headers.get("access-control-request-headers", "*").encode("latin-1")),
                (b"access-control-max-age", b"86400"),
            ]
            await send(
                {"type": "http.response.start", "status": 204, "headers": preflight}
            )
            await send({"type": "http.response.body", "body": b"", "more_body": False})
            return

        async def send_with_cors(message: Message) -> None:
            if message["type"] == "http.response.start":
                message = dict(message)
                message["headers"] = list(message.get("headers", [])) + cors_headers
            await send(message)

        await self.app(scope, receive, send_with_cors)


app.add_middleware(WorkerCORSMiddleware)

app.include_router(documents.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(compare.router, prefix="/api")
app.include_router(conversations.router, prefix="/api")


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/{full_path:path}", include_in_schema=False)
async def serve_assets(full_path: str, request: Request) -> Response:
    """Proxy non-API requests to the ``ASSETS`` binding (Next.js static export)."""
    env: Any = request.scope.get("env")
    assets = getattr(env, "ASSETS", None) if env is not None else None
    if assets is None:
        raise HTTPException(status_code=404, detail="Not found")

    path = full_path
    # Mirror Next.js ``trailingSlash: true`` so asset URLs resolve to
    # ``<route>/index.html`` instead of a redirect.
    if path and not path.endswith("/") and "." not in path.rsplit("/", 1)[-1]:
        path = f"{path}/"

    asset_response = await assets.fetch(f"https://assets.local/{path}")
    body = bytes(await asset_response.arrayBuffer())

    headers: dict[str, str] = {}
    for name in ("content-type", "cache-control", "etag"):
        value = asset_response.headers.get(name)
        if value:
            headers[name] = value

    location = asset_response.headers.get("location")
    if location:
        headers["location"] = location.replace("https://assets.local", "")

    return Response(content=body, status_code=asset_response.status, headers=headers)
