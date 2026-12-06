# api-gateway

> Async HTTP reverse proxy / API gateway with load balancing, response caching, JWT authentication, rate limiting, retries, and circuit breaking.

[![CI](https://github.com/Reverbyyy/api-gateway/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Reverbyyy/api-gateway/actions/workflows/ci.yml)
[![PyPI](https://badge.fury.io/py/api-gateway.svg)](https://pypi.org/project/api-gateway/)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Code style: ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Tests: 59 passing](https://img.shields.io/badge/tests-59%20passing-brightgreen.svg)](https://github.com/Reverbyyy/api-gateway/actions)

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| ⚖️ **Load balancing** | Round-robin, smooth weighted round-robin, least-connections, random, and consistent-hash (sticky) selection |
| 🗄️ **Response caching** | TTL + LRU cache for cacheable GETs, scoped by verified JWT subject or client identity, honouring upstream `Cache-Control: max-age`, skipping `Set-Cookie` responses |
| 🔐 **JWT authentication** | `Authorization: Bearer <token>` validation with configurable exempt paths |
| 🚦 **Request throttling** | Per-client token bucket keyed by verified JWT subject (falling back to API key or IP), with standard `X-RateLimit-*` response headers |
| 🛡️ **Resilience** | Per-upstream circuit breaker, health-aware routing, retries with exponential backoff, timeouts, 502/504 mapping |
| 🩺 **Health probes** | Optional background checks against each upstream's health endpoint |
| 📊 **Observability** | Prometheus-style `/metrics`, access logging, and `X-Request-ID` propagation |
| 🧰 **Admin API** | Cache stats/flush and upstream health snapshots behind an optional admin token |

---

## 🚀 Quick start

### 1. Clone & install

```bash
git clone https://github.com/Reverbyyy/api-gateway.git
cd api-gateway

python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

pip install -e ".[dev]"
```

### 2. Run the gateway

```bash
# Start the sample upstream (echoes request info)
python examples/upstream.py   # listens on :9001

# In another terminal, start the gateway
python -m gateway.main        # listens on :8080
```

### 3. Test it

```bash
# Health check (no auth required)
curl -i http://localhost:8080/health

# Proxied request with JWT
curl -i http://localhost:8080/api/users \
  -H "Authorization: Bearer <YOUR_JWT_TOKEN>"
```

---

## 🏗️ Architecture

```
Client ──► Gateway ──┬─► Upstream A
                     ├─► Upstream B
                     └─► Upstream C

Middleware (outer → inner):
  Access log → JWT auth → Proxy handler
                             ├─ throttle
                             ├─ cache lookup
                             ├─ circuit breaker / health-aware selection
                             ├─ load balancer (+ retries with backoff)
                             └─ forward / cache store
```

---

## 🔌 Endpoints

| Path | Methods | Auth | Purpose |
|------|---------|------|---------|
| `/health` | GET | exempt | Liveness probe |
| `/ready` | GET | exempt | Readiness: 503 when no upstream is available |
| `/metrics` | GET | exempt | Prometheus text exposition |
| `/admin/cache` | GET | exempt + admin token | Cache statistics |
| `/admin/cache/flush` | POST | exempt + admin token | Clear the response cache |
| `/admin/upstreams` | GET | exempt + admin token | Circuit-breaker/health snapshot |
| `/{tail:.*}` | * | JWT | Reverse proxy catch-all |

Admin routes require `X-Admin-Token: <ADMIN_TOKEN>` when `ADMIN_TOKEN` is set.

### Response headers added by the gateway

| Header | Meaning |
|--------|---------|
| `X-Request-ID` | Gateway request id (propagated upstream and echoed back) |
| `X-Cache` | `HIT` when served from cache, `MISS` otherwise |
| `X-Upstream` | Selected upstream URL, or `cache` on a hit |
| `X-Proxy-Latency-MS` | Gateway processing time in milliseconds |
| `X-RateLimit-Limit` / `-Remaining` / `-Reset` | Token bucket state for the client |
| `X-Forwarded-For` / `-Proto` / `-Host` | Forwarded client context |
| `Via` | `1.1 api-gateway` |

---

## ⚙️ Configuration

All settings are configurable via environment variables:

| Variable | Default | Meaning |
|----------|---------|---------|
| `HOST` | `0.0.0.0` | Bind address |
| `PORT` | `8080` | Bind port |
| `UPSTREAMS` | `http://127.0.0.1:9001` | Comma-separated backend URLs |
| `LB_STRATEGY` | `round_robin` | `round_robin`, `weighted_round_robin`, `least_connections`, `random`, `consistent_hash` |
| `JWT_SECRET` | `change-me-in-production` | HMAC secret for token validation |
| `JWT_ALGORITHM` | `HS256` | JWT algorithm |
| `JWT_REQUIRED` | `true` | Enforce authentication globally |
| `JWT_EXEMPT_PATHS` | `/health,/ready,/docs,/metrics,/admin/` | Paths that skip auth |
| `CACHE_ENABLED` | `true` | Enable response caching |
| `CACHE_TTL` | `60` | Cache TTL ceiling in seconds |
| `CACHE_MAX_SIZE` | `1000` | Max cached responses (LRU eviction) |
| `CACHE_RESPECT_MAX_AGE` | `true` | Honour upstream `Cache-Control: max-age` |
| `THROTTLE_ENABLED` | `true` | Enable rate limiting |
| `THROTTLE_REQUESTS` | `100` | Requests per window |
| `THROTTLE_WINDOW` | `60` | Window in seconds |
| `THROTTLE_KEY_HEADER` | `X-API-Key` | Fallback client identity when no verified JWT subject is present; also scopes cached responses |
| `REQUEST_TIMEOUT` | `30` | Upstream timeout (seconds) |
| `REQUEST_ID_HEADER` | `X-Request-ID` | Header used to propagate request ids |
| `METRICS_ENABLED` | `true` | Serve `/metrics` |
| `ACCESS_LOG_ENABLED` | `true` | Log one line per request |
| `ADMIN_ENABLED` | `true` | Register admin routes |
| `ADMIN_TOKEN` | *(empty)* | Require `X-Admin-Token` on admin routes when set |
| `RETRY_ATTEMPTS` | `0` | Extra attempts after the first (0 = disabled) |
| `RETRY_BACKOFF` | `0.1` | Base backoff seconds, doubled each attempt |
| `RETRY_METHODS` | `GET,HEAD,OPTIONS` | Methods eligible for retries |
| `RETRY_STATUSES` | `502,503,504` | Upstream statuses that trigger a retry |
| `CIRCUIT_BREAKER_ENABLED` | `true` | Open circuits for failing upstreams |
| `CIRCUIT_BREAKER_THRESHOLD` | `5` | Consecutive failures before opening |
| `CIRCUIT_BREAKER_COOLDOWN` | `30` | Seconds before a half-open probe |
| `HEALTH_CHECK_ENABLED` | `false` | Run background health probes |
| `HEALTH_CHECK_INTERVAL` | `10` | Seconds between probe rounds |
| `HEALTH_CHECK_PATH` | `/health` | Path polled on each upstream |
| `HEALTH_CHECK_TIMEOUT` | `3` | Per-probe timeout (seconds) |
| `LOG_LEVEL` | `INFO` | Logging level |

### Load balancing strategies

| Strategy | Behaviour |
|----------|-----------|
| `round_robin` | Even rotation across upstreams |
| `weighted_round_robin` | Smooth weighted rotation honouring `Upstream.weight` |
| `least_connections` | Fewest in-flight requests wins |
| `random` | Uniform random choice |
| `consistent_hash` | Sticky selection by client identity/IP; minimal remapping when upstreams change |

### Resilience model

- Transport/timeout failures are mapped to `502`/`504`.
- `5xx` responses and connection errors feed the per-upstream circuit breaker.
- Open circuits are skipped; after the cooldown a half-open probe is allowed.
- Retries use exponential backoff and exclude already-tried upstreams when an
  alternative is healthy.
- `/ready` returns `503` when every upstream circuit is open.

---

## 📊 Metrics & admin examples

```bash
curl -s http://localhost:8080/metrics

curl -s http://localhost:8080/admin/cache
curl -s -X POST http://localhost:8080/admin/cache/flush
curl -s http://localhost:8080/admin/upstreams
```

When `ADMIN_TOKEN` is set:

```bash
curl -s http://localhost:8080/admin/cache -H "X-Admin-Token: $ADMIN_TOKEN"
```

---

## 🐳 Docker

```bash
docker compose up --build
```

The gateway is available at `http://localhost:8080`, proxying to the sample upstream at `:9001`.

---

## 🛠️ Development

Use the provided `Makefile` for common tasks:

```bash
make install       # install package + dev dependencies
make lint          # run ruff lint
make format        # auto-format code
make format-check  # verify formatting
make test          # run pytest suite
make eval          # run capability evals
make ci            # run lint + format check + tests
make run           # start the gateway
make run-upstream  # start the sample upstream
make clean         # remove cache and build artifacts
```

Or run commands directly:

```bash
pip install -e ".[dev]"
pytest -v
ruff check gateway tests
ruff format gateway tests
```

---

## 🧪 Testing

```bash
pytest -m capability -v   # end-to-end capability evals
pytest                    # full regression suite
```

**59 tests passing**: 54 module tests plus 5 end-to-end capability evals covering auth boundaries, cache isolation, throttling, throttle identity, and the admin guard. See [`EVALS.md`](EVALS.md) for the catalog and baseline, and [`RESEARCH.md`](RESEARCH.md) for the dated comparison of current gateway practice and ranked next moves.

CI runs the capability evals and the full suite on every push and pull request across Python 3.9–3.13 via GitHub Actions.

Agent contributors should read [`AGENTS.md`](AGENTS.md) before changing code.

---

## 📖 Examples

### Generate and use a JWT

```bash
python - <<'EOF'
import jwt
token = jwt.encode({"sub": "alice", "role": "admin"}, "dev-secret-change-me", algorithm="HS256")
print(token)
EOF

curl -i http://localhost:8080/api/users \
  -H "Authorization: Bearer <PASTE_TOKEN>"
```

### Observe caching and load balancing

```bash
# Cache miss → upstream
curl -i http://localhost:8080/api/data
# Cache hit → served from gateway cache
curl -i http://localhost:8080/api/data
```

Responses include `X-Cache`, `X-Upstream`, `X-Proxy-Latency-MS`, and `X-Request-ID`.

---

## 🎨 Design system

The repository ships a dark-first visual system for the future admin console:

| File | Purpose |
|------|---------|
| [`DESIGN.md`](DESIGN.md) | Principles, foundations, component specs, accessibility, and anti-slop guardrails |
| [`design-tokens.json`](design-tokens.json) | Semantic tokens for both the dark and light themes |
| [`design-preview.html`](design-preview.html) | Self-contained interactive reference — open it directly in a browser, no build step |

The preview includes live theme switching, token readouts, and working component demos. It uses representative gateway data and is not wired to a running instance. Both themes pass WCAG AA (lowest text pair 5.01:1).

---

## 📄 License

MIT — see [LICENSE](LICENSE).

---

## 🤝 Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for how to submit pull requests, and
[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) for our community standards.

---

<div align="center">
  <b>api-gateway</b> — built with <a href="https://docs.aiohttp.org/">aiohttp</a>
</div>
