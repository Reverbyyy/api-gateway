# Research: Current Gateway Practice and Next Moves

**Date:** 2026-12-07
**Question type:** comparison and decision memo (not enrichment, not a monitoring task)
**Status:** decision record; revisit when a cited draft changes or quarterly.

## Question

Which current production API-gateway practices should this single-process
aiohttp gateway adopt next, and in what order?

## Evidence boundary

- **Local evidence** comes from this repository at `3fcb9a8`, plus the P0
  change in this branch.
- **Sourced facts** come from primary documents: RFC Editor, IETF Datatracker,
  OWASP, and vendor release notes or security advisories. Dates are shown.
- **Inference** is reasoning from those facts to this codebase.
- **Recommendation** is the proposed next move.
- **Owner context:** the gateway is intentionally a small, single-process
  service; in-memory state is acceptable for the current deployment; Python
  3.9+ and the existing auth, cache-isolation, throttle, retry, and readiness
  invariants must hold.
- The `research-ops` skill prefers Exa for discovery and `deep-research` for
  synthesis. Those MCPs are not connected in this environment, so discovery
  used the harness web search and every material claim was checked against a
  primary source. Vendor documentation is labeled as vendor documentation.

## Local baseline

| Area | Current behavior | Gap |
|------|------------------|-----|
| Auth | HS256 signature and `exp` validation; configurable exempt paths | No `iss` or `aud` validation |
| Throttle | Token bucket per client; key from `X-API-Key` or remote address | Key is client-controlled even when a verified JWT exists |
| Cache | TTL + LRU; 200 GET only; skips `Set-Cookie`, `no-store`, `private`, `no-cache`; key includes method, URL, `Accept-Encoding`, `Accept-Language`, and client identity | No `Host` or `Vary` handling |
| Observability | Prometheus text, access log, `X-Request-ID` | No distributed tracing |
| State | In-memory cache and token buckets | Resets on restart; per-replica limits |
| Tests | 59 tests, 5 capability evals | New P0 eval added in this pass |

### Confirmed P0 baseline

Before the fix, five requests with the **same valid JWT** (`sub=alice`) but
rotated `X-API-Key` values all returned `200` with
`X-RateLimit-Remaining: 1`. The caller never exhausted its budget. This is
local evidence captured by running the gateway against a `TestServer`
upstream.

## External evidence

| Date | Source | Sourced fact | Relevance |
|------|--------|--------------|-----------|
| 2023-07-31 | [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457.html) | Defines problem details with `type`, `title`, `status`, `detail`, `instance`; uses `application/problem+json`; obsoletes RFC 7807 | Error-contract recommendation |
| 2022-06 | [RFC 9111 §4.1](https://www.rfc-editor.org/rfc/rfc9111.html) | A cache **MUST NOT** use a stored response selected by `Vary` unless the nominated request header fields match the original request | Cache-key gap |
| 2022-06 | [RFC 9111 §3.5](https://www.rfc-editor.org/rfc/rfc9111.html) | A shared cache **MUST NOT** reuse a response to an `Authorization` request unless the response allows shared storage (`public`, `s-maxage`, or `must-revalidate`) | Entries must never be reused across identities; ours are partitioned per identity |
| 2022-06 | [RFC 9211](https://www.rfc-editor.org/rfc/rfc9211.html) | Defines `Cache-Status`; exposing cache keys can help cache-poisoning attacks | Debuggability vs. key secrecy |
| 2020-02 | [RFC 8725 §3.8-3.9](https://www.rfc-editor.org/rfc/rfc8725.html) | Validate `iss`; validate `aud` when a key serves more than one recipient, and reject missing or mismatched values | JWT gap |
| 2026-08-21 | [draft-ietf-oauth-rfc8725bis-10](https://datatracker.ietf.org/doc/draft-ietf-oauth-rfc8725bis/) | Tightens JWT guidance and obsoletes RFC 8725 if approved | Directional, not yet normative |
| 2026-11-20 | [draft-ietf-httpapi-ratelimit-headers-12](https://datatracker.ietf.org/doc/draft-ietf-httpapi-ratelimit-headers/) | Defines `RateLimit-Policy` and `RateLimit` fields, plus quota problem types | Header roadmap |
| 2026-01-16 | [HTTPDIR early review of draft -10](https://datatracker.ietf.org/doc/review-ietf-httpapi-ratelimit-headers-10-httpdir-early-pardue-2026-01-16/) | Review result: "Not ready"; the draft is still moving | Do not replace `X-RateLimit-*` yet |
| 2023-11 | [OpenTelemetry HTTP semantic conventions](https://opentelemetry.io/docs/specs/semconv/http/http-spans/) | HTTP server/client span conventions are stable; use attributes such as `http.request.method`, `url.path`, `http.response.status_code`, and low-cardinality `http.route` | Tracing recommendation |
| 2023 | [OWASP API4:2023](https://api-security.owasp.org/editions/2023/en/0xa4-unrestricted-resource-consumption/) and [WSTG-APIT-06](https://wstg.owasp.org/latest/16-API_Testing/06-API_Rate_Limiting_and_Resource_Consumption/) | Limit how often a client can interact with the API; key limits on authenticated identity, not only source IP; ignore client-supplied IP headers | Confirms the throttle defect |
| 2026-11-10 | [Kong 3.16.0.2 changelog](https://developer.konghq.com/gateway/changelog/) | Fixed CVE-2026-92443 (authenticated responses served to other callers), CVE-2026-92545 (hostname missing from cache key), and CVE-2026-92558 (cache-key generation) | Same failure class as our cache gap |
| 2026-11-05 | [Envoy Gateway v1.10](https://gateway.envoyproxy.io/news/releases/v1.10/) | Rate-limited 429s now include `Retry-After` by default; JWT/JWKS auth and local/global rate limiting are first-class | Peer baseline |
| 2026-11-23 | [Traefik v3.8](https://github.com/traefik/traefik/releases/tag/v3.8.0) | Redis-backed distributed rate limiting; JWT middleware is a Traefik Hub feature | Peer baseline |

## Findings

### P0 - Throttle identity is client-controlled (confirmed, fixed)

**Evidence.** The local baseline above shows the bypass. OWASP API4:2023 says
rate limits should be keyed on authenticated identity, not only on
client-controlled values.

**Why it matters.** A caller with a valid JWT can rotate `X-API-Key` on every
request and get a fresh bucket. The same identity split also affects cache
keys and consistent-hash stickiness, so a client can scatter its traffic.

**Fix.** `ProxyHandler._client_identity` now prefers the verified JWT
`iss:sub`, then the `Authorization` header, then the configured API-key header,
then the remote address. Throttling, cache keys, and sticky routing all use the
same value. The capability eval
`test_throttle_identity_binds_to_verified_jwt` fails on the old code (`200`
where `429` is required) and passes after the fix.

**Residual risk.** The API-key fallback is not cryptographically verified by
the gateway. It exists for JWT-off deployments; those deployments must
validate keys at the edge or upstream. This is documented, not silently
trusted.

### P1 - Cache keys need `Host` and `Vary` (not implemented)

**Evidence.** RFC 9111 §4.1 makes `Vary` matching a **MUST**. The current key
hard-codes `Accept-Encoding` and `Accept-Language` and ignores `Host` and
`Accept`.

**Why it matters.** Identity scoping prevents one client from reading another
client's cached body, which is the most severe failure. It does not prevent
the same client from receiving the wrong representation when the upstream
varies by `Accept` or `Host`. If host-based routing or multi-tenancy is added,
this becomes a tenant-isolation bug. Kong's November 2026 cache CVEs show that
this class is exploitable in production gateways, not theoretical.

**Recommendation.** Move to a two-level key: a base key of method, URL, and
identity, then variants selected by the request header fields named in the
stored response's `Vary`. Always include `Host`. Add a capability eval that
returns different bodies for `Accept: application/json` and
`Accept: text/plain`, then proves the second request does not receive the
first body. Optionally emit `Cache-Status` for debugging, but do not expose
the raw cache key.

**Why not now.** It needs a variant model, eviction rules, and new tests. It is
the next unit, not part of the P0 security patch.

### P1 - JWT `iss` and `aud` validation (not implemented)

**Evidence.** RFC 8725 requires issuer validation and audience validation
when a key serves more than one recipient. The current middleware validates
the signature and `exp` only.

**Inference.** A single-issuer HS256 deployment with a secret used nowhere else
has a narrow exposure. A shared secret, a multi-tenant issuer, or a token
minted for another service widens it into a substitution risk.

**Recommendation.** Add optional `JWT_ISSUER` and `JWT_AUDIENCE` settings.
When set, pass them to `jwt.decode` and require the claims; when unset, keep
the current behavior for backward compatibility. Add a capability eval that
rejects a token with the wrong `aud` and accepts the correct one.

### P2 - RFC 9457 problem details (not implemented)

**Evidence.** RFC 9457 is the current standard error format and obsoletes
RFC 7807. The gateway currently returns `{"error": ..., "request_id": ...}`.

**Recommendation.** Offer `application/problem+json` behind an explicit
setting or `Accept` negotiation, with `type`, `title`, `status`, `detail`,
`instance`, and `request_id` as an extension. Keep the legacy shape as the
default until a major version; changing the default is a breaking API change.
Do not leak upstream internals in `detail`.

### P2 - Standard rate-limit headers (not implemented)

**Evidence.** `X-RateLimit-*` is the de facto convention. Draft-12 defines
`RateLimit-Policy` and `RateLimit`, but the -10 review was "Not ready" and the
document is still an Internet-Draft.

**Recommendation.** Keep `X-RateLimit-*` as the default. Add a setting to
dual-emit `RateLimit-Policy` and `RateLimit` so clients can migrate, and keep
`Retry-After` on 429. Do not replace the legacy headers until an RFC is
published.

### P2 - Tracing (not implemented)

**Evidence.** OpenTelemetry's HTTP conventions have been stable since
v1.23.0 (November 2023). The gateway exposes Prometheus metrics and a request
ID but no spans.

**Recommendation.** Propagate W3C `traceparent`, create server and upstream
client spans with the stable HTTP attributes, and use low-cardinality route
names rather than raw paths. Keep Prometheus; traces answer a different
question than counters.

### P3 - Shared state for horizontal scale (not implemented)

**Evidence.** Cache and token buckets are in memory. Kong, Envoy Gateway, and
Traefik all offer distributed rate limiting for multi-replica deployments.

**Recommendation.** Document single-replica as a hard constraint for now.
Add Redis-backed throttle and cache only when the deployment actually needs
more than one replica. Feature parity with the three peers is not the goal;
predictable invariants are.

## Peer snapshot (dated, not a full matrix)

| Project | Release | JWT | Rate limiting | Distributed state | Observability |
|---------|---------|-----|---------------|-------------------|---------------|
| Kong Gateway | 3.16 (2026-09-22; patch 3.16.0.2 on 2026-11-10) | JWT plugin | Rate Limiting and Advanced | Redis for advanced limits | OpenTelemetry plugin |
| Envoy Gateway | 1.10 (2026-11-05) | JWT/JWKS via `SecurityPolicy` | Local and global; `Retry-After` by default | Redis-backed global limits | Envoy/OTel |
| Traefik | 3.8 (2026-11-23) | JWT middleware is Hub-only | Redis-backed distributed limits | Redis | Native OTel |
| This gateway | `3fcb9a8` + P0 | HS256 only; no `iss`/`aud` | In-memory token bucket, now identity-bound | None | Prometheus + request ID |

## Recommendation order

1. **P0, done:** bind throttle, cache, and stickiness to the verified JWT
   principal; keep API-key and IP fallbacks only when no JWT identity exists.
2. **P1:** add `Host` and `Vary` to cache selection, with a capability eval.
3. **P1:** add optional `JWT_ISSUER` and `JWT_AUDIENCE` validation.
4. **P2:** opt-in RFC 9457 problem details.
5. **P2:** dual-emit the IETF rate-limit fields behind a setting.
6. **P2:** add W3C trace context and OpenTelemetry spans.
7. **P3:** add Redis-backed shared state or document single-replica limits.

## Non-goals

- Chasing feature parity with Kong, Envoy Gateway, or Traefik.
- Making an Internet-Draft the default header contract before it is an RFC.
- Trusting client-supplied identity headers when a verified identity exists.
- Caching authenticated responses across identities. Entries are partitioned
  by identity; the RFC 9111 §3.5 property to preserve is no cross-identity
  reuse.

## Should this become a monitor?

This is a one-off decision memo. Two inputs are moving: the RateLimit draft and
the JWT BCP bis draft. A quarterly 30-minute review is enough. Check:

1. RFC Editor and IETF Datatracker for the RateLimit and JWT BCP drafts.
2. OpenTelemetry semantic-convention releases.
3. Kong, Envoy Gateway, and Traefik security advisories for cache and identity
   keying fixes.

Do not automate a monitor until the repository has a release cadence. If it
does, put those four checks in the release pull-request checklist.

## Sources

- RFC 9457, *Problem Details for HTTP APIs*, July 2023.
  <https://www.rfc-editor.org/rfc/rfc9457.html>
- RFC 9111, *HTTP Caching*, June 2022.
  <https://www.rfc-editor.org/rfc/rfc9111.html>
- RFC 9211, *The Cache-Status HTTP Response Header Field*, June 2022.
  <https://www.rfc-editor.org/rfc/rfc9211.html>
- RFC 8725, *JSON Web Token Best Current Practices*, February 2020.
  <https://www.rfc-editor.org/rfc/rfc8725.html>
- `draft-ietf-oauth-rfc8725bis-10`, August 2026.
  <https://datatracker.ietf.org/doc/draft-ietf-oauth-rfc8725bis/>
- `draft-ietf-httpapi-ratelimit-headers-12`, November 2026.
  <https://datatracker.ietf.org/doc/draft-ietf-httpapi-ratelimit-headers/>
- HTTPDIR early review of `draft-ietf-httpapi-ratelimit-headers-10`,
  January 2026.
  <https://datatracker.ietf.org/doc/review-ietf-httpapi-ratelimit-headers-10-httpdir-early-pardue-2026-01-16/>
- OpenTelemetry, *Semantic conventions for HTTP spans*.
  <https://opentelemetry.io/docs/specs/semconv/http/http-spans/>
- OWASP, *API4:2023 Unrestricted Resource Consumption*.
  <https://api-security.owasp.org/editions/2023/en/0xa4-unrestricted-resource-consumption/>
- OWASP, *WSTG-APIT-06 API Rate Limiting and Resource Consumption*.
  <https://wstg.owasp.org/latest/16-API_Testing/06-API_Rate_Limiting_and_Resource_Consumption/>
- Kong Gateway changelog, 3.16.0.2, November 2026.
  <https://developer.konghq.com/gateway/changelog/>
- Kong security advisory CVE-2026-92545.
  <https://developer.konghq.com/support/security/security-advisory-cve-2026-92545/>
- Envoy Gateway v1.10 release announcement, November 2026.
  <https://gateway.envoyproxy.io/news/releases/v1.10/>
- Traefik v3.8 release, November 2026.
  <https://github.com/traefik/traefik/releases/tag/v3.8.0>
- Traefik JWT middleware documentation (Hub feature).
  <https://doc.traefik.io/traefik/master/reference/routing-configuration/http/middlewares/jwt/>
