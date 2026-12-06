# Contributing to api-gateway

Thank you for considering contributing to **api-gateway**! This project is an
asynchronous HTTP reverse proxy / API gateway built with [aiohttp](https://docs.aiohttp.org/).

## Branching model

This project uses **GitHub Flow**:

- `main` is always deployable and is treated as protected.
- Create a short-lived branch from `main` for every change.
- Open a pull request; merge only after CI passes and the diff has been reviewed.
- Delete the branch after merge.

| Prefix | Use for | Example |
|--------|---------|---------|
| `feature/` | New behavior | `feature/weighted-balancing` |
| `fix/` | Bug fixes | `fix/cache-key-collision` |
| `docs/` | Documentation only | `docs/deployment-guide` |
| `refactor/` | Behavior-preserving changes | `refactor/proxy-middleware` |
| `test/` | Test-only changes | `test/throttle-edge-cases` |
| `chore/` | Tooling, dependencies, config | `chore/bump-aiohttp` |
| `hotfix/` | Urgent production fix | `hotfix/readiness-probe` |

Keep branches short-lived (days, not weeks), rebase them onto `main` often, and
never commit directly to `main` or force-push it.

## How to contribute

### 1. Fork and clone

```bash
git clone https://github.com/<your-username>/api-gateway.git
cd api-gateway
```

### 2. Set up a development environment

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

pip install -e ".[dev]"
```

### 3. Create a branch

```bash
git checkout main
git pull --rebase origin main
git checkout -b feature/your-feature-name
```

### 4. Make your changes

Keep the change focused on one feature or fix. Add tests for new behavior and
update the README, `DESIGN.md`, `RESEARCH.md`, or docstrings when the contract changes.

### 5. Run the checks

```bash
# Fast capability gate:
make eval

# Everything CI runs:
make ci

# Or run the steps directly:
ruff check gateway tests
ruff format --check gateway tests
pytest -m capability -v
pytest -v
```

### 6. Commit

This repository follows [Conventional Commits](https://www.conventionalcommits.org/).
A commit template ships in `.gitmessage`; enable it once per clone:

```bash
git config commit.template .gitmessage
```

Format:

```
<type>(<scope>): <subject>

[optional body]

[optional footer]
```

| Type | Use for |
|------|---------|
| `feat` | New feature |
| `fix` | Bug fix |
| `docs` | Documentation |
| `style` | Formatting only, no behavior change |
| `refactor` | Code change that neither fixes nor adds behavior |
| `test` | Adding or updating tests |
| `chore` | Maintenance, tooling, dependencies |
| `perf` | Performance improvement |
| `ci` | CI/CD changes |
| `revert` | Reverting a previous commit |

Rules:

- Use the imperative mood in the subject: "add retry", not "added retry".
- Keep the subject at 50 characters or fewer and omit the trailing period.
- Use the body to explain **why**, not what the diff already shows. Wrap at 72.
- Reference issues in the footer, for example `Closes #123`.

Example:

```
fix(cache): include query string in the cache key

Two requests for /api/orders?page=2 shared an entry, so the second
client received the first page. The key now includes the sorted query.

Closes #42
```

### 7. Push and open a pull request

```bash
git push -u origin feature/your-feature-name
```

Use the same conventional format for the PR title:

```
<type>(<scope>): <description>
```

Fill in the pull request template. Keep PRs focused and under roughly 500
changed lines where practical; split large work into reviewable slices. Draft
PRs are welcome for early feedback.

### 8. Review and merge

- CI must pass on every supported Python version (3.9–3.13).
- At least one reviewer must approve. For solo maintenance, a self-review and a
  green CI run are the minimum.
- Default to **Create a merge commit** so the PR boundary and attribution are
  preserved. Squash only when the intermediate commits are noise.
- Rebase your branch if `main` moved; never rebase `main` itself.
- Delete the branch after merge.

## Keeping your branch current

```bash
git fetch origin
git rebase origin/main

# Only for your own PR branch:
git push --force-with-lease origin feature/your-feature-name
```

Rebase local or personal branches. Do **not** rebase branches that others have
based work on, protected branches, or commits already merged.

## Resolving conflicts

```bash
git fetch origin
git rebase origin/main

# Edit the conflicted files and remove the conflict markers:
# <<<<<<< HEAD
# =======
# >>>>>>> origin/main

git add <resolved-files>
git rebase --continue

# To abandon the rebase instead:
git rebase --abort
```

Prevent conflicts by keeping branches small, rebasing frequently, and
coordinating before editing shared files such as `gateway/config.py` or
`gateway/proxy.py`.

## Releases

Versions follow [Semantic Versioning](https://semver.org/): `MAJOR.MINOR.PATCH`.
The version lives in `pyproject.toml`. Tag releases from `main` only after CI is
green:

```bash
git tag -a v0.2.0 -m "Release v0.2.0"
git push origin v0.2.0
```

Generate the changelog from commit history:

```bash
git log v0.1.0..v0.2.0 --oneline --no-merges
```

## Code style

- Follow [PEP 8](https://peps.python.org/pep-0008/).
- Use type hints on all public functions.
- Keep docstrings in [numpydoc](https://numpydoc.readthedocs.io/) style.
- Run `ruff check` and `ruff format` before submitting.

## Reporting issues

Use the GitHub issue tracker. Include:
- Python version
- aiohttp version
- Steps to reproduce
- Expected vs actual behavior

## License

By contributing, you agree that your contributions will be licensed under the MIT License.
