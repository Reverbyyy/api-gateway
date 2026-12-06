from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import List


def _env_list(name: str, default: List[str]) -> List[str]:
    """Parse a comma-separated environment variable into a list of strings."""
    raw = os.getenv(name)
    if not raw:
        return list(default)
    return [item.strip() for item in raw.split(",") if item.strip()]


@dataclass(frozen=True)
class Upstream:
    """A single backend server behind the gateway."""

    url: str
    weight: int = 1


@dataclass(frozen=True)
class Config:
    """Runtime configuration for the API gateway.

    Every field can be overridden through environment variables (see
    :meth:`from_env`) which makes the gateway friendly to 12-factor /
    container deployments.
    """

    host: str = "0.0.0.0"
    port: int = 8080
    upstreams: List[Upstream] = field(
        default_factory=lambda: [Upstream("http://127.0.0.1:9001")]
    )
    lb_strategy: str = "round_robin"  # round_robin | random | least_connections | weighted_round_robin | consistent_hash
    jwt_secret: str = field(
        default_factory=lambda: os.getenv("JWT_SECRET", "change-me-in-production")
    )
    jwt_algorithm: str = "HS256"
    jwt_required: bool = True
    jwt_exempt_paths: List[str] = field(
        default_factory=lambda: _env_list(
            "JWT_EXEMPT_PATHS", ["/health", "/ready", "/docs", "/metrics", "/admin/"]
        )
    )
    cache_enabled: bool = True
    cache_ttl: int = 60            # seconds (ceiling for upstream max-age)
    cache_max_size: int = 1000     # max cached responses (LRU eviction)
    cache_respect_max_age: bool = True  # honour upstream Cache-Control: max-age
    throttle_enabled: bool = True
    throttle_requests: int = 100   # requests per window
    throttle_window: float = 60.0  # window in seconds
    throttle_key_header: str = "X-API-Key"
    request_timeout: float = 30.0
    cacheable_methods: tuple = ("GET", "HEAD")  # upstream request timeout (seconds)

    # --- request tracing ---
    request_id_header: str = "X-Request-ID"

    # --- observability ---
    metrics_enabled: bool = True
    access_log_enabled: bool = True

    # --- admin surface ---
    admin_enabled: bool = True
    admin_token: str = field(
        default_factory=lambda: os.getenv("ADMIN_TOKEN", "")
    )

    # --- retries ---
    retry_attempts: int = 0          # extra attempts after the first (0 = off)
    retry_backoff: float = 0.1       # base seconds, doubled each attempt
    retry_methods: tuple = ("GET", "HEAD", "OPTIONS")
    retry_statuses: tuple = (502, 503, 504)

    # --- resilience ---
    circuit_breaker_enabled: bool = True
    circuit_breaker_threshold: int = 5      # consecutive failures before opening
    circuit_breaker_cooldown: float = 30.0  # seconds before a half-open probe

    # --- active health checks ---
    health_check_enabled: bool = False
    health_check_interval: float = 10.0
    health_check_path: str = "/health"
    health_check_timeout: float = 3.0

    @classmethod
    def from_env(cls) -> Config:
        """Build configuration from environment variables."""
        upstreams = [
            Upstream(url=item.strip())
            for item in os.getenv("UPSTREAMS", "http://127.0.0.1:9001").split(",")
            if item.strip()
        ]
        return cls(
            host=os.getenv("HOST", "0.0.0.0"),
            port=int(os.getenv("PORT", "8080")),
            upstreams=upstreams,
            lb_strategy=os.getenv("LB_STRATEGY", "round_robin"),
            jwt_secret=os.getenv("JWT_SECRET", "change-me-in-production"),
            jwt_algorithm=os.getenv("JWT_ALGORITHM", "HS256"),
            jwt_required=os.getenv("JWT_REQUIRED", "true").lower() == "true",
            jwt_exempt_paths=_env_list(
                "JWT_EXEMPT_PATHS",
                ["/health", "/ready", "/docs", "/metrics", "/admin/"],
            ),
            cache_enabled=os.getenv("CACHE_ENABLED", "true").lower() == "true",
            cache_ttl=int(os.getenv("CACHE_TTL", "60")),
            cache_max_size=int(os.getenv("CACHE_MAX_SIZE", "1000")),
            cache_respect_max_age=os.getenv("CACHE_RESPECT_MAX_AGE", "true").lower()
            == "true",
            throttle_enabled=os.getenv("THROTTLE_ENABLED", "true").lower() == "true",
            throttle_requests=int(os.getenv("THROTTLE_REQUESTS", "100")),
            throttle_window=float(os.getenv("THROTTLE_WINDOW", "60")),
            throttle_key_header=os.getenv("THROTTLE_KEY_HEADER", "X-API-Key"),
            request_timeout=float(os.getenv("REQUEST_TIMEOUT", "30")),
            request_id_header=os.getenv("REQUEST_ID_HEADER", "X-Request-ID"),
            metrics_enabled=os.getenv("METRICS_ENABLED", "true").lower() == "true",
            access_log_enabled=os.getenv("ACCESS_LOG_ENABLED", "true").lower() == "true",
            admin_enabled=os.getenv("ADMIN_ENABLED", "true").lower() == "true",
            admin_token=os.getenv("ADMIN_TOKEN", ""),
            retry_attempts=int(os.getenv("RETRY_ATTEMPTS", "0")),
            retry_backoff=float(os.getenv("RETRY_BACKOFF", "0.1")),
            retry_methods=tuple(
                _env_list("RETRY_METHODS", ["GET", "HEAD", "OPTIONS"])
            ),
            retry_statuses=tuple(
                int(item) for item in _env_list("RETRY_STATUSES", ["502", "503", "504"])
            ),
            circuit_breaker_enabled=os.getenv("CIRCUIT_BREAKER_ENABLED", "true").lower()
            == "true",
            circuit_breaker_threshold=int(os.getenv("CIRCUIT_BREAKER_THRESHOLD", "5")),
            circuit_breaker_cooldown=float(
                os.getenv("CIRCUIT_BREAKER_COOLDOWN", "30")
            ),
            health_check_enabled=os.getenv("HEALTH_CHECK_ENABLED", "false").lower()
            == "true",
            health_check_interval=float(os.getenv("HEALTH_CHECK_INTERVAL", "10")),
            health_check_path=os.getenv("HEALTH_CHECK_PATH", "/health"),
            health_check_timeout=float(os.getenv("HEALTH_CHECK_TIMEOUT", "3")),
        )
