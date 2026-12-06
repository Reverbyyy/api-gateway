from __future__ import annotations

import time

from gateway.health import CircuitBreaker, CircuitState, HealthRegistry


def test_breaker_opens_after_threshold():
    breaker = CircuitBreaker(threshold=3, cooldown=60)
    assert breaker.allow() is True
    breaker.record_failure()
    breaker.record_failure()
    assert breaker.state is CircuitState.CLOSED
    breaker.record_failure()
    assert breaker.state is CircuitState.OPEN
    assert breaker.allow() is False


def test_breaker_half_opens_after_cooldown():
    breaker = CircuitBreaker(threshold=1, cooldown=0.01)
    breaker.record_failure()
    assert breaker.state is CircuitState.OPEN
    time.sleep(0.02)
    assert breaker.allow() is True
    assert breaker.state is CircuitState.HALF_OPEN


def test_breaker_success_closes_circuit():
    breaker = CircuitBreaker(threshold=1, cooldown=60)
    breaker.record_failure()
    assert breaker.state is CircuitState.OPEN
    breaker.record_success()
    assert breaker.state is CircuitState.CLOSED
    assert breaker.failures == 0


def test_registry_tracks_active_flag_and_snapshot():
    registry = HealthRegistry(["http://a:1", "http://b:2"], threshold=1)
    assert registry.is_available("http://a:1") is True
    registry.set_active("http://a:1", False)
    assert registry.is_available("http://a:1") is False
    snap = registry.snapshot()
    assert snap["http://a:1"]["active"] is False
    assert snap["http://b:2"]["active"] is True


def test_registry_disabled_always_available():
    registry = HealthRegistry(["http://a:1"], enabled=False)
    registry.set_active("http://a:1", False)
    assert registry.is_available("http://a:1") is True
