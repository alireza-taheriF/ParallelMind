# Integration evidence and installation

|Host|Official mechanism and procedure|Evidence in this release|
|---|---|---|
|[ChatGPT](https://help.openai.com/en/articles/20001066-skills-in-chatgpt)|Where enabled, open Plugins in the sidebar, then Skills in the Plugin Directory. Select Add and Upload from your computer. Choose a reviewed skill package in the format accepted by that workspace. Wait for scanning. Check workspace permissions.|Help page consulted. Neither upload nor code execution tested. The ZIPs contain a single skill folder each. Uploading instructions does not connect a local MCP server.|
|ChatGPT Dot|No distinct official install mechanism verified. If a session exposes ChatGPT Skills, use only the documented controls available there. Otherwise use the lite text as guidance if supported.|Unverified. No Dot-specific installer or API claimed.|
|[Codex](https://developers.openai.com/codex/skills/)|Extract a skill folder under the repository's .agents/skills/ directory. Start a session in the repo and request the skill.|Documented location, host untested|
|[Claude Code](https://code.claude.com/docs/en/skills)|Extract under .claude/skills/ in the project. Invoke /parallelmind.|Documented location, host untested|
|[Gemini CLI](https://geminicli.com/docs/cli/skills/)|Use gemini skills --help to check support and use its install command with the extracted skill directory if supported.|Adapter untested|
|[MCP](https://modelcontextprotocol.io/docs/develop/build-server)|Register the command below using the client's stdio configuration.|Official Python client initialized, enumerated 13 tools, verified a sort and ran execute, history and run_mission|
|[Ollama](https://docs.ollama.com/capabilities/tool-calling), local models or tool callers|The host exposes a function taking Mission.model_json_schema(), validates arguments and calls the SDK. Keep tool permissions in the host.|Python path tested, no model tested|
|Other remote callers|Authenticated JSON POST adapter below|In-process authentication tested only|

Packages follow the [Agent Skills specification](https://agentskills.io/specification). In clients accepting an mcpServers map use the following template after uv sync, replacing the path.

```json
{"mcpServers":{"parallelmind":{"command":"uv","args":["--directory","/absolute/path/to/project","run","parallelmind","mcp"]}}}
```

Call parallelmind_capabilities first. Pass {"mission": ...} to plan, execute or submit. Execute waits up to one second. Submit returns an ID and accepts an optional mission_id to extend a live graph. Results accepts mission_id, offset and limit up to 25. Use reference and start for larger values. Status, pause, resume and cancel take mission_id. Resources, history and capabilities take no inputs. Benchmark takes tasks up to 1000. All names have the parallelmind_ prefix.

For a private HTTP process set PM_TOKEN through your secret manager to a random ASCII secret at least 32 characters long and run parallelmind http. POST to http://127.0.0.1:8765/tools/execute with Authorization header Bearer followed by the token and JSON body {"mission":{"tasks":[{"id":"a"}]}}. Use unprefixed tool names. This is a single-user loopback adapter. For deployment supply a separately authorized gateway with TLS, authentication, rate and body limits. Never publish this server directly.

## 0.3 development archives

The release links on main refer to 0.1. Use the development build for this guide. From a reviewed checkout run `uv sync --locked`, then `uv run python package.py`. This produces the wheel and three single-folder skill ZIPs in dist. Select only one skill per experiment. Full includes source and a minimal fallback. Full still requires compatible installed Python dependencies. Lite is instructions only. Minimal uses Python 3.11 standard libraries and requires no package installation. Extract into an approved directory without altering its structure. Test using `python scripts/pm.py doctor` or `python -S scripts/minimal.py doctor` from the extracted folder. Do not install dependencies implicitly in a restricted host. For an installed wheel run `parallelmind doctor` instead. The all extra adds MCP, browser and HTTP packages.

The [official ChatGPT guide](https://help.openai.com/en/articles/20001066-skills-in-chatgpt) describes upload and workspace controls. [Codex](https://developers.openai.com/codex/skills/) documents optional scripts and discovery directories. Neither observation guarantees file visibility or interpreter access in Dot. The previous Dot report described successful skill discovery with no bundled executable access. This could reflect deployment or host restrictions. The exact cause is unknown. No distinct Dot installer was verified. The [official MCP guide](https://modelcontextprotocol.io/docs/develop/build-server) requires clean stdio framing. Keep diagnostics off the server's stdout.

See [probe rules](../skills/parallelmind/references/modes.md). The SDK helper parallelmind.diagnostics.detect accepts a trusted local doctor callback, an initialized client or an async harmless native read callback. Only set parallel=True when the host authorizes overlapping probes. Its native detection measures call overlap at the host boundary, not remote CPU execution. The legacy capabilities.mode field identifies server functionality. It cannot establish how a client located that server. Use [these acceptance prompts](dot-acceptance.md) to verify selection and provenance separately.
