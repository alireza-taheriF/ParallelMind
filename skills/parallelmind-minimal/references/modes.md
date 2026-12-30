# Evidence before execution

1. If the host exposes this skill directory and permits Python, run `python scripts/pm.py doctor` from its root. Require a successful workflow self-test and a module path inside this bundle for BUNDLED_RUNTIME. If dependencies are absent, `python scripts/minimal.py doctor` probes only inline sort, normalize, dedup and delay. For a separate aggregate probe only with authorization, run python scripts/minimal.py boards --allow-boards. Add --trust-env only if the host authorizes inherited proxies. Report partial failures. This is not full ranking or verification.
2. For INSTALLED_RUNTIME run an already installed `parallelmind doctor` outside the bundle. Missing scripts are a host limitation. Never download code, install dependencies or fetch GitHub to compensate.
3. For CONNECTED_RUNTIME require an authorized parallelmind_capabilities response AND a successful parallelmind_execute of {"mission":{"tasks":[{"id":"probe","input":{"value":1},"equals":{"value":1}}]}}. Use the mode of the route actually used.
4. HOST_NATIVE requires permitted native tools and observed overlap of two harmless reads. Use small independent waves and join on dependencies. If a single read succeeds but concurrency is unavailable use SEQUENTIAL_FALLBACK. With no executable route give INSTRUCTION_ONLY guidance and explicitly report no execution.
5. Report exact probe, runtime version or subset, tool provenance, missing files, dependency failures and actual concurrency. Never treat model selection, a tool listing or discovery of SKILL.md as proof of execution.

