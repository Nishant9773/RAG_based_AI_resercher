"""Request authentication: bearer JWT verified against an OIDC JWKS endpoint.

The provider is any OIDC issuer (Supabase Auth, Auth0, ...); only
``AUTH_JWKS_URL`` and ``AUTH_JWT_AUDIENCE`` are configured as Worker vars. The
key set is fetched with ``workers.fetch`` because Pyodide has no blocking HTTP
client and cached in module scope (Workers isolates are short-lived).
"""

import uuid
from typing import Any

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings

bearer_scheme = HTTPBearer(auto_error=False)

_JWKS_CACHE: dict[str, jwt.PyJWKSet] = {}


async def _load_jwks(jwks_url: str) -> jwt.PyJWKSet:
    cached = _JWKS_CACHE.get(jwks_url)
    if cached is not None:
        return cached

    from workers import fetch

    response = await fetch(jwks_url, headers={"accept": "application/json"})
    if response.status != 200:
        raise ValueError(f"JWKS endpoint returned {response.status}")
    payload: Any = await response.json()
    to_py = getattr(payload, "to_py", None)
    if callable(to_py):
        payload = to_py(depth=-1)
    key_set = jwt.PyJWKSet.from_dict(payload)
    _JWKS_CACHE[jwks_url] = key_set
    return key_set


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> uuid.UUID:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication token",
        )

    env = request.scope["env"]
    settings = get_settings(env)
    if not settings.auth_jwks_url:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="AUTH_JWKS_URL is not configured",
        )

    token = credentials.credentials

    try:
        header = jwt.get_unverified_header(token)
        key_set = await _load_jwks(settings.auth_jwks_url)
        kid = header.get("kid")
        signing_key = next(
            (key for key in key_set.keys if kid and key.key_id == kid),
            key_set.keys[0],
        )
        payload = jwt.decode(
            token,
            signing_key.key,
            algorithms=["ES256", "RS256"],
            audience=settings.auth_jwt_audience or None,
        )
        sub = payload.get("sub")
        if not sub:
            raise ValueError("Missing subject claim")
        return uuid.UUID(str(sub))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
        ) from exc
