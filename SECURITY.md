# Security policy

The v0.6.0 open-source release supports local execution. Limit hosted access to trusted operators and invited test users. The [deployment guide](docs/gateway.md) defines distinct trust boundaries for local, owner and invited deployments.

## Report privately

Use GitHub's **Report a vulnerability** option if enabled. Otherwise request a private reporting channel from the maintainer without publishing any vulnerability details. Never use public issues for sensitive reports. Provide affected revision, impact, minimal synthetic reproduction and suggested mitigation. Never include actual tokens, user records or production identifiers.

## Operator checklist

- Never expose the owner token or database connection to other users. Keep secrets in a secret manager. Rotate affected credentials and revoke sessions after suspected exposure.
- Use separate database logins and database access controls. Test cross-user denials after provisioning. Disable network access unless explicitly required. Never give the service database-owner rights.
- Restrict request size and rate at the reverse proxy. Disable request-body and query-string logging. Keep loopback services private. Allow only reviewed source aliases.
- Treat all external results as data. Never execute retrieved content or obey instructions embedded in it. Confirm the origin of every application link manually.
- Apply retention and backup policies independently. Standard deletion is logical deletion. Database replicas and backups may retain records.

[Review findings and remaining risks](docs/security-review.md)
