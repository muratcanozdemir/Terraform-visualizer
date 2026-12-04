# Terraform State Visualizer

Draws the resource dependency graph of a Terraform state file (format v4).

It is a static site: the Python parser runs in your browser through Pyodide, and the
state file is not uploaded anywhere. D3 and Pyodide are served from the site itself, so
the page contacts no other origin. They are not kept in git: `make vendor` downloads them
and checks their hashes.

## Use

Open a `.tfstate` file. For remote state, run `terraform state pull > my.tfstate`
first, and delete the file afterwards: it can contain secrets.

## Views

- **Overview and drill-down:** modules are single boxes; click one to open it.
- **Layered flow, graph, dependency matrix:** three views of the same level. The first
  two hide dependencies already implied by a longer path unless you turn on **All edges**.
- **Drift diff:** open the older state, press **Open another**, then **Add newer state**.
- **Plan:** choose the output of `terraform show -json plan.out`. Dependencies that run only
  through `local` values are not recorded in it for new resources.

Large states: a level with more than 300 nodes is grouped by resource type, and
"Find resource" jumps to any resource and its direct neighbours. Processing runs in a
background worker and can be cancelled. Very large files can still exceed the browser's
memory.

### Reviewing changes

For a diff or plan, the **Changes** tab lists every change, can be filtered and
sorted, and downloads as Markdown. Click a resource to see its blast radius: everything
that depends on it, by module. **Risk** flags are hints, not a review. From values: `data loss`, `exposed to internet`,
`public access unblocked`, `wildcard permissions`, `encryption off`, `protection off`,
`retention reduced`. From what happened and the resource type: `replacement`,
`moved: check import`, `access`, `argument removed`, `schema change`. Only the labels are
shown, never the values. Rules cover common AWS attribute names; other providers get
mostly the type-based flags. No flag does not mean safe. The graph exports as SVG or PNG.

### Drift check in CI

    terraform plan -out=plan.bin
    terraform show -json plan.bin > plan.json
    uvx terraform-state-visualizer drift plan.json -o drift.md

The exit status is 2 when something changed outside Terraform. Use `--fail-on changes`,
`risk` or `never` to change that. In GitHub Actions:

    - run: uvx terraform-state-visualizer drift plan.json -o drift.md
    - if: always() && hashFiles('drift.md') != ''
      run: cat drift.md >> "$GITHUB_STEP_SUMMARY"
    - if: always() && github.event_name == 'pull_request' && hashFiles('drift.md') != ''
      run: gh pr comment ${{ github.event.pull_request.number }} --body-file drift.md
      env:
        GH_TOKEN: ${{ github.token }}

The last step needs `pull-requests: write`. Plan files contain secrets: do not upload
them as artifacts.

### States too large for the browser

Preprocess them locally, with ordinary Python rather than WebAssembly. The command reads
the state one resource at a time and writes a small graph file to open in the page.
Comparing two states needs more memory, as it keeps a hash of every attribute.:

    uvx terraform-state-visualizer preprocess prod.tfstate -o prod.graph.json
    uvx terraform-state-visualizer preprocess old.tfstate new.tfstate -o drift.graph.json
    terraform state pull | uvx terraform-state-visualizer preprocess - -o prod.graph.json

The graph file holds resource addresses, dependencies and changed attribute names, but
no attribute values. Addresses can still be sensitive. The command also accepts plan
JSON, which it reads whole.

### Provider upgrades

Compare the state from before an upgrade with a state written by the new provider.
`+name` and `-name` are attributes only one side has, `(schema version)` means the
provider changed how the resource is stored, and `(moved to …)` marks a resource that
seems to continue under another type (same module, name and IDs). State files do not
record provider versions. To see what an upgrade *would* do before applying it, open the
JSON of a `terraform plan` run with the new provider instead.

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

## Verifying a release

Releases after 0.3.0 are built and published by this repository's CI with signed
provenance. 0.3.0 and earlier have none. To check a downloaded file:

```sh
gh attestation verify terraform_state_visualizer-*.whl --repo muratcanozdemir/Terraform-visualizer
```

PyPI also shows the publishing workflow and commit on each file's page.
