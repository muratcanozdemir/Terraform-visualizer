# Risk flags

Flags are hints to direct a review, **not a safety check**. No flag does not mean safe.
The rules know common AWS attribute names; other providers mostly get type-based flags.
Only the labels are shown, never the values behind them.

| Flag | Raised when |
|---|---|
| `data loss` | A database, bucket, disk, key or similar is removed or replaced |
| `exposed to internet` | An inbound rule opens to everyone, or something becomes public |
| `public access unblocked` | An S3 public access block is removed or turned off |
| `wildcard permissions` | A policy starts allowing every action, or anyone |
| `encryption off` | Encryption or key rotation is disabled |
| `protection off` | Deletion protection is removed, or final snapshots are skipped |
| `retention reduced` | Backups or logs are kept for less time |
| `replacement` | A resource is destroyed and created again |
| `moved: check import` | A resource seems to continue under another type |
| `access` | Any change to security groups, IAM, firewalls and the like |
| `argument removed` | An attribute that was there is gone |
| `schema change` | The provider stores the resource differently |
