# Terraform State Visualizer

Draws the resource dependency graph of a Terraform state file (format v4).

It is a static site: the Python parser runs in your browser through Pyodide, and the
state file is not uploaded anywhere. D3 and Pyodide are served from the site itself, so
the page contacts no other origin. They are not kept in git: `make vendor` downloads them
and checks their hashes.

## Use

Choose a `.tfstate` file. For remote state, run `terraform state pull > my.tfstate`
first, and delete the file afterwards: it can contain secrets.

## Views

- **Overview and drill-down:** modules are single boxes; click one to open it.
- **Layered flow, graph, dependency matrix:** three views of the same level. The first
  two hide dependencies already implied by a longer path unless you untick the box.
- **Drift diff:** choose an older state, then a newer one under "Compare with".
- **Plan:** choose the output of `terraform show -json plan.out`. Dependencies of
  resources that do not exist yet are not drawn.

Large states: a level with more than 300 nodes is grouped by resource type, and
"Find resource" jumps to any resource and its direct neighbours. Processing runs in a
background worker and can be cancelled. Very large files can still exceed the browser's
memory.

### States too large for the browser

Preprocess them locally, with ordinary Python rather than WebAssembly. The command reads
the state one resource at a time and writes a small graph file to open in the page.
Comparing two states needs more memory, as it keeps a hash of every attribute.:

    uvx terraform-state-visualizer preprocess prod.tfstate -o prod.graph.json
    uvx terraform-state-visualizer preprocess old.tfstate new.tfstate -o drift.graph.json
    terraform state pull | uvx terraform-state-visualizer preprocess - -o prod.graph.json

The graph file holds resource addresses, dependencies and changed attribute names, but
no attribute values. Addresses can still be sensitive. Plan files are not supported by
this command.

Diffs list the names of changed attributes, never their values. The example states are
fictitious; regenerate them with `uv run python scripts/make_examples.py`.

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

## Third-party code

Releases and the hosted site include [D3](https://github.com/d3/d3) (ISC licence) and
[Pyodide](https://github.com/pyodide/pyodide) (MPL-2.0), unmodified.
