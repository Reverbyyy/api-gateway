from __future__ import annotations

import jwt
from aiohttp import web

from gateway.auth import jwt_middleware, request_user_key
from gateway.config import Config


async def _handler(request: web.Request):
    try:
        user = request[request_user_key]
    except KeyError:
        user = None
    return web.json_response({"ok": True, "user": user})


def _make_app(config: Config) -> web.Application:
    app = web.Application(middlewares=[jwt_middleware(config)])
    app.router.add_get("/{tail:.*}", _handler)
    return app


async def test_exempt_path_skips_auth(aiohttp_client):
    config = Config(
        jwt_secret="test-secret-that-is-long-enough-for-hs256-signing", jwt_exempt_paths=["/health"]
    )
    client = await aiohttp_client(_make_app(config))
    resp = await client.get("/health")
    assert resp.status == 200


async def test_missing_token_is_rejected(aiohttp_client):
    config = Config(jwt_secret="test-secret-that-is-long-enough-for-hs256-signing")
    client = await aiohttp_client(_make_app(config))
    resp = await client.get("/api/resource")
    assert resp.status == 401
    body = await resp.json()
    assert body["error"] == "missing or invalid Authorization header"


async def test_bad_token_is_rejected(aiohttp_client):
    config = Config(jwt_secret="test-secret-that-is-long-enough-for-hs256-signing")
    client = await aiohttp_client(_make_app(config))
    resp = await client.get("/api/resource", headers={"Authorization": "Bearer not-a-real-token"})
    assert resp.status == 401


async def test_valid_token_passes(aiohttp_client):
    config = Config(jwt_secret="test-secret-that-is-long-enough-for-hs256-signing")
    token = jwt.encode(
        {"sub": "user-1", "role": "admin"},
        "test-secret-that-is-long-enough-for-hs256-signing",
        algorithm="HS256",
    )
    client = await aiohttp_client(_make_app(config))
    resp = await client.get("/api/resource", headers={"Authorization": f"Bearer {token}"})
    assert resp.status == 200
    body = await resp.json()
    assert body["user"]["sub"] == "user-1"
