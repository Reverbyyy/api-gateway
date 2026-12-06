from __future__ import annotations

from gateway.metrics import Metrics


def test_observe_request_counts_and_status():
    metrics = Metrics()
    metrics.observe_request(200, 0.01)
    metrics.observe_request(200, 0.02)
    metrics.observe_request(500, 0.5)
    assert metrics.requests_total == 3
    assert metrics.responses_by_status[200] == 2
    assert metrics.responses_by_status[500] == 1
    assert metrics.latency_count == 3
    assert metrics.latency_sum > 0


def test_cache_and_error_recordings():
    metrics = Metrics()
    metrics.record_cache(True)
    metrics.record_cache(False)
    metrics.record_upstream_error()
    metrics.record_retry()
    assert metrics.cache_hits == 1
    assert metrics.cache_misses == 1
    assert metrics.upstream_errors == 1
    assert metrics.retries_total == 1


def test_prometheus_render_contains_series():
    metrics = Metrics()
    metrics.observe_request(200, 0.01)
    metrics.record_cache(True)
    output = metrics.render_prometheus()
    assert "# TYPE gateway_requests_total counter" in output
    assert "gateway_requests_total 1" in output
    assert 'gateway_responses_total{status="200"} 1' in output
    assert "gateway_cache_hits_total 1" in output
    assert "gateway_request_duration_seconds_count 1" in output
