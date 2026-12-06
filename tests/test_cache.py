from __future__ import annotations

import time

from gateway.cache import CacheEntry, ResponseCache


def test_get_and_set():
    cache = ResponseCache(ttl=60, max_size=10)
    assert cache.get("k") is None
    cache.set("k", CacheEntry(200, {}, b"hello", time.monotonic() + 60))
    entry = cache.get("k")
    assert entry is not None
    assert entry.status == 200
    assert entry.body == b"hello"


def test_entry_expires_after_ttl():
    cache = ResponseCache(ttl=60, max_size=10)
    cache.set(
        "k",
        CacheEntry(200, {}, b"hello", time.monotonic() - 1),  # already expired
    )
    assert cache.get("k") is None


def test_lru_eviction():
    cache = ResponseCache(ttl=60, max_size=2)
    now = time.monotonic()
    cache.set("a", CacheEntry(200, {}, b"a", now + 60))
    cache.set("b", CacheEntry(200, {}, b"b", now + 60))
    cache.set("c", CacheEntry(200, {}, b"c", now + 60))
    assert cache.get("a") is None
    assert cache.get("b") is not None
    assert cache.get("c") is not None


def test_cache_key_separates_authorization():
    cache = ResponseCache(ttl=60, max_size=10)
    url = "http://gateway/private"
    key_a = cache.make_key("GET", url, {"Authorization": "Bearer user-a"})
    key_b = cache.make_key("GET", url, {"Authorization": "Bearer user-b"})
    anonymous = cache.make_key("GET", url, {})
    assert key_a != key_b
    assert key_a != anonymous
    assert key_b != anonymous


def test_cache_key_stable_for_same_authorization():
    cache = ResponseCache(ttl=60, max_size=10)
    url = "http://gateway/x"
    assert cache.make_key("GET", url, {"Authorization": "Bearer same"}) == cache.make_key(
        "GET", url, {"Authorization": "Bearer same"}
    )


def test_cache_key_separates_explicit_identity():
    cache = ResponseCache(ttl=60, max_size=10)
    url = "http://gateway/private"
    key_a = cache.make_key("GET", url, {}, identity="key-a")
    key_b = cache.make_key("GET", url, {}, identity="key-b")
    anonymous = cache.make_key("GET", url, {})
    assert key_a != key_b
    assert key_a != anonymous
    assert key_b != anonymous


def test_cache_key_identity_defaults_to_authorization():
    cache = ResponseCache(ttl=60, max_size=10)
    url = "http://gateway/x"
    assert cache.make_key("GET", url, {"Authorization": "Bearer user-a"}) == cache.make_key(
        "GET", url, {}, identity="Bearer user-a"
    )
