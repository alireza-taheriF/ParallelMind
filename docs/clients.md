# Connecting a host

For a client supporting local stdio, create a dedicated environment with uv sync --locked. Use the resulting absolute executable path. Adapt the configuration to the client's documented format.

~~~json
{"mcpServers":{"parallelmind":{"command":"/absolute/path/to/ParallelMind/.venv/bin/parallelmind","args":["mcp"]}}}
~~~

On Windows use the Scripts directory and parallelmind.exe. Grant only the deliberately chosen aliases at process startup. Never put credentials in a mission. The stdio server and cloud gateway have different tools and transports. A ChatGPT HTTPS connector cannot reach a private stdio process by itself.

| Client | Evidence for this revision |
|---|---|
| Official Python MCP client | Stdio listing, calls and ranking benchmark verified locally |
| FastMCP Streamable HTTP | TestClient requests verified with disposable PostgreSQL databases |
| ChatGPT and personal agents | Existing owner consent flow tested locally. No new connector deployment or personal-agent execution verified |
| [Codex](https://developers.openai.com/codex/mcp/), [Claude Code](https://code.claude.com/docs/en/mcp), [Cursor](https://docs.cursor.com/context/model-context-protocol), [Gemini CLI](https://geminicli.com/docs/tools/mcp-server/) | Standard client routes to evaluate, no end-to-end claim |
| Other MCP clients | Check transport, tool schema, authentication and output limits independently |

For a smoke test use tools/list then call parallelmind_batch with the following arguments on stdio.

~~~json
{"mission":{"version":6,"count":1000,"rank":"value","top":2}}
~~~

Require values 999 and 998. Read subsequent pages with parallelmind_more, passing reference and offset. Delete the retained reference with parallelmind_cache and delete set to its string. For public-source discovery enable --job-feed explicitly. Other tools include parallelmind_research for workflow requests, parallelmind_profile for an existing mission ID and pause, resume and cancel controls. Use parallelmind_capabilities for graph and workflow shapes. Use the [owner interface](owner.md) and [gateway guide](gateway.md) for the distinct cloud arguments. Previous [Dot prompts](dot04.md) cover route verification.
