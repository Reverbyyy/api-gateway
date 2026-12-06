from __future__ import annotations

import asyncio
import logging
from typing import Optional

from aiohttp import ClientError, ClientSession, ClientTimeout, web

from ._keys import (
    app_cache_key,
    app_config_key,
    app_health_key,
    app_lb_key,
    app_metrics_key,
    app_session_key,
    app_throttler_key,
)
from .access_log import access_log_middleware
from .auth import jwt_middleware
from .cache import ResponseCache
from .config import Config
from .health import HealthRegistry
from .load_balancer import build_load_balancer
from .metrics import Metrics
from .proxy import ProxyHandler
from .throttle import Throttler

log = logging.getLogger("api-gateway")


async def _lifecycle_ctx(app: web.Application):
    """Own the shared client session and the optional health-probe task."""
    session = ClientSession()
    app[app_session_key] = session
    probe_task: Optional[asyncio.Task] = None
    if app[app_config_key].health_check_enabled:
        probe_task = asyncio.create_task(_health_probe_loop(app))
    try:
        yield
    finally:
        if probe_task is not None:
            probe_task.cancel()
            try:
                await probe_task
            except asyncio.CancelledError:
                pass
        await session.close()


async def _health_probe_loop(app: web.Application) -> None:
    """Poll each upstream's health path and update active health."""
    config: Config = app[app_config_key]
    health: HealthRegistry = app[app_health_key]
    session: ClientSession = app[app_session_key]
    timeout = ClientTimeout(total=config.health_check_timeout)
    while True:
        for upstream in config.upstreams:
            url = str(upstream.url).rstrip("/") + config.health_check_path
            try:
                async with session.get(url, timeout=timeout) as resp:
                    healthy = resp.status < 500
            except (ClientError, asyncio.TimeoutError):
                healthy = False
            health.set_active(str(upstream.url), healthy)
        await asyncio.sleep(config.health_check_interval)


async def _health(_request: web.Request):
    return web.json_response({"status": "ok"})


async def _ready(request: web.Request):
    """Readiness: 200 only when at least one upstream can take traffic."""
    config: Config = request.app[app_config_key]
    health: HealthRegistry = request.app[app_health_key]
    upstreams = [str(u.url) for u in config.upstreams]
    available = [url for url in upstreams if health.is_available(url)]
    healthy = bool(available)
    body = {
        "status": "ready" if healthy else "unavailable",
        "upstreams_total": len(upstreams),
        "upstreams_available": len(available),
    }
    return web.json_response(body, status=200 if healthy else 503)


async def _metrics_handler(request: web.Request) -> web.Response:
    metrics: Metrics = request.app[app_metrics_key]
    return web.Response(
        text=metrics.render_prometheus(),
        content_type="text/plain",
        charset="utf-8",
    )


def _admin_denied(request: web.Request, config: Config) -> Optional[web.Response]:
    """Return a 403 response if the admin token is required but wrong."""
    if not config.admin_token:
        return None
    if request.headers.get("X-Admin-Token", "") != config.admin_token:
        return web.json_response({"error": "forbidden"}, status=403)
    return None


def build_app(config: Optional[Config] = None) -> web.Application:
    """Create and wire the aiohttp application."""
    config = config or Config()

    throttler: Optional[Throttler] = None
    if config.throttle_enabled:
        throttler = Throttler(
            requests=config.throttle_requests, window=config.throttle_window
        )

    cache: Optional[ResponseCache] = None
    if config.cache_enabled:
        cache = ResponseCache(ttl=config.cache_ttl, max_size=config.cache_max_size)

    metrics = Metrics()
    health = HealthRegistry(
        [str(u.url) for u in config.upstreams],
        threshold=config.circuit_breaker_threshold,
        cooldown=config.circuit_breaker_cooldown,
        enabled=config.circuit_breaker_enabled,
    )

    middlewares: list = []
    if config.access_log_enabled:
        middlewares.append(access_log_middleware(config))
    middlewares.append(jwt_middleware(config))
    app = web.Application(middlewares=middlewares)
    app[app_config_key] = config
    app[app_throttler_key] = throttler
    app[app_cache_key] = cache
    app[app_lb_key] = build_load_balancer(config.lb_strategy)
    app[app_metrics_key] = metrics
    app[app_health_key] = health

    app.cleanup_ctx.append(_lifecycle_ctx)

    proxy = ProxyHandler(
        app=app,
        config=config,
        load_balancer=app[app_lb_key],
        cache=cache,
        throttler=throttler,
    )

    # Health/readiness are exempt from auth via jwt_middleware's exempt list.
    app.router.add_get("/health", _health)
    app.router.add_get("/ready", _ready)
    if config.metrics_enabled:
        app.router.add_get("/metrics", _metrics_handler)
    if config.admin_enabled:
        _register_admin(app, config)

    # Catch-all reverse proxy route. Registered last so static routes win.
    app.router.add_route("*", "/{tail:.*}", proxy.handle)
    return app


def _register_admin(app: web.Application, config: Config) -> None:
    """Register cache / upstream admin routes behind the admin guard."""

    async def cache_stats(request: web.Request) -> web.Response:
        denied = _admin_denied(request, config)
        if denied is not None:
            return denied
        cache: Optional[ResponseCache] = request.app[app_cache_key]
        if cache is None:
            return web.json_response({"enabled": False})
        return web.json_response({"enabled": True, **cache.stats()})

    async def cache_flush(request: web.Request) -> web.Response:
        denied = _admin_denied(request, config)
        if denied is not None:
            return denied
        cache: Optional[ResponseCache] = request.app[app_cache_key]
        if cache is not None:
            cache.clear()
        return web.json_response({"flushed": True})

    async def upstream_health(request: web.Request) -> web.Response:
        denied = _admin_denied(request, config)
        if denied is not None:
            return denied
        registry: HealthRegistry = request.app[app_health_key]
        return web.json_response(
            {
                "enabled": registry.enabled,
                "upstreams": registry.snapshot(),
                "strategy": config.lb_strategy,
            }
        )

    app.router.add_get("/admin/cache", cache_stats)
    app.router.add_post("/admin/cache/flush", cache_flush)
    app.router.add_get("/admin/upstreams", upstream_health)
