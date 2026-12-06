from __future__ import annotations

from aiohttp import web, ClientSession

from .cache import ResponseCache
from .config import Config
from .health import HealthRegistry
from .load_balancer import LoadBalancer
from .metrics import Metrics
from .throttle import Throttler

# Typed keys for application state (aiohttp 3.14+ recommendation).
app_config_key = web.AppKey("config", Config)
app_throttler_key = web.AppKey("throttler", Throttler)
app_cache_key = web.AppKey("cache", ResponseCache)
app_lb_key = web.AppKey("load_balancer", LoadBalancer)
app_session_key = web.AppKey("client_session", ClientSession)
app_metrics_key = web.AppKey("metrics", Metrics)
app_health_key = web.AppKey("health", HealthRegistry)
