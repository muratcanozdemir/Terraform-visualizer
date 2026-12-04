# Comparing two states

1. Open the older state.
2. Press **Open another**, then **Add newer state**.

The **Changes** tab lists every difference. Filter it, sort it, or download it as Markdown.

![The changes tab](images/changes.png)

| Status | Meaning |
|---|---|
| added, removed | Only in the newer, or only in the older state |
| changed | Same resource, different attributes or dependencies |
| replaced | An instance has a new ID under the same schema version |

Plans have one more, **drifted**: changed outside Terraform.

Attribute names are listed, never their values.
