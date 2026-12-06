from __future__ import annotations

import hashlib
import random
from abc import ABC, abstractmethod

from .config import Upstream


class LoadBalancer(ABC):
    """Select an upstream server for each proxied request."""

    @abstractmethod
    def select(self, upstreams: list[Upstream], key: str = "") -> Upstream | None:
        """Pick one upstream from *upstreams*, or ``None`` if the list is empty.

        *key* is an optional stickiness hint (for example the client address)
        used by hash-based strategies; other strategies ignore it.
        """

    def release(self, url: str) -> None:  # noqa: B027 - optional hook
        """Called after a proxied request finishes (default: no-op)."""


class RoundRobinLoadBalancer(LoadBalancer):
    """Distribute requests evenly across upstreams in a rotating order."""

    def __init__(self) -> None:
        self._index = 0

    def select(self, upstreams: list[Upstream], key: str = "") -> Upstream | None:
        if not upstreams:
            return None
        upstream = upstreams[self._index % len(upstreams)]
        self._index += 1
        return upstream


class RandomLoadBalancer(LoadBalancer):
    """Pick a uniformly random upstream for every request."""

    def select(self, upstreams: list[Upstream], key: str = "") -> Upstream | None:
        if not upstreams:
            return None
        return random.choice(upstreams)


class WeightedRoundRobinLoadBalancer(LoadBalancer):
    """Smooth weighted round-robin (nginx algorithm).

    Distributes requests proportionally to each upstream's ``weight`` while
    spreading them smoothly instead of in bursts. Falls back to an even
    rotation when every weight is equal.
    """

    def __init__(self) -> None:
        self._current: dict[str, int] = {}

    def select(self, upstreams: list[Upstream], key: str = "") -> Upstream | None:
        if not upstreams:
            return None
        if all(u.weight <= 0 for u in upstreams):
            return upstreams[0]
        total = 0
        best: Upstream | None = None
        best_score = 0
        for upstream in upstreams:
            weight = max(1, upstream.weight)
            total += weight
            score = self._current.get(upstream.url, 0) + weight
            self._current[upstream.url] = score
            if best is None or score > best_score:
                best, best_score = upstream, score
        if best is None:  # defensive: non-empty list guarantees a pick
            return upstreams[0]
        self._current[best.url] = best_score - total
        return best


class LeastConnectionsLoadBalancer(LoadBalancer):
    """Route to the upstream with the fewest in-flight requests."""

    def __init__(self) -> None:
        self._connections: dict[str, int] = {}

    def select(self, upstreams: list[Upstream], key: str = "") -> Upstream | None:
        if not upstreams:
            return None
        upstream = min(upstreams, key=lambda u: self._connections.get(u.url, 0))
        self._connections[upstream.url] = self._connections.get(upstream.url, 0) + 1
        return upstream

    def release(self, url: str) -> None:
        if url in self._connections:
            self._connections[url] = max(0, self._connections[url] - 1)

    def __len__(self) -> int:
        return sum(self._connections.values())


class ConsistentHashLoadBalancer(LoadBalancer):
    """Consistent-hash ring with virtual nodes.

    The same *key* (client address, API key, session id) maps to the same
    upstream while the ring is stable, which keeps a client pinned to one
    backend for cache locality. Adding or removing an upstream only remaps
    the keys that land on that segment.
    """

    def __init__(self, replicas: int = 128) -> None:
        self.replicas = max(1, replicas)

    @staticmethod
    def _hash(value: str) -> int:
        digest = hashlib.blake2b(value.encode(), digest_size=8).digest()
        return int.from_bytes(digest, "big")

    def _ring(self, upstreams: list[Upstream]) -> list[tuple[int, Upstream]]:
        ring: list[tuple[int, Upstream]] = []
        for upstream in upstreams:
            ring.extend(
                (self._hash(f"{upstream.url}#{replica}"), upstream)
                for replica in range(self.replicas)
            )
        ring.sort(key=lambda item: item[0])
        return ring

    def select(self, upstreams: list[Upstream], key: str = "") -> Upstream | None:
        if not upstreams:
            return None
        ring = self._ring(upstreams)
        target = self._hash(key or "default")
        for position, upstream in ring:
            if position >= target:
                return upstream
        return ring[0][1]


class UnknownStrategyError(ValueError):
    """Raised when the configured load-balancing strategy is not supported."""

    def __init__(self, strategy: str) -> None:
        super().__init__(f"Unknown load balancing strategy: {strategy}")


def build_load_balancer(strategy: str) -> LoadBalancer:
    strategies = {
        "round_robin": RoundRobinLoadBalancer,
        "random": RandomLoadBalancer,
        "least_connections": LeastConnectionsLoadBalancer,
        "weighted_round_robin": WeightedRoundRobinLoadBalancer,
        "consistent_hash": ConsistentHashLoadBalancer,
    }
    factory = strategies.get(strategy)
    if factory is None:
        raise UnknownStrategyError(strategy)
    return factory()
