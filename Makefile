.PHONY: install vendor run test e2e lint docs screenshots build clean

install:
	uv sync

vendor:
	uv run python scripts/vendor.py

e2e: vendor
	uv run --group e2e pytest -o addopts= tests/e2e

run: vendor
	uv run terraform-state-visualizer

test:
	uv run pytest

lint:
	uv run ruff check
	uv run ruff format --check

docs:
	uv run --only-group docs sphinx-build -W -d build/doctrees docs build/docs

screenshots: vendor
	uv run --group e2e python scripts/screenshots.py

build: vendor
	uv build

clean:
	rm -rf build dist .pytest_cache .ruff_cache
