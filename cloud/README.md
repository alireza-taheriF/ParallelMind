# ParallelMind cloud pilot

The owner app is an opt-in gateway around the 0.6 library. Single owner only. One Render free web service runs a single worker and a stateless Streamable HTTP MCP endpoint. Two independent job feeds can overlap within a mission. The queue admits 50 pending/running jobs and leases one job at a time across instances. No external writes, shell, arbitrary URLs, browser or file access are exposed.

## Deployment

1. Use a dedicated free Supabase project. Run cloud/schema.sql once as database owner. It creates a non-exposed schema and a NOLOGIN group and aborts on name conflicts. Keep the schema out of the Data API.
2. Provision a separate LOGIN role with a unique strong password using a private admin session. Grant it membership in pm_cloud_worker. No owner, service key, BYPASSRLS or migration privileges are needed by the web service. Use the session pooler on port 5432 with the project's pooler host and username ROLE.PROJECT_REF. URL encode the password. Require TLS, preferably sslmode=verify-full with the trusted CA configured.
3. Use render.yaml with a reviewed v0.6.0 checkout. Supply PM_DATABASE_URL only in the service secret settings. Render generates PM_TOKEN. Never put these secrets in chat, a URL, logs or a commit. Use the default Render HTTPS hostname. Manual deploys only. Check /healthz and run an authenticated topk smoke test before attempting web reads.
4. The free service may sleep or restart. Pending work survives in Postgres and resumes on wake. Polling while waiting can wake the service. An expired 150-second lease is reclaimed up to three attempts. Successful external reads may repeat after a crash. No always-on or exactly-once guarantee. Terminal rows are deleted on an hourly sweep after 24 hours while awake. Monitor storage and free quotas.

## Calls

Use an Authorization header with Bearer and the service token. Clients must support custom authorization headers. Optional owner-approved OAuth with PKCE is tested with disposable PostgreSQL. Configure the existing callback only on the owner app. All holders of this token share one queue. Rotate on suspected exposure.

POST /missions accepts a new UUID request_key plus one of the following inputs. Repeat the same key and body for idempotent retries within retention. A different body with the same key returns 409.

```json
{"request_key":"ced56d87-5bd8-4af4-bf50-26b13d393abc","kind":"topk","values":[3,7,7,4],"k":2}
```

Expect 202 with id and state. GET /missions/{id} returns state and compact result when done. The example returns [7,4]. POST /missions/{id}/cancel prevents queued execution or discards running results. In-flight reads may still finish. For public job discovery use kind boards without values. Use verify only for authorized page checks, up to 20, respecting pacing. Check summary.verified and eligibility separately. A failed feed fails the mission.

At /mcp use parallelmind_submit with mission, parallelmind_status or parallelmind_cancel with mission_id. These original tools remain available. See [the owner interface](../docs/owner.md) for six additional read and batch tools. The public health probe checks process availability, not liveness of each remote source.

## Local tests

Use Python 3.12, pip install . -r cloud/requirements.txt pytest. Set PM_TEST_DSN to an empty disposable local Postgres database with role creation privileges. Never point tests at production. Run python -m pytest cloud/test_cloud.py. Tests cover authorization, real PostgreSQL, job fencing, recovery, MCP and mocked board responses.
