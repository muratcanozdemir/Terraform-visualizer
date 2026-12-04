# Terraform State Visualizer

See what is in a Terraform state, what changed between two of them, and what a plan is
about to do. It runs in your browser, and your files are not uploaded.

**[Open the app](https://muratcanozdemir.github.io/Terraform-visualizer/)** ·
**[Documentation](https://muratcanozdemir.github.io/Terraform-visualizer/docs/)**

![Module overview](https://raw.githubusercontent.com/muratcanozdemir/Terraform-visualizer/main/docs/images/map.png)

- Drill into modules; view them as a flow, graph or dependency matrix
- Compare two states, or read a plan, with risk flags and blast radius
- Check for drift in CI

![Changes with risk flags](https://raw.githubusercontent.com/muratcanozdemir/Terraform-visualizer/main/docs/images/changes.png)

## Run it locally

```sh
uvx terraform-state-visualizer                          # the app on http://127.0.0.1:8000
uvx terraform-state-visualizer drift plan.json          # drift check
uvx terraform-state-visualizer preprocess prod.tfstate -o prod.graph.json
```

State and plan files can contain secrets. Handle them accordingly.

## License

[MIT](https://github.com/muratcanozdemir/Terraform-visualizer/blob/main/LICENSE)

Versions 0.1.0 to 0.3.1 were published without a license file. They may also be
used under the MIT License.
