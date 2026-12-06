from __future__ import annotations

import time

from gateway.throttle import Throttler


def test_bucket_rejects_after_capacity():
    throttler = Throttler(requests=3, window=1.0)
    assert throttler.allow("a")[0] is True
    assert throttler.allow("a")[0] is True
    assert throttler.allow("a")[0] is True
    allowed, retry_after = throttler.allow("a")
    assert allowed is False
    assert retry_after > 0


def test_keys_are_isolated():
    throttler = Throttler(requests=1, window=1.0)
    assert throttler.allow("a")[0] is True
    assert throttler.allow("b")[0] is True
    assert throttler.allow("a")[0] is False


def test_tokens_refill_over_time():
    throttler = Throttler(requests=1, window=1.0)
    assert throttler.allow("a")[0] is True
    assert throttler.allow("a")[0] is False
    time.sleep(1.1)
    assert throttler.allow("a")[0] is True


def test_remaining_reports_available_tokens():
    throttler = Throttler(requests=3, window=60.0)
    assert throttler.remaining("fresh") == 3
    throttler.allow("a")
    throttler.allow("a")
    assert throttler.remaining("a") == 1


def test_prune_drops_idle_buckets(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    throttler = Throttler(requests=1, window=1.0, prune_every=10, max_idle=0.0)
    throttler.allow("a")
    throttler.allow("b")
    assert len(throttler) == 2
    clock[0] += 1.0
    removed = throttler.prune(max_idle=0.0)
    assert removed == 2
    assert len(throttler) == 0


def test_allow_prunes_automatically(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    throttler = Throttler(requests=1, window=1.0, prune_every=2, max_idle=0.0)
    throttler.allow("a")
    clock[0] += 1.0
    throttler.allow("b")  # the second call triggers prune
    assert len(throttler) == 1
