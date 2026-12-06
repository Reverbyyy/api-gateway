# api-gateway

> Async HTTP reverse proxy / API gateway with load balancing, response caching, JWT authentication, and rate limiting.

[![CI](https://github.com/Reverbyyy/api-gateway/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Reverbyyy/api-gateway/actions/workflows/ci.yml)
[![PyPI](https://badge.fury.io/py/api-gateway.svg)](https://pypi.org/project/api-gateway/)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Code style: ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Tests: 17 passing](https://img.shields.io/badge/tests-17%20passing-brightgreen.svg)](https://github.com/Reverbyyy/api-gateway/actions)

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| ⚖️ **Load balancing** | Round-robin, least-connections, or random selection across multiple upstreams |
| 🗄️ **Response caching** | In-memory TTL cache with LRU eviction for cacheable GET responses |
| 🔐 **JWT authentication** | `Authorization: Bearer <token>` validation with configurable exempt paths |
| 🚦 **Request throttling** | Per-client token bucket rate limiting (keyed by API key or client IP) |
| 🛡️ **Resilience** | Timeouts, 502/504 error mapping, `X-Forwarded-*` headers |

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
Client ──► Gateway ──┬─► Upstream A (round-robin)
                     ├─► Upstream B
                     └─► Upstream C

Middleware (outer → inner):
  Throttling → JWT Auth → Proxy Handler (cache → balance → forward)
```

---

## ⚙️ Configuration

All settings are configurable via environment variables:

| Variable | Default | Meaning |
|----------|---------|---------|
| `HOST` | `0.0.0.0` | Bind address |
| `PORT` | `8080` | Bind port |
| `UPSTREAMS` | `http://127.0.0.1:9001` | Comma-separated backend URLs |
| `LB_STRATEGY` | `round_robin` | `round_robin`, `least_connections`, or `random` |
| `JWT_SECRET` | `change-me-in-production` | HMAC secret for token validation |
| `JWT_ALGORITHM` | `HS256` | JWT algorithm |
| `JWT_REQUIRED` | `true` | Enforce authentication globally |
| `JWT_EXEMPT_PATHS` | `/health,/ready,/docs` | Paths that skip auth |
| `CACHE_ENABLED` | `true` | Enable response caching |
| `CACHE_TTL` | `60` | Cache TTL in seconds |
| `CACHE_MAX_SIZE` | `1000` | Max cached responses (LRU eviction) |
| `THROTTLE_ENABLED` | `true` | Enable rate limiting |
| `THROTTLE_REQUESTS` | `100` | Requests per window |
| `THROTTLE_WINDOW` | `60` | Window in seconds |
| `THROTTLE_KEY_HEADER` | `X-API-Key` | Header used to identify clients |
| `REQUEST_TIMEOUT` | `30` | Upstream timeout (seconds) |
| `LOG_LEVEL` | `INFO` | Logging level |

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
make install   # install package + dev dependencies
make lint      # run ruff lint
make format    # auto-format code
make test      # run pytest suite
make ci        # run lint + format check + tests
make run       # start the gateway
make run-upstream  # start the sample upstream
make clean     # remove cache and build artifacts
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
pytest
```

**17 tests passing** across auth, cache, load balancing, proxy, and throttle modules.

CI runs on every push and pull request across Python 3.9–3.13 via GitHub Actions.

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

Responses include `X-Cache`, `X-Upstream`, and `X-Proxy-Latency-MS` headers.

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
