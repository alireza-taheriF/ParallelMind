# Private ChatGPT connector in v0.6.0

The owner app is an authenticated Streamable HTTP MCP server at /mcp. It has a shared private queue, regardless of how many devices the owner connects. Connect only trusted owner clients. Never share the owner secret. The optional isolated pilot in [the self-hosting guide](gateway.md) is a separate service.

| Tool suffix after parallelmind_ | Server capability |
|---|---|
| submit | Queue topk, boards, verify or batch with a fresh UUID request_key. Reuse key and body only for retries. |
| status | State, attempts and compact result or batch summary |
| cancel | Cancel queued work or discard an in-flight result |
| capabilities | Report version, accepted kinds, capacity and retention |
| batch | Submit a nested batch with request_key and spec. Maximum 100,000 generated rows and 100 retained results. |
| results | Page the retained batch with mission_id, offset and budget in JSON bytes |
| profile | Read timings where available. Provider tokens remain unknown. |
| jobs and research | Two names for the same Anthropic and Scale AI workflow. Verification is optional and subject to site policy. |

These are the nine tools in the v0.6.0 server. The production connector previously advertised only submit, status and cancel. ChatGPT may cache those schemas. Check the connected client's tool list after deployment and refresh discovery if necessary. Do not claim the new tools are available based on a version number alone. The local file, browser, arbitrary URL, process pool, cache deletion and full local DAG interfaces are not remotely exposed.

## Upgrade and rollback

Keep the existing web service, free plan, single process, hostname, owner key, callback, database URL, CA and grant tables. No migration, token rotation or public registration is required. Use the existing startup command. Record the current successful deployment ID and Git SHA before deployment. Keep automatic deployment off. Drain active work before rollback, particularly v0.6 batches which v0.5 cannot interpret. Retain pending data. Use Render's rollback to the recorded successful deploy, or redeploy its exact commit. Do not drop tables or re-run schema creation. Verify the health endpoint, unauthenticated 401 response, OAuth discovery and a newly submitted synthetic topk result. Never use a real owner's mission as a probe.
