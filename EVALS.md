# Evals

The gateway is verified at two levels: **capability evals** prove the
user-visible promises, and the **regression suite** proves the internals still
work. The eval-first loop is defined in `AGENTS.md`.

## Running

```bash
make eval   # capability evals only
make test   # full regression suite
make ci     # lint + format check + full suite
```

## Capability catalog

| ID | Capability | Eval | Pass criterion |
|----|------------|------|----------------|
| C1 | Auth boundary | `tests/test_capabilities.py::test_auth_boundary_protects_proxy_but_not_probes` | `/health`, `/ready`, `/metrics` open; proxied routes reject missing/bad JWTs and accept a valid one |
| C2 | Cache isolation | `tests/test_capabilities.py::test_cache_is_isolated_by_client_identity_header` | Same identity hits; a different API-key identity misses and receives its own body |
| C3 | Throttle budget | `tests/test_capabilities.py::test_throttle_rejects_over_budget_and_isolates_keys` | Budget exhausted → 429 with `X-RateLimit-Remaining: 0` and `Retry-After`; another key still succeeds |
| C4 | Admin guard | `tests/test_capabilities.py::test_admin_token_guards_routes_without_jwt` | Admin routes are JWT-exempt but require the configured `X-Admin-Token` |
| C5 | Failover and readiness | `tests/test_proxy.py::test_retry_recovers_on_secondary_upstream`, `test_ready_reflects_upstream_health` | Retry reaches a healthy upstream; readiness flips to 503 when all circuits open |
| C6 | Observability | `tests/test_proxy.py::test_metrics_endpoint_exposes_prometheus_text`, `test_rate_limit_headers_present` | `/metrics` exposes counters; proxied responses carry rate-limit headers |
| C7 | Throttle identity | `tests/test_capabilities.py::test_throttle_identity_binds_to_verified_jwt` | Rotating `X-API-Key` does not reset a JWT principal's budget; two principals sharing an API key get separate budgets |

## Regression eval

`pytest` runs the full suite, including all capability evals. The suite covers
auth, cache, load balancing, health/circuit breaking, metrics, proxy, retries,
and throttle modules.

## Baseline

| Date | Revision | Capability evals | Regression | Lint/format |
|------|----------|------------------|------------|-------------|
| 2026-12-07 | baseline `4c4b3c4` | C2 failed: `key-b` received `X-Cache: HIT` with `key-a`'s body | 52 original tests passed | clean |
| 2026-12-07 | after cache-identity fix | 4 passed | 58 passed | clean |
| 2026-12-07 | after throttle-identity fix | 5 passed | 59 passed | clean |

**Delta:** +7 tests (5 capability evals and 2 cache-key unit tests), one
cross-identity cache leak closed, and one client-controlled throttle bypass
closed.

**Failure signature (cache, pre-fix):** with JWT disabled, a request from
`key-b` received `X-Cache: HIT` and the body cached for `key-a`, because the
cache key only hashed `Authorization`. The fix folds the configured client
identity into the key.

**Failure signature (throttle, pre-fix):** a caller with a valid JWT rotated
`X-API-Key` on every request and received `200` each time with
`X-RateLimit-Remaining: 1`, because the bucket was keyed on the header instead
of the verified principal. The fix prefers the JWT `iss:sub` and uses one
identity for throttling, cache keys, and stickiness.

The reasoning and dated external evidence behind the next eval candidates are
recorded in [`RESEARCH.md`](RESEARCH.md).

## Adding an eval

1. Add a test under `tests/` marked `@pytest.mark.capability` (or with a
   module-level `pytestmark`).
2. Express the user-visible promise in the assertion, not an implementation
   detail.
3. Run `make eval` and capture the red signature.
4. Implement the fix.
5. Run `make eval`, then `make test` and `make ci`.
6. Add the eval and a new baseline row to this file.

Capability evals stay small and deterministic: no sleeps, no external network,
no real secrets. Use `TestServer` upstreams and the `aiohttp_client` fixture.
