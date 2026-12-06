# Agent Operating Guide

This repository is maintained with AI agents doing most implementation work
while a human owner sets risk boundaries and reviews the result. Read this file
before changing code.

## Read first

- `README.md` — behavior, configuration, and endpoints.
- `EVALS.md` — capability and regression eval catalog.
- `RESEARCH.md` — dated external evidence and ranked next moves.
- `CONTRIBUTING.md` — branch, commit, PR, and release conventions.
- `DESIGN.md` — visual system for the future control plane.

## Commands

| Task | Command |
|------|---------|
| Install | `pip install -e ".[dev]"` |
| Capability evals | `make eval` |
| Full regression | `make test` |
| Lint / format check | `make lint` / `make format-check` |
| Full CI gate | `make ci` |
| Run gateway | `make run` |
| Run sample upstream | `make run-upstream` |

If `make` is unavailable, run the underlying `python -m pytest` and
`python -m ruff` commands directly.

## Definition of done

A change is complete only when all of the following are true:

1. The relevant capability eval in `EVALS.md` passes.
2. The full regression suite passes (`make test`).
3. `ruff check` and `ruff format --check` pass.
4. Behavior, configuration, and endpoint changes are documented.
5. Auth, cache-isolation, throttle, retry, and readiness invariants hold.
6. No secrets, debug artifacts, or new warnings are introduced.

If a change cannot meet one of these, stop and report the exception instead of
weakening the gate.

## Eval-first loop

1. **Define** the capability eval and the regression eval before editing.
2. **Baseline** current behavior and capture the failure signature.
3. **Implement** the smallest change that satisfies the eval.
4. **Re-run** the capability eval, then the full regression suite.
5. **Record** the delta in `EVALS.md` when the catalog or baseline changes.

A bug fix starts with a failing eval. A feature starts with a capability eval
that expresses the user-visible promise. Do not edit an eval to make a change
pass unless the promise itself changed.

## Task decomposition

Use the 15-minute unit rule. Each unit should:

- be independently verifiable;
- carry one dominant risk;
- have a clear done condition.

Example units for this repository:

1. Write a failing capability eval for the promise.
2. Fix the smallest code path that violates it.
3. Add regression coverage for the edge case.
4. Update docs and the eval catalog.
5. Run the full CI gate.

Keep tightly coupled units in one session. Start a fresh session after a phase
transition (for example, moving from cache semantics to auth policy) so stale
assumptions do not carry over.

## Model routing

Route by dominant risk, not by habit:

| Tier | Use for |
|------|---------|
| Fast/small | Classification, boilerplate, narrow single-file edits, test renames |
| Standard | Feature implementation, refactors, multi-test changes |
| Deep-reasoning | Architecture, root-cause analysis, auth/security invariants, multi-file concurrency |

Escalate only when the lower tier fails with a specific reasoning gap. Do not
escalate to compensate for a missing eval or unclear requirements.

## Review focus

Review AI-generated changes for:

- **Invariants** — cache identity, method/URL keying, auth exemptions, retry idempotence.
- **Edge cases** — empty identity, missing headers, expired tokens, zero upstreams, timeouts.
- **Error boundaries** — upstream failures map to 502/504 and never crash the gateway.
- **Security** — no cross-client cache leakage, no token logging, no default-secret assumptions.
- **Coupling and rollout** — in-memory state resets on restart; config changes stay backward compatible.
- **Tests** — the capability eval proves the promise; regression tests prove nothing else broke.

Do not spend review time on formatting or import order; `ruff` enforces those.

## Repository invariants

- Protected routes require a valid JWT unless explicitly exempt.
- Exempt paths are exactly the configured set; do not widen defaults casually.
- Cached responses are scoped by method, URL, content negotiation, and client
  identity (`Authorization`, or the configured API-key header when no bearer
  token is present).
- Throttling is per client key and returns `X-RateLimit-*` plus `Retry-After`
  on 429.
- Retries apply only to configured idempotent methods and statuses.
- A 5xx feeds the circuit breaker; `/ready` returns 503 when no upstream is
  available.
- Admin routes require `X-Admin-Token` when `ADMIN_TOKEN` is configured.
- Support Python 3.9+ and aiohttp's typed `web.AppKey` state pattern.

## Cost and run log

Record each non-trivial run:

| Date | Task | Model tier | Tokens (est.) | Retries | Wall clock | Result |
|------|------|------------|---------------|---------|------------|--------|
| — | — | — | — | — | — | — |

If token counts are not exposed by the harness, write `n/a`; never invent
telemetry. Keep the log in the PR description or handoff note, not in the
repository history.

## Session handoff

Before ending a session, record:

- current eval status and any failing signature;
- branch and commit;
- the next smallest unit;
- assumptions that need human confirmation.
