from __future__ import annotations

import jwt
from aiohttp import web
from aiohttp.test_utils import TestServer

from gateway.app import build_app
from gateway.config import Config, Upstream

TOKEN = jwt.encode(
    {"sub": "test-user"}, "test-secret-that-is-long-enough-for-hs256-signing", algorithm="HS256"
)


async def _auth_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {TOKEN}"}


async def _upstream_handler(request: web.Request):
    return web.json_response(
        {"method": request.method, "path": str(request.rel_url)}
    )


async def test_proxy_forwards_request_and_marks_cache_miss(aiohttp_client):
    upstream = TestServer(web.Application())
    upstream.app.router.add_get("/{tail:.*}", _upstream_handler)
    await upstream.start_server()
    try:
        config = Config(
            jwt_secret="test-secret-that-is-long-enough-for-hs256-signing",
            upstreams=[Upstream(url=upstream.make_url("/"))],
            cache_enabled=True,
            cache_ttl=60,
        )
        client = await aiohttp_client(build_app(config))

        # First request: forwarded to upstream, marked as a cache MISS.
        resp = await client.get("/foo/bar", params={"q": "1"}, headers=await _auth_headers())
        assert resp.status == 200
        assert resp.headers.get("X-Cache") == "MISS"
        data = await resp.json()
        assert data["method"] == "GET"
        assert "/foo/bar" in data["path"]

        # Second identical request: served from cache, marked as a cache HIT.
        resp2 = await client.get("/foo/bar", params={"q": "1"}, headers=await _auth_headers())
        assert resp2.status == 200
        assert resp2.headers.get("X-Cache") == "HIT"
        assert await resp2.json() == data
    finally:
        await upstream.close()


async def test_bad_gateway_when_upstream_unreachable(aiohttp_client):
    config = Config(
        jwt_secret="test-secret-that-is-long-enough-for-hs256-signing",
        upstreams=[Upstream(url="http://127.0.0.1:1")],
        request_timeout=3,
    )
    client = await aiohttp_client(build_app(config))
    resp = await client.get("/anything", headers=await _auth_headers())
    assert resp.status == 502


async def test_request_id_is_echoed_and_forwarded(aiohttp_client):
    async def echo_id(request: web.Request):
        return web.json_response({"received": request.headers.get("X-Request-ID")})

    upstream = TestServer(web.Application())
    upstream.app.router.add_get("/{tail:.*}", echo_id)
    await upstream.start_server()
    try:
        config = Config(
            jwt_secret="test-secret-that-is-long-enough-for-hs256-signing",
            upstreams=[Upstream(url=upstream.make_url("/"))],
            cache_enabled=False,
        )
        client = await aiohttp_client(build_app(config))
        resp = await client.get(
            "/trace", headers={**await _auth_headers(), "X-Request-ID": "trace-abc"}
        )
        assert resp.headers.get("X-Request-ID") == "trace-abc"
        assert (await resp.json())["received"] == "trace-abc"
    finally:
        await upstream.close()


async def test_generated_request_id_when_absent(aiohttp_client):
    upstream = TestServer(web.Application())
    upstream.app.router.add_get("/{tail:.*}", _upstream_handler)
    await upstream.start_server()
    try:
        config = Config(
            jwt_secret="test-secret-that-is-long-enough-for-hs256-signing",
            upstreams=[Upstream(url=upstream.make_url("/"))],
            cache_enabled=False,
        )
        client = await aiohttp_client(build_app(config))
        resp = await client.get("/x", headers=await _auth_headers())
        assert resp.headers.get("X-Request-ID")
    finally:
        await upstream.close()


async def test_metrics_endpoint_exposes_prometheus_text(aiohttp_client):
    upstream = TestServer(web.Application())
    upstream.app.router.add_get("/{tail:.*}", _upstream_handler)
    await upstream.start_server()
    try:
        config = Config(
            jwt_secret="test-secret-that-is-long-enough-for-hs256-signing",
            upstreams=[Upstream(url=upstream.make_url("/"))],
            cache_enabled=False,
            throttle_enabled=False,
        )
        client = await aiohttp_client(build_app(config))
        await client.get("/hit", headers=await _auth_headers())

        # Metrics are exempt from JWT auth.
        resp = await client.get("/metrics")
        assert resp.status == 200
        text = await resp.text()
        assert "gateway_requests_total" in text
        assert "gateway_request_duration_seconds_count" in text
    finally:
        await upstream.close()


async def test_admin_cache_stats_and_flush(aiohttp_client):
    upstream = TestServer(web.Application())
    upstream.app.router.add_get("/{tail:.*}", _upstream_handler)
    await upstream.start_server()
    try:
        config = Config(
            jwt_secret="test-secret-that-is-long-enough-for-hs256-signing",
            upstreams=[Upstream(url=upstream.make_url("/"))],
            cache_enabled=True,
            cache_ttl=60,
            throttle_enabled=False,
        )
        client = await aiohttp_client(build_app(config))
        await client.get("/cached", headers=await _auth_headers())

        stats = await (await client.get("/admin/cache")).json()
        assert stats["enabled"] is True
        assert stats["size"] == 1

        flush = await client.post("/admin/cache/flush")
        assert (await flush.json())["flushed"] is True
        stats2 = await (await client.get("/admin/cache")).json()
        assert stats2["size"] == 0
    finally:
        await upstream.close()


async def test_retry_recovers_on_secondary_upstream(aiohttp_client):
    async def always_503(_request: web.Request):
        return web.json_response({"error": "down"}, status=503)

    primary = TestServer(web.Application())
    primary.app.router.add_get("/{tail:.*}", always_503)
    await primary.start_server()
    secondary = TestServer(web.Application())
    secondary.app.router.add_get("/{tail:.*}", _upstream_handler)
    await secondary.start_server()
    try:
        config = Config(
            jwt_secret="test-secret-that-is-long-enough-for-hs256-signing",
            upstreams=[
                Upstream(url=primary.make_url("/")),
                Upstream(url=secondary.make_url("/")),
            ],
            cache_enabled=False,
            throttle_enabled=False,
            lb_strategy="round_robin",
            retry_attempts=1,
            retry_backoff=0.0,
            retry_statuses=(503,),
            retry_methods=("GET",),
        )
        client = await aiohttp_client(build_app(config))
        resp = await client.get("/retry", headers=await _auth_headers())
        assert resp.status == 200
        assert (await resp.json())["method"] == "GET"
    finally:
        await primary.close()
        await secondary.close()


async def test_request_id_is_forwarded_and_echoed(aiohttp_client):
    async def echo(request: web.Request):
        return web.json_response({"rid": request.headers.get("X-Request-ID")})

    upstream = TestServer(web.Application())
    upstream.app.router.add_get("/{tail:.*}", echo)
    await upstream.start_server()
    try:
        config = Config(
            jwt_secret="test-secret-that-is-long-enough-for-hs256-signing",
            upstreams=[Upstream(url=upstream.make_url("/"))],
            cache_enabled=False,
        )
        client = await aiohttp_client(build_app(config))
        headers = {**await _auth_headers(), "X-Request-ID": "trace-123"}
        resp = await client.get("/x", headers=headers)
        assert resp.status == 200
        assert resp.headers["X-Request-ID"] == "trace-123"
        assert (await resp.json())["rid"] == "trace-123"
    finally:
        await upstream.close()


async def test_request_id_generated_when_absent(aiohttp_client):
    upstream = TestServer(web.Application())
    upstream.app.router.add_get("/{tail:.*}", _upstream_handler)
    await upstream.start_server()
    try:
        config = Config(
            jwt_secret="test-secret-that-is-long-enough-for-hs256-signing",
            upstreams=[Upstream(url=upstream.make_url("/"))],
            cache_enabled=False,
        )
        client = await aiohttp_client(build_app(config))
        resp = await client.get("/x", headers=await _auth_headers())
        assert resp.status == 200
        assert resp.headers.get("X-Request-ID")
    finally:
        await upstream.close()


async def test_metrics_endpoint_exposes_counters(aiohttp_client):
    upstream = TestServer(web.Application())
    upstream.app.router.add_get("/{tail:.*}", _upstream_handler)
    await upstream.start_server()
    try:
        config = Config(
            jwt_secret="test-secret-that-is-long-enough-for-hs256-signing",
            upstreams=[Upstream(url=upstream.make_url("/"))],
            cache_enabled=False,
        )
        client = await aiohttp_client(build_app(config))
        await client.get("/ping", headers=await _auth_headers())

        # /metrics is exempt from JWT; fetch without auth.
        resp = await client.get("/metrics")
        assert resp.status == 200
        text = await resp.text()
        assert "gateway_requests_total" in text
        assert "gateway_request_duration_seconds_count" in text
    finally:
        await upstream.close()


async def test_admin_cache_stats_and_flush(aiohttp_client):
    upstream = TestServer(web.Application())
    upstream.app.router.add_get("/{tail:.*}", _upstream_handler)
    await upstream.start_server()
    try:
        config = Config(
            jwt_secret="test-secret-that-is-long-enough-for-hs256-signing",
            upstreams=[Upstream(url=upstream.make_url("/"))],
            cache_enabled=True,
            cache_ttl=60,
        )
        client = await aiohttp_client(build_app(config))
        await client.get("/cached", headers=await _auth_headers())

        stats = await client.get("/admin/cache")
        assert stats.status == 200
        body = await stats.json()
        assert body["enabled"] is True
        assert body["size"] >= 1

        flush = await client.post("/admin/cache/flush")
        assert flush.status == 200
        assert (await flush.json())["flushed"] is True

        after = await client.get("/admin/cache")
        assert (await after.json())["size"] == 0
    finally:
        await upstream.close()


async def test_retries_retryable_status_on_another_upstream(aiohttp_client):
    async def failing(_request: web.Request):
        return web.json_response({"error": "down"}, status=503)

    async def healthy(_request: web.Request):
        return web.json_response({"ok": True})

    first = TestServer(web.Application())
    first.app.router.add_get("/{tail:.*}", failing)
    await first.start_server()
    second = TestServer(web.Application())
    second.app.router.add_get("/{tail:.*}", healthy)
    await second.start_server()
    try:
        config = Config(
            jwt_secret="test-secret-that-is-long-enough-for-hs256-signing",
            upstreams=[Upstream(url=first.make_url("/")), Upstream(url=second.make_url("/"))],
            cache_enabled=False,
            retry_attempts=1,
            retry_backoff=0.0,
            retry_statuses=(503,),
        )
        client = await aiohttp_client(build_app(config))
        resp = await client.get("/x", headers=await _auth_headers())
        assert resp.status == 200
        assert (await resp.json())["ok"] is True
    finally:
        await first.close()
        await second.close()
