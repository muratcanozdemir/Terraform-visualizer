# Privacy and verification

## Your files

The app is a static site. The Python parser runs in your browser through Pyodide, and
files are not uploaded. D3 and Pyodide are served from the site itself, and the page's
content security policy blocks connections to other origins.

Attribute values are read to compare and to judge risk, but are not shown or exported.
Resource addresses and attribute names are, and can be sensitive.

## Verifying a release

Releases after 0.3.0 are built and published by the repository's CI with signed provenance.
0.3.0 and earlier have none.

```sh
gh attestation verify terraform_state_visualizer-*.whl --repo muratcanozdemir/Terraform-visualizer
```

PyPI also shows the publishing workflow and commit on each file's page.

## Third-party code

Releases and the hosted site include [D3](https://github.com/d3/d3) (ISC licence) and
[Pyodide](https://github.com/pyodide/pyodide) (MPL-2.0), unmodified.
