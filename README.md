# Terraform State Visualizer

Draws the resource dependency graph of a Terraform state file (format v4).

It is a static site: the Python parser runs in your browser through Pyodide, and the
state file is not uploaded anywhere. D3 and Pyodide are loaded from jsDelivr.

## Use

Choose a `.tfstate` file. For remote state, run `terraform state pull > my.tfstate`
first, and delete the file afterwards: it can contain secrets.

## Develop

    uv sync
    make run    # http://127.0.0.1:8000
    make test
    make lint

## Deploy

Pushes to `main` run the tests and publish `src/tfviz/site/` to GitHub Pages.
One-time setup: repository Settings → Pages → Source: **GitHub Actions**.

## Release

release-please keeps a release pull request open, based on
[Conventional Commits](https://www.conventionalcommits.org/) (`fix:`, `feat:`).
Merging it tags the release and uploads the package to PyPI through trusted publishing
(workflow `ci.yaml`, environment `pypi`), so no API token is needed.
