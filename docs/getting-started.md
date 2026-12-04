# Getting started

## In the browser

Open the [app](https://muratcanozdemir.github.io/Terraform-visualizer/) and pick a file,
or try one of the examples.

![Start screen](images/start.png)

You can open:

- a state file (`.tfstate`, format version 4)
- plan JSON, from `terraform show -json plan.out`
- a graph file written by [`preprocess`](large-states.md)

For remote state:

```sh
terraform state pull > my.tfstate
```

Delete the file afterwards: state can contain secrets.

## On your own machine

```sh
uvx terraform-state-visualizer            # serves http://127.0.0.1:8000
uvx terraform-state-visualizer --port 9000
```

`pip install terraform-state-visualizer` works too. Python 3.12 or newer is required.

## Starting over

Click the title at the top left. It drops the loaded files and returns to the start screen.
