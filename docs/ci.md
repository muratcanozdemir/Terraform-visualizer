# Drift check in CI

```sh
terraform plan -out=plan.bin
terraform show -json plan.bin > plan.json
uvx terraform-state-visualizer drift plan.json -o drift.md
```

| `--fail-on` | Fails when |
|---|---|
| `drift` (default) | Something changed outside Terraform |
| `changes` | The plan has any change |
| `risk` | Any change has a [risk flag](risk.md) |
| `never` | Never |

Exit status: `0` passed, `2` failed the check, `1` could not read the plan.

## GitHub Actions

```yaml
- run: uvx terraform-state-visualizer drift plan.json -o drift.md
- if: always() && hashFiles('drift.md') != ''
  run: cat drift.md >> "$GITHUB_STEP_SUMMARY"
- if: always() && github.event_name == 'pull_request' && hashFiles('drift.md') != ''
  run: gh pr comment ${{ github.event.pull_request.number }} --body-file drift.md
  env:
    GH_TOKEN: ${{ github.token }}
```

The last step needs `pull-requests: write`. Plan files contain secrets: do not upload them
as artifacts.
