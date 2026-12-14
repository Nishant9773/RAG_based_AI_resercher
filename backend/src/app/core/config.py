"""Per-request settings resolved from the Cloudflare Worker ``env``.

There is no module-level settings singleton and no ``.env`` parsing: in a Worker
the values come from ``request.scope["env"]`` (``[vars]`` and secrets declared in
``wrangler.toml``).
"""

from dataclasses import dataclass
from typing import Any

DEFAULT_ALLOWED_ORIGINS: tuple[str, ...] = ("http://localhost:3000",)


def _text(env: Any, key: str, default: str = "") -> str:
    value = getattr(env, key, None)
    return default if value is None else str(value)


def _integer(env: Any, key: str, default: int) -> int:
    value = getattr(env, key, None)
    if value is None:
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True, slots=True)
class Settings:
    gemini_api_key: str
    auth_jwks_url: str
    auth_jwt_audience: str
    allowed_origins: tuple[str, ...]
    max_file_size_mb: int
    max_pdf_pages: int
    max_docs_per_chat: int

    @property
    def allowed_origins_list(self) -> list[str]:
        return list(self.allowed_origins)


def get_settings(env: Any) -> Settings:
    """Build :class:`Settings` from Worker vars and secrets."""
    raw_origins = _text(env, "ALLOWED_ORIGINS", ",".join(DEFAULT_ALLOWED_ORIGINS))
    origins = tuple(origin.strip() for origin in raw_origins.split(",") if origin.strip())
    return Settings(
        gemini_api_key=_text(env, "GEMINI_API_KEY"),
        auth_jwks_url=_text(env, "AUTH_JWKS_URL"),
        auth_jwt_audience=_text(env, "AUTH_JWT_AUDIENCE", "authenticated"),
        allowed_origins=origins or DEFAULT_ALLOWED_ORIGINS,
        max_file_size_mb=_integer(env, "MAX_FILE_SIZE_MB", 20),
        max_pdf_pages=_integer(env, "MAX_PDF_PAGES", 150),
        max_docs_per_chat=_integer(env, "MAX_DOCS_PER_CHAT", 10),
    )
