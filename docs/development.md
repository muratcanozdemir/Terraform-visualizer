# Development

```sh
uv sync
make run          # http://127.0.0.1:8000
make test
make lint
make e2e          # browser tests; needs: uv run --group e2e playwright install chromium
make docs         # build/docs/index.html
make screenshots  # refresh docs/images
```

D3 and Pyodide are not kept in git. `make vendor` downloads them and checks their hashes.
The example states are fictitious; regenerate them with
`uv run python scripts/make_examples.py`.

## Deploy

Pushes to `main` run the tests and publish the app, with these pages under `/docs/`, to
GitHub Pages. One-time setup: repository Settings → Pages → Source: **GitHub Actions**.

## Release

release-please keeps a release pull request open, based on
[Conventional Commits](https://www.conventionalcommits.org/) (`fix:`, `feat:`). Merging it
tags the release and publishes to PyPI through trusted publishing (workflow `ci.yaml`,
environment `pypi`), so no API token is needed.
