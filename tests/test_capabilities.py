from __future__ import annotations

from contextlib import asynccontextmanager

import jwt
import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from gateway.app import build_app
from gateway.config import Config, Upstream

pytestmark = pytest.mark.capability

_SECRET = "test-secret-that-is-long-enough-for-hs256-signing"


def _token(sub: str) -> str:
    return jwt.encode({"sub": sub}, _SECRET, algorithm="HS256")


def _auth(sub: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(sub)}"}


@asynccontextmanager
async def _upstream(handler):
    server = TestServer(web.Application())
    server.app.router.add_route("*", "/{tail:.*}", handler)
    await server.start_server()
    try:
        yield server
    finally:
        await server.close()


def _config(upstream: TestServer, **overrides) -> Config:
    values = {
        "jwt_secret": _SECRET,
        "upstreams": [Upstream(url=upstream.make_url("/"))],
        "cache_enabled": False,
        "throttle_enabled": False,
    }
    values.update(overrides)
    return Config(**values)


async def test_auth_boundary_protects_proxy_but_not_probes(aiohttp_client):
    async def origin(_request):
        return web.json_response({"ok": True})

    async with _upstream(origin) as upstream:
        config = _config(
            upstream,
            jwt_exempt_paths=["/health", "/ready", "/metrics"],
        )
        client = await aiohttp_client(build_app(config))

        assert (await client.get("/health")).status == 200
        assert (await client.get("/ready")).status == 200
        assert (await client.get("/metrics")).status == 200

        assert (await client.get("/api/orders")).status == 401
        bad = await client.get("/api/orders", headers={"Authorization": "Bearer nope"})
        assert bad.status == 401
        assert (await client.get("/api/orders", headers=_auth("alice"))).status == 200


async def test_cache_is_isolated_by_client_identity_header(aiohttp_client):
    served = {"count": 0}

    async def origin(request):
        served["count"] += 1
        return web.json_response({
            "served": served["count"],
            "client": request.headers.get("X-API-Key"),
        })

    async with _upstream(origin) as upstream:
        config = _config(
            upstream,
            jwt_required=False,
            cache_enabled=True,
            cache_ttl=60,
            throttle_key_header="X-API-Key",
        )
        client = await aiohttp_client(build_app(config))

        first = await client.get("/me", headers={"X-API-Key": "key-a"})
        assert first.status == 200
        assert first.headers["X-Cache"] == "MISS"
        assert await first.json() == {"served": 1, "client": "key-a"}

        repeat = await client.get("/me", headers={"X-API-Key": "key-a"})
        assert repeat.headers["X-Cache"] == "HIT"
        assert await repeat.json() == {"served": 1, "client": "key-a"}

        other = await client.get("/me", headers={"X-API-Key": "key-b"})
        assert other.status == 200
        assert other.headers["X-Cache"] == "MISS"
        assert await other.json() == {"served": 2, "client": "key-b"}


async def test_throttle_rejects_over_budget_and_isolates_keys(aiohttp_client):
    async def origin(_request):
        return web.json_response({"ok": True})

    async with _upstream(origin) as upstream:
        config = _config(
            upstream,
            throttle_enabled=True,
            throttle_requests=2,
            throttle_window=60.0,
        )
        client = await aiohttp_client(build_app(config))

        headers_a = {**_auth("alice"), "X-API-Key": "key-a"}
        first = await client.get("/api/orders", headers=headers_a)
        second = await client.get("/api/orders", headers=headers_a)
        third = await client.get("/api/orders", headers=headers_a)

        assert first.status == 200
        assert second.status == 200
        assert third.status == 429
        assert third.headers["X-RateLimit-Remaining"] == "0"
        assert int(third.headers["Retry-After"]) >= 1

        other = await client.get(
            "/api/orders",
            headers={**_auth("bob"), "X-API-Key": "key-b"},
        )
        assert other.status == 200
        assert other.headers["X-RateLimit-Remaining"] == "1"


async def test_throttle_identity_binds_to_verified_jwt(aiohttp_client):
    async def origin(_request):
        return web.json_response({"ok": True})

    async with _upstream(origin) as upstream:
        config = _config(
            upstream,
            throttle_enabled=True,
            throttle_requests=2,
            throttle_window=60.0,
        )
        client = await aiohttp_client(build_app(config))

        alice = {**_auth("alice"), "X-API-Key": "key-a"}
        assert (await client.get("/api/orders", headers=alice)).status == 200
        assert (await client.get("/api/orders", headers=alice)).status == 200

        # Rotating a client-controlled header must not reset the budget.
        rotated = await client.get(
            "/api/orders",
            headers={**_auth("alice"), "X-API-Key": "rotated"},
        )
        assert rotated.status == 429

        # Two principals sharing an API-key header still get separate budgets.
        bob = await client.get(
            "/api/orders",
            headers={**_auth("bob"), "X-API-Key": "key-a"},
        )
        assert bob.status == 200
        assert bob.headers["X-RateLimit-Remaining"] == "1"


async def test_admin_token_guards_routes_without_jwt(aiohttp_client):
    async def origin(_request):
        return web.json_response({"ok": True})

    async with _upstream(origin) as upstream:
        config = _config(
            upstream,
            admin_token="admin-secret",
            cache_enabled=True,
            jwt_exempt_paths=["/health", "/ready", "/metrics", "/admin/"],
        )
        client = await aiohttp_client(build_app(config))

        assert (await client.get("/admin/cache")).status == 403
        wrong = await client.get("/admin/cache", headers={"X-Admin-Token": "wrong"})
        assert wrong.status == 403
        jwt_only = await client.get("/admin/cache", headers=_auth("alice"))
        assert jwt_only.status == 403

        authorized = await client.get(
            "/admin/cache",
            headers={"X-Admin-Token": "admin-secret"},
        )
        assert authorized.status == 200
        assert (await authorized.json())["enabled"] is True
