from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass

from aiohttp.typedefs import LooseHeaders


@dataclass
class CacheEntry:
    """A single cached upstream response."""

    status: int
    headers: LooseHeaders
    body: bytes
    expires_at: float

    @property
    def expired(self) -> bool:
        return time.monotonic() > self.expires_at


class ResponseCache:
    """In-memory TTL cache for proxied responses with LRU eviction.

    Only safe, idempotent responses (e.g. GET) should be stored here.
    All timing uses ``time.monotonic`` so clock changes cannot break it.
    """

    def __init__(self, ttl: int = 60, max_size: int = 1000) -> None:
        self.ttl = ttl
        self.max_size = max_size
        self._store: dict[str, CacheEntry] = {}
        self._order: list[str] = []

    def make_key(self, method: str, url: str, headers, identity: str = "") -> str:
        """Build a deterministic cache key from request properties.

        Only a small set of request headers that can vary the response
        (e.g. ``Accept-Encoding``) participate in the key. The client
        identity is folded in as a digest so responses for one client can
        never be served to another. It defaults to the ``Authorization``
        header; callers that identify clients with another header (for
        example a configured API key) should pass it explicitly.
        """
        vary = []
        for name in ("Accept-Encoding", "Accept-Language"):
            value = headers.get(name)
            if value:
                vary.append(f"{name}:{value}")
        if not identity:
            identity = headers.get("Authorization", "")
        if identity:
            digest = hashlib.sha256(identity.encode()).hexdigest()
            vary.append(f"Identity:{digest}")
        payload = f"{method.upper()}|{url}|{'|'.join(vary)}"
        return hashlib.sha256(payload.encode()).hexdigest()

    def get(self, key: str) -> CacheEntry | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        if entry.expired:
            self._evict(key)
            return None
        return entry

    def set(self, key: str, entry: CacheEntry) -> None:
        if key in self._store:
            # First writer wins for a given key within the TTL window.
            return
        self._store[key] = entry
        self._order.append(key)
        self._evict_oldest()

    def _evict(self, key: str) -> None:
        self._store.pop(key, None)
        if key in self._order:
            self._order.remove(key)

    def _evict_oldest(self) -> None:
        while len(self._store) > self.max_size and self._order:
            oldest = self._order.pop(0)
            self._store.pop(oldest, None)

    def clear(self) -> None:
        self._store.clear()
        self._order.clear()

    def stats(self) -> dict:
        """Return a JSON-serialisable snapshot of cache state."""
        return {
            "size": len(self._store),
            "max_size": self.max_size,
            "ttl": self.ttl,
            "order": len(self._order),
        }
