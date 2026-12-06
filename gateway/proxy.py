from __future__ import annotations

import asyncio
import time
import uuid

from aiohttp import ClientError, ClientSession, ClientTimeout, web

from ._keys import app_health_key, app_metrics_key, app_session_key
from .auth import request_user_key
from .cache import CacheEntry, ResponseCache
from .config import Config, Upstream
from .health import HealthRegistry
from .load_balancer import LeastConnectionsLoadBalancer, LoadBalancer
from .metrics import Metrics
from .throttle import Throttler

# Headers that must never be forwarded to or from an upstream (RFC 7230
# hop-by-hop headers plus a few extras), because aiohttp manages them.
HOP_BY_HOP_HEADERS = frozenset({
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
    "proxy-connection",
    "http2-settings",
    "content-length",
})


def client_headers(
    request: web.Request,
    request_id: str | None = None,
    request_id_header: str = "X-Request-ID",
) -> dict[str, str]:
    """Build the header map forwarded to the upstream server."""
    headers: dict[str, str] = {
        name: value
        for name, value in request.headers.items()
        if name.lower() not in HOP_BY_HOP_HEADERS
    }

    remote = request.remote or ""
    forwarded_for = request.headers.get("X-Forwarded-For")
    headers["X-Forwarded-For"] = f"{forwarded_for}, {remote}" if forwarded_for else remote
    headers["X-Forwarded-Proto"] = request.url.scheme
    headers["X-Forwarded-Host"] = request.host
    headers["Via"] = "1.1 api-gateway"

    if request_id is not None:
        # Replace any client-supplied trace id with the gateway's value.
        target = request_id_header.lower()
        headers = {k: v for k, v in headers.items() if k.lower() != target}
        headers[request_id_header] = request_id
    return headers


class ProxyHandler:
    """Core reverse-proxy logic: throttle, cache, balance, forward, retry."""

    def __init__(
        self,
        app: web.Application,
        config: Config,
        load_balancer: LoadBalancer,
        cache: ResponseCache | None,
        throttler: Throttler | None,
    ) -> None:
        self._app = app
        self._config = config
        self._lb = load_balancer
        self._cache = cache
        self._throttler = throttler
        self._metrics: Metrics = app[app_metrics_key]
        self._health: HealthRegistry = app[app_health_key]

    @property
    def _session(self) -> ClientSession:
        return self._app[app_session_key]

    # -- helpers ---------------------------------------------------------

    def _resolve_request_id(self, request: web.Request) -> str:
        incoming = request.headers.get(self._config.request_id_header)
        if incoming:
            return incoming.strip()[:128] or uuid.uuid4().hex
        return uuid.uuid4().hex

    def _select_upstream(self, exclude: list[str], key: str = "") -> Upstream | None:
        """Pick a healthy upstream, preferring ones not already tried."""
        upstreams = self._config.upstreams
        if not upstreams:
            return None
        candidates = [u for u in upstreams if str(u.url) not in exclude] or list(upstreams)
        if self._health.enabled:
            healthy = [u for u in candidates if self._health.is_available(str(u.url))]
            if not healthy:
                # Every circuit is open: do not hammer failing backends.
                return None
            candidates = healthy
        return self._lb.select(candidates, key)

    def _is_retryable(self, method: str) -> bool:
        allowed = {m.upper() for m in self._config.retry_methods}
        return self._config.retry_attempts > 0 and method.upper() in allowed

    async def _backoff(self, attempt_index: int) -> None:
        delay = max(0.0, self._config.retry_backoff) * (2**attempt_index)
        if delay > 0:
            await asyncio.sleep(delay)

    def _release(self, upstream: Upstream | None) -> None:
        if upstream is not None and isinstance(self._lb, LeastConnectionsLoadBalancer):
            self._lb.release(str(upstream.url))

    def _tag(
        self, response: web.StreamResponse, request_id: str, latency: float
    ) -> web.StreamResponse:
        response.headers[self._config.request_id_header] = request_id
        response.headers["X-Proxy-Latency-MS"] = str(int(latency * 1000))
        return response

    # -- request flow ----------------------------------------------------

    def _client_identity(self, request: web.Request) -> str:
        """Return the identity used for throttling, cache keys, and stickiness.

        A verified JWT subject wins because the client cannot rotate it
        without obtaining a new token. The API-key header is only a fallback
        for deployments without JWT authentication; otherwise a caller could
        dodge its budget by changing a header it controls.
        """
        user = request.get(request_user_key)
        if isinstance(user, dict):
            subject = user.get("sub")
            if isinstance(subject, str) and subject:
                issuer = user.get("iss")
                principal = f"{issuer}:{subject}" if isinstance(issuer, str) and issuer else subject
                return f"jwt:{principal}"

        authorization = request.headers.get("Authorization")
        if authorization:
            return f"authorization:{authorization}"

        api_key = request.headers.get(self._config.throttle_key_header)
        if api_key:
            return f"api-key:{api_key}"

        return f"ip:{request.remote or 'anonymous'}"

    def _rate_limit_headers(self, key: str, retry_after: float = 0.0) -> dict[str, str]:
        """Build standard ``X-RateLimit-*`` headers for the current key."""
        if self._throttler is None:
            return {}
        return {
            "X-RateLimit-Limit": str(self._throttler.capacity),
            "X-RateLimit-Remaining": str(self._throttler.remaining(key)),
            "X-RateLimit-Reset": str(max(0, int(retry_after))),
        }

    async def handle(self, request: web.Request) -> web.StreamResponse:
        start = time.monotonic()
        request_id = self._resolve_request_id(request)
        throttle_headers: dict[str, str] = {}
        identity = self._client_identity(request)

        # --- 1. Throttling (fail fast before auth/upstream work) ---
        if self._throttler is not None and self._config.throttle_enabled:
            key = identity
            allowed, retry_after = self._throttler.allow(key)
            throttle_headers = self._rate_limit_headers(key, retry_after)
            if not allowed:
                self._metrics.observe_request(429, time.monotonic() - start)
                return web.json_response(
                    {"error": "rate limit exceeded", "request_id": request_id},
                    status=429,
                    headers={
                        "Retry-After": str(max(1, int(retry_after) + 1)),
                        self._config.request_id_header: request_id,
                        **throttle_headers,
                    },
                )

        # --- 2. Cache lookup ---
        # Cache isolation uses the same identity as throttling and sticky
        # balancing, so a client cannot change one path without the others.
        cache_key: str | None = None
        if (
            self._cache is not None
            and self._config.cache_enabled
            and request.method in self._config.cacheable_methods
        ):
            cache_key = self._cache.make_key(
                request.method, str(request.url), request.headers, identity
            )
            entry = self._cache.get(cache_key)
            latency = time.monotonic() - start
            if entry is not None:
                self._metrics.record_cache(True)
                self._metrics.observe_request(entry.status, latency)
                response = self._tag(self._cached_response(entry), request_id, latency)
                response.headers.update(throttle_headers)
                return response
            self._metrics.record_cache(False)

        # Buffer the body once so retried requests reuse the same payload.
        body: bytes | None = None
        if request.method not in ("GET", "HEAD"):
            body = await request.read()

        headers = client_headers(request, request_id, self._config.request_id_header)
        # Sticky key for consistent-hash balancing: same identity as above.
        response = await self._forward(
            request, request_id, body, headers, cache_key, start, identity
        )
        response.headers.update(throttle_headers)
        return response

    async def _forward(
        self,
        request: web.Request,
        request_id: str,
        body: bytes | None,
        headers: dict[str, str],
        cache_key: str | None,
        start: float,
        sticky_key: str = "",
    ) -> web.StreamResponse:
        config = self._config
        retryable = self._is_retryable(request.method)
        max_attempts = 1 + (config.retry_attempts if retryable else 0)
        tried: list[str] = []
        last_status = 0
        last_timed_out = False

        for attempt in range(max_attempts):
            if attempt > 0:
                self._metrics.record_retry()
                await self._backoff(attempt - 1)

            upstream = self._select_upstream(exclude=tried, key=sticky_key)
            if upstream is None:
                break
            tried.append(str(upstream.url))
            target_url = str(upstream.url).rstrip("/") + str(request.rel_url)

            try:
                resp = await self._session.request(
                    method=request.method,
                    url=target_url,
                    headers=headers,
                    data=body,
                    timeout=ClientTimeout(total=config.request_timeout),
                    allow_redirects=False,
                )
                resp_body = await resp.read()
            except asyncio.TimeoutError:
                self._health.record_failure(str(upstream.url))
                self._metrics.record_upstream_error()
                last_status, last_timed_out = 504, True
                self._release(upstream)
                continue
            except ClientError:
                self._health.record_failure(str(upstream.url))
                self._metrics.record_upstream_error()
                last_status, last_timed_out = 502, False
                self._release(upstream)
                continue
            except Exception:  # noqa: BLE001 - gateway must never crash on bad upstream
                self._health.record_failure(str(upstream.url))
                self._metrics.record_upstream_error()
                last_status, last_timed_out = 502, False
                self._release(upstream)
                continue

            self._release(upstream)

            # Retry on configured upstream statuses (e.g. 502/503/504).
            if resp.status in config.retry_statuses and attempt < max_attempts - 1:
                self._health.record_failure(str(upstream.url))
                self._metrics.record_upstream_error()
                last_status, last_timed_out = resp.status, False
                continue

            return self._build_response(
                request=request,
                upstream=upstream,
                status=resp.status,
                body=resp_body,
                response_headers={
                    k: v for k, v in resp.headers.items() if k.lower() not in HOP_BY_HOP_HEADERS
                },
                cache_key=cache_key,
                request_id=request_id,
                start=start,
            )

        latency = time.monotonic() - start
        if last_status == 0:
            # Nothing was selected, or every selected upstream was excluded.
            self._metrics.observe_request(503, latency)
            return self._error(503, "no upstream available", request_id, latency)
        status = 504 if last_timed_out else 502
        self._metrics.observe_request(status, latency)
        message = "upstream request timed out" if last_timed_out else "bad gateway"
        return self._error(status, message, request_id, latency)

    def _cache_ttl(self, response_headers: dict) -> float:
        """Freshness lifetime: upstream ``max-age`` capped by configured TTL."""
        default = float(self._config.cache_ttl)
        if not getattr(self._config, "cache_respect_max_age", True):
            return default
        control = ""
        for name, value in response_headers.items():
            if name.lower() == "cache-control":
                control = value
                break
        if not control:
            return default
        for part in control.split(","):
            directive = part.strip().lower()
            if not directive.startswith("max-age="):
                continue
            try:
                max_age = int(directive.split("=", 1)[1].strip().strip('"'))
            except ValueError:
                return default
            if max_age <= 0:
                return default
            return float(min(max_age, default)) if default > 0 else float(max_age)
        return default

    def _build_response(
        self,
        *,
        request: web.Request,
        upstream: Upstream,
        status: int,
        body: bytes,
        response_headers: dict,
        cache_key: str | None,
        request_id: str,
        start: float,
    ) -> web.Response:
        # A 5xx means the upstream is unhealthy even when the status is not
        # retryable; feed it to the circuit breaker instead of closing it.
        if status >= 500:
            self._health.record_failure(str(upstream.url))
            self._metrics.record_upstream_error()
        else:
            self._health.record_success(str(upstream.url))

        has_set_cookie = any(name.lower() == "set-cookie" for name in response_headers)

        # --- Cache store (cacheable GET responses only) ---
        if (
            cache_key is not None
            and self._cache is not None
            and status == 200
            and request.method == "GET"
            and not has_set_cookie
        ):
            cache_control = ""
            for name, value in response_headers.items():
                if name.lower() == "cache-control":
                    cache_control = value
                    break
            if not any(
                directive in cache_control for directive in ("no-store", "private", "no-cache")
            ):
                entry = CacheEntry(
                    status=status,
                    headers=response_headers,
                    body=body,
                    expires_at=time.monotonic() + self._cache_ttl(response_headers),
                )
                self._cache.set(cache_key, entry)

        latency = time.monotonic() - start
        self._metrics.observe_request(status, latency)

        response = web.Response(status=status, body=body, headers=response_headers)
        response.headers["X-Cache"] = "MISS"
        response.headers["X-Upstream"] = str(upstream.url)
        return self._tag(response, request_id, latency)

    def _error(self, status: int, message: str, request_id: str, latency: float) -> web.Response:
        response = web.json_response({"error": message, "request_id": request_id}, status=status)
        return self._tag(response, request_id, latency)

    def _cached_response(self, entry: CacheEntry) -> web.Response:
        headers = {k: v for k, v in entry.headers.items() if k.lower() not in HOP_BY_HOP_HEADERS}
        response = web.Response(status=entry.status, body=entry.body, headers=headers)
        response.headers["X-Cache"] = "HIT"
        response.headers["X-Upstream"] = "cache"
        return response
