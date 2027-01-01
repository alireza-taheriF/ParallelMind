# Self-hosting and trust boundaries

## Existing owner deployment

For existing installations keep automatic deployment off and use the verified v0.6.0 commit for manual deployment. No production migration is needed. The original gateway retains topk, boards and verify, three original MCP tools and [six additional tools](owner.md), the existing owner bearer and optional owner consent with S256 PKCE. See [pilot setup](../cloud/README.md). Owner-authorized clients share one queue. Do not hand an owner credential to external users.

## Local single-user setup

Install with uv sync --locked. Use a private PM_HOME and run uv run parallelmind start --processes 2 in a foreground terminal. Submit with uv run parallelmind submit examples/range.json, inspect with status ID, then stop. Only numeric ranges use this durable cursor store. The legacy graph API has its own checkpoints. Never expose the loopback service through a public port.

## Separate invited-user pilot

Use a fresh process with no owner secrets, filesystem mounts or production connection. The isolated factory refuses PM_TOKEN, PM_DATABASE_URL and PM_CALLBACK. It does not serve public signup. Configure one to four independently provisioned accounts. Each needs its own PostgreSQL database, non-owner login, unique database name, unpredictable secret of at least 32 ASCII characters and authenticated TLS with sslmode=verify-full or a private Unix socket. Use administrator-managed databases. Do not provision paid resources for these tests.

1. In a fresh cluster, apply cloud/schema.sql per database with the NOLOGIN group created once per cluster. For subsequent databases omit only the group creation. Keep the schema private. Use separate clusters or explicitly REVOKE CONNECT from PUBLIC on every tenant database and grant CONNECT only to the corresponding login. Never reuse the owner cluster or a bypass role. Verify a cross-login fails before accepting traffic.
2. Store PM_INVITES as a secret JSON array of objects with key and dsn fields. Keep it out of chat, logs, shell history and Git. Set RENDER_EXTERNAL_HOSTNAME to the exact public hostname without scheme. Set PM_RETENTION_HOURS from 1 to 168, default 24. Network missions require explicit PM_PUBLIC_BOARDS=1 and are limited to the two legacy boards. Default off.
3. Install the project plus cloud/requirements.txt. Run uvicorn cloud.isolated:create_app --factory --host 127.0.0.1 --workers 1 --no-access-log behind a trusted HTTPS proxy. Enforce a 256,000-byte body ceiling, request timeouts, rate limiting before authentication and no header or body logging. Pass through the expected Host. Do not route traffic until authorization tests pass. The owner Render blueprint does not configure this service.
4. Direct each invited client to /mcp using only its own bearer. The gateway also accepts /missions. Test tools/list, submit an integer topk and poll status. Each identity has one active lease, four queued or active requests, 30 admissions per hour and 60 authenticated HTTP requests per minute per process. Three simultaneous HTTP requests per identity. Independent workers reserve equal capacity. Database pools require up to three connections per identity. Free quotas and service sleep may prevent continuous execution.

Ten MCP tools cover capabilities, submit, status, results, cancel, profile, cache, batch, jobs and research. Last two share the same board workflow. Batch accepts a UUID request_key and a spec with at most six bounded steps, count ≤100,000 and top ≤100. Page with mission_id, offset and budget. The cancellation path fences stored results but may leave a read running. Terminal deletion via cache with delete=true removes the job and its idempotency key. Hourly cleanup runs while awake. Deletion cannot erase provider backups immediately. Request counters reset on restart. Log collection for pm.audit must enable INFO and restrict access. It records account slot, method and status, never bodies.

This is an invited bearer pilot. Existing OAuth does not authenticate independent tenants. Public OAuth identity federation, durable abuse accounting after deletion and restart, key rotation automation, production penetration testing and backup erasure remain launch blockers. Test with bash benchmarks/cloud-test.sh on local PostgreSQL as a non-root user. Never run the test module against an existing database.
