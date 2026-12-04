# Plans and provider upgrades

## Plans

```sh
terraform plan -out=plan.bin
terraform show -json plan.bin > plan.json
```

Open `plan.json` to see what would change before applying it, including drift. For new
resources, dependencies that run only through `local` values are not recorded in a plan.

## Provider or version upgrades

**Before upgrading,** run `terraform plan` with the new provider or version and open its
JSON. Risk flags apply to it.

**After upgrading,** compare the state from before with one written by the new provider:

![An AWS provider upgrade comparison](images/upgrade.png)

- `+name` and `-name`: an attribute only one side has
- `(schema version)`: the provider changed how the resource is stored
- `(moved to …)` and `(moved from …)`: the same module, name and IDs under another type.
  This is a guess; a rename that also changes them shows as a removal and an addition.

State files do not record provider versions.

The **Try a provider upgrade** example is hand-written and loosely follows the AWS
provider 4.0 and 5.0 upgrade guides. It is not a migration reference.
