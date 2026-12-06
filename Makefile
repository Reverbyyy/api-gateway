.PHONY: install test eval lint format clean run

# Python interpreter
PY ?= python

# Install the package in editable mode with dev dependencies
install:
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -e ".[dev]"

# Run the test suite
test:
	$(PY) -m pytest -v

# Run the end-to-end capability evals
eval:
	$(PY) -m pytest -m capability -v

# Lint the codebase
lint:
	$(PY) -m ruff check gateway tests

# Check formatting
format-check:
	$(PY) -m ruff format --check gateway tests

# Format the codebase
format:
	$(PY) -m ruff format gateway tests

# Run lint + format check + tests
ci: lint format-check test

# Clean cache and build artifacts
clean:
	$(PY) -m find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	$(PY) -m find . -type d -name "*.egg-info" -exec rm -rf {} + 2>/dev/null || true
	$(PY) -m find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	$(PY) -m find . -type d -name build -exec rm -rf {} + 2>/dev/null || true
	$(PY) -m find . -type d -name dist -exec rm -rf {} + 2>/dev/null || true
	del /S /Q .coverage 2>nul || true
	rmdir /S /Q .tox 2>nul || true

# Start the sample upstream
run-upstream:
	$(PY) examples/upstream.py

# Start the gateway
run:
	$(PY) -m gateway.main

# Start both upstream and gateway (Windows PowerShell)
# Usage: make run-all
run-all:
	@echo "Start upstream in one terminal: make run-upstream"
	@echo "Start gateway in another:     make run"
