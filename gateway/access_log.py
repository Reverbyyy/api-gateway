from __future__ import annotations

import logging
import time
from typing import Callable

from aiohttp import web

from .config import Config

Handler = Callable[[web.Request], object]

log = logging.getLogger("api-gateway.access")


def access_log_middleware(config: Config) -> web.Middleware:
    """Log one line per request with method, path, status and latency.

    Registered outermost so it observes the final status, including auth
    rejections and handler-level 5xx responses.
    """

    @web.middleware
    async def middleware(request: web.Request, handler: Handler) -> web.StreamResponse:
        start = time.monotonic()
        request_id = request.headers.get(config.request_id_header, "-")
        status = 500
        try:
            response = await handler(request)
        except web.HTTPException as exc:
            # Normal aiohttp error responses (404, 405, 401 …) are still logged.
            status = exc.status
            raise
        else:
            status = response.status
            return response
        finally:
            latency_ms = (time.monotonic() - start) * 1000.0
            log.info(
                "%s %s %s %s %.1fms rid=%s",
                request.method,
                request.path,
                status,
                request.remote or "-",
                latency_ms,
                request_id,
            )

    return middleware
