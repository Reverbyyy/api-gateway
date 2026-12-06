from __future__ import annotations

import time
from typing import Any, Callable

import jwt
from aiohttp import web

from .config import Config

Handler = Callable[[web.Request], object]

# Typed keys for per-request storage (aiohttp 3.14+). aiohttp 3.13 is the
# newest release available on Python 3.9, so fall back to plain mapping keys.
if hasattr(web, "RequestKey"):
    request_user_key = web.RequestKey("user", dict)
    request_authenticated_at_key = web.RequestKey("authenticated_at", float)
else:  # pragma: no cover - exercised on Python 3.9 with aiohttp 3.13
    request_user_key = "user"
    request_authenticated_at_key = "authenticated_at"

__all__ = ["jwt_middleware", "request_user_key", "request_authenticated_at_key"]


def jwt_middleware(config: Config) -> web.Middleware:
    """Enforce JWT authentication unless the path is exempt.

    Expects ``Authorization: Bearer <token>``. On success the decoded
    payload is stored in ``request["user"]`` so downstream handlers can
    read identity/claims.
    """

    @web.middleware
    async def middleware(request: web.Request, handler: Handler) -> web.StreamResponse:
        path = request.path
        if _is_exempt(path, config.jwt_exempt_paths) or not config.jwt_required:
            return await handler(request)

        authorization = request.headers.get("Authorization", "")
        if not authorization.startswith("Bearer "):
            return web.json_response(
                {"error": "missing or invalid Authorization header"}, status=401
            )

        token = authorization[len("Bearer ") :].strip()
        try:
            payload: dict[str, Any] = jwt.decode(
                token,
                config.jwt_secret,
                algorithms=[config.jwt_algorithm],
                options={"verify_exp": True},
            )
        except jwt.ExpiredSignatureError:
            return web.json_response({"error": "token has expired"}, status=401)
        except jwt.InvalidTokenError:
            return web.json_response({"error": "invalid token"}, status=401)

        request[request_user_key] = payload
        request[request_authenticated_at_key] = time.time()
        return await handler(request)

    return middleware


def _is_exempt(path: str, exempt_paths: list[str]) -> bool:
    for pattern in exempt_paths:
        if path == pattern:
            return True
        if pattern.endswith("/") and path.startswith(pattern):
            return True
    return False
