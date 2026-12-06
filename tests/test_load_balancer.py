from __future__ import annotations

import pytest

from gateway.config import Upstream
from gateway.load_balancer import (
    ConsistentHashLoadBalancer,
    LeastConnectionsLoadBalancer,
    RandomLoadBalancer,
    RoundRobinLoadBalancer,
    WeightedRoundRobinLoadBalancer,
    build_load_balancer,
)

UPSTREAMS = [
    Upstream("http://a:1"),
    Upstream("http://b:2"),
    Upstream("http://c:3"),
]


def test_round_robin_cycles_evenly():
    lb = RoundRobinLoadBalancer()
    selected = [lb.select(UPSTREAMS).url for _ in range(6)]
    assert selected == ["http://a:1", "http://b:2", "http://c:3"] * 2


def test_random_picks_from_list():
    lb = RandomLoadBalancer()
    for _ in range(50):
        assert lb.select(UPSTREAMS) in UPSTREAMS


def test_least_connections_picks_emptiest():
    lb = LeastConnectionsLoadBalancer()
    assert lb.select(UPSTREAMS).url == "http://a:1"
    assert lb.select(UPSTREAMS).url == "http://b:2"
    lb.release("http://a:1")
    # a is back to 0 connections, so it wins again over b (1) and c (1).
    assert lb.select(UPSTREAMS).url == "http://a:1"


def test_empty_upstreams_returns_none():
    for lb in (
        RoundRobinLoadBalancer(),
        RandomLoadBalancer(),
        LeastConnectionsLoadBalancer(),
        WeightedRoundRobinLoadBalancer(),
    ):
        assert lb.select([]) is None


def test_weighted_round_robin_respects_weights():
    weighted = [
        Upstream("http://a:1", weight=3),
        Upstream("http://b:2", weight=1),
    ]
    lb = WeightedRoundRobinLoadBalancer()
    selected = [lb.select(weighted).url for _ in range(4)]
    assert selected.count("http://a:1") == 3
    assert selected.count("http://b:2") == 1


def test_weighted_round_robin_spreads_smoothly():
    weighted = [
        Upstream("http://a:1", weight=2),
        Upstream("http://b:2", weight=1),
    ]
    lb = WeightedRoundRobinLoadBalancer()
    selected = [lb.select(weighted).url for _ in range(6)]
    # Smooth WRR must not emit all of "a" before any "b".
    assert selected[:3].count("http://b:2") >= 1


def test_build_weighted_strategy():
    assert isinstance(
        build_load_balancer("weighted_round_robin"), WeightedRoundRobinLoadBalancer
    )


def test_build_load_balancer_unknown_strategy():
    with pytest.raises(ValueError):
        build_load_balancer("not-a-strategy")


def test_consistent_hash_is_sticky_per_key():
    lb = ConsistentHashLoadBalancer()
    first = lb.select(UPSTREAMS, key="client-42")
    for _ in range(20):
        assert lb.select(UPSTREAMS, key="client-42") == first


def test_consistent_hash_spreads_distinct_keys():
    lb = ConsistentHashLoadBalancer()
    picked = {lb.select(UPSTREAMS, key=f"client-{i}").url for i in range(200)}
    assert len(picked) > 1


def test_consistent_hash_returns_none_when_empty():
    assert ConsistentHashLoadBalancer().select([], key="x") is None


def test_build_consistent_hash_strategy():
    assert isinstance(
        build_load_balancer("consistent_hash"), ConsistentHashLoadBalancer
    )
