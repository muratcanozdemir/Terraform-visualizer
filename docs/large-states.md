# Large states

The page processes files in a background worker that you can cancel, but very large files
can exceed the browser's memory. Preprocess those locally:

```sh
uvx terraform-state-visualizer preprocess prod.tfstate -o prod.graph.json
uvx terraform-state-visualizer preprocess old.tfstate new.tfstate -o drift.graph.json
terraform state pull | uvx terraform-state-visualizer preprocess - -o prod.graph.json
```

Then open the graph file in the page.

State is read one resource at a time. Comparing two states needs more memory, as every
attribute is kept for comparison. Plan JSON is also accepted, and read whole.

The graph file holds resource addresses, dependencies, changed attribute names and risk
labels, but no attribute values. Addresses can still be sensitive.
