from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Metrics:
    """Lightweight in-process metrics registry.

    Records request counts, response codes, cache effectiveness, upstream
    failures, retries and latency, and can render them in Prometheus text
    exposition format for a ``/metrics`` endpoint.

    Everything uses plain Python structures and is safe to update from the
    single asyncio event loop the gateway runs on.
    """

    requests_total: int = 0
    responses_by_status: dict[int, int] = field(default_factory=dict)
    cache_hits: int = 0
    cache_misses: int = 0
    upstream_errors: int = 0
    retries_total: int = 0
    latency_sum: float = 0.0
    latency_count: int = 0

    def observe_request(self, status: int, latency: float) -> None:
        """Record one finished request and its wall-clock latency."""
        self.requests_total += 1
        self.responses_by_status[status] = self.responses_by_status.get(status, 0) + 1
        self.latency_sum += max(0.0, latency)
        self.latency_count += 1

    def record_cache(self, hit: bool) -> None:
        if hit:
            self.cache_hits += 1
        else:
            self.cache_misses += 1

    def record_upstream_error(self) -> None:
        self.upstream_errors += 1

    def record_retry(self) -> None:
        self.retries_total += 1

    def render_prometheus(self) -> str:
        """Render all metrics in Prometheus text exposition format (v0.0.4)."""
        lines: list[str] = []

        lines.append("# HELP gateway_requests_total Total HTTP requests handled by the proxy.")
        lines.append("# TYPE gateway_requests_total counter")
        lines.append(f"gateway_requests_total {self.requests_total}")

        lines.append("# HELP gateway_responses_total Responses grouped by HTTP status code.")
        lines.append("# TYPE gateway_responses_total counter")
        for status in sorted(self.responses_by_status):
            count = self.responses_by_status[status]
            lines.append(f'gateway_responses_total{{status="{status}"}} {count}')

        lines.append("# HELP gateway_cache_hits_total Requests served from the response cache.")
        lines.append("# TYPE gateway_cache_hits_total counter")
        lines.append(f"gateway_cache_hits_total {self.cache_hits}")

        lines.append("# HELP gateway_cache_misses_total Requests that missed the response cache.")
        lines.append("# TYPE gateway_cache_misses_total counter")
        lines.append(f"gateway_cache_misses_total {self.cache_misses}")

        lines.append("# HELP gateway_upstream_errors_total Upstream failures (transport or 5xx).")
        lines.append("# TYPE gateway_upstream_errors_total counter")
        lines.append(f"gateway_upstream_errors_total {self.upstream_errors}")

        lines.append("# HELP gateway_retries_total Upstream retry attempts.")
        lines.append("# TYPE gateway_retries_total counter")
        lines.append(f"gateway_retries_total {self.retries_total}")

        lines.append("# HELP gateway_request_duration_seconds Request latency distribution.")
        lines.append("# TYPE gateway_request_duration_seconds summary")
        lines.append(f"gateway_request_duration_seconds_sum {self.latency_sum:.9f}")
        lines.append(f"gateway_request_duration_seconds_count {self.latency_count}")

        return "\n".join(lines) + "\n"
