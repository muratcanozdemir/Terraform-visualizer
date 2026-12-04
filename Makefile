.PHONY: install run test lint build clean

install:
	uv sync

run:
	uv run terraform-state-visualizer

test:
	uv run pytest

lint:
	uv run ruff check
	uv run ruff format --check

build:
	uv build

clean:
	rm -rf build dist .pytest_cache .ruff_cache
