from __future__ import annotations

import enum
import time
from typing import Dict, Iterable, Optional


class CircuitState(str, enum.Enum):
    """Circuit breaker states."""

    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreaker:
    """Per-upstream circuit breaker.

    Tracks consecutive failures and opens the circuit once a threshold is
    reached, preventing a struggling upstream from receiving traffic. After
    a cooldown it half-opens to let a single probe through: success closes
    the circuit, failure opens it again.
    """

    def __init__(self, threshold: int = 5, cooldown: float = 30.0) -> None:
        self.threshold = max(1, threshold)
        self.cooldown = cooldown
        self.state = CircuitState.CLOSED
        self.failures = 0
        self.opened_at = 0.0

    def allow(self) -> bool:
        """Return True if a request may be sent right now."""
        if self.state is CircuitState.CLOSED:
            return True
        if self.state is CircuitState.HALF_OPEN:
            return True
        # OPEN: allow exactly one probe after the cooldown elapses.
        if time.monotonic() - self.opened_at >= self.cooldown:
            self.state = CircuitState.HALF_OPEN
            return True
        return False

    def record_success(self) -> None:
        self.state = CircuitState.CLOSED
        self.failures = 0

    def record_failure(self) -> None:
        if self.state is CircuitState.HALF_OPEN:
            self._open()
            return
        self.failures += 1
        if self.failures >= self.threshold:
            self._open()

    def _open(self) -> None:
        self.state = CircuitState.OPEN
        self.opened_at = time.monotonic()


class HealthRegistry:
    """Tracks health and circuit state for every configured upstream.

    Combines passive signal from real requests (circuit breaker) with an
    optional active health flag set by the background probe task.
    """

    def __init__(
        self,
        urls: Iterable[str],
        threshold: int = 5,
        cooldown: float = 30.0,
        enabled: bool = True,
    ) -> None:
        self.enabled = enabled
        self._breakers: Dict[str, CircuitBreaker] = {
            url: CircuitBreaker(threshold=threshold, cooldown=cooldown) for url in urls
        }
        self._active: Dict[str, bool] = {url: True for url in urls}

    def is_available(self, url: str) -> bool:
        """Return True if *url* is actively healthy and its circuit allows traffic."""
        if not self.enabled:
            return True
        if not self._active.get(url, True):
            return False
        breaker = self._breakers.get(url)
        if breaker is None:
            return True
        return breaker.allow()

    def record_success(self, url: str) -> None:
        breaker = self._breakers.get(url)
        if breaker is not None:
            breaker.record_success()
        self._active[url] = True

    def record_failure(self, url: str) -> None:
        breaker = self._breakers.get(url)
        if breaker is not None:
            breaker.record_failure()

    def set_active(self, url: str, healthy: bool) -> None:
        """Set the active health flag (used by the probe task)."""
        self._active.setdefault(url, True)
        self._active[url] = healthy
        if healthy:
            breaker = self._breakers.get(url)
            if breaker is not None and breaker.state is not CircuitState.CLOSED:
                breaker.record_success()

    def snapshot(self) -> Dict[str, dict]:
        """Return a JSON-serialisable view of upstream health."""
        result: Dict[str, dict] = {}
        for url, breaker in self._breakers.items():
            result[url] = {
                "active": self._active.get(url, True),
                "state": breaker.state.value,
                "failures": breaker.failures,
            }
        return result
