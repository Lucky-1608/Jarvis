# OpenCode Handoff

Branch `engineering/verification-baseline` · last commit `f340798` ·
test run: `159 passed, 3 deselected`.

This handoff covers the work this agent owns: model runtime/gateway, memory,
Experience Engine, tool registry, MCP, Plugin SDK, connectors, coding-agent
integration, APIs and tests. It is written to be verifiable, not promotional:
anything not exercised against a live service is marked below.

## 1. How to run the suite

```powershell
$env:OPENCODE='1'
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider `
  --basetemp="$env:TEMP\pt-handoff" `
  --deselect "tests/test_native_desktop_engine.py::test_native_win32_dll_and_live_notepad_typing"
```

The deselected test drives live Notepad through the Win32 DLL and needs an
interactive desktop session. `--basetemp` must not be inside `.venv` (the
knowledge indexer ignores `.venv` and produces false failures).

## 2. What changed

### Memory (`jarvis/memory/memory_manager.py`, `jarvis/memory/experience.py`)
- `search(..., project_ids=[...], mode=hybrid|vector|keyword, include_expired=...)`
  — `project_ids` is an allowlist; memories outside it are never returned.
- `get_recent(..., project_ids=..., include_expired=...)`.
- `compress_memories(...)` — extractive summary, sources keep content but gain
  `superseded_by`, `compressed_at` and an expiry; nothing is silently dropped.
- `get_history(memory_id, ...)` — walks `supersedes_id` / `superseded_by` /
  `compressed_from`, denies other users.
- Experience: `since`/`until` filters, `timeline()`, `snapshot()`,
  `export_experiences()`, `delete_experience()`, `delete_scope()`.

### MCP (`jarvis/tools/mcp_adapter.py`, `jarvis/tools/mcp_host.py`)
- Client lifecycle (`initialize`, `ping`, `notifications/initialized`,
  `notifications/cancelled`), tools, resources, prompts, bounded retry.
- Manager connect/recover/health/sync; allowlist enforced before any network call.
- Host for external clients: initialize/ping/tools/resources/prompts, refuses
  unauthenticated tool execution, never re-exports MCP proxy tools, labels all
  output untrusted, opt-in path-jailed workspace resources.

### Plugins (`jarvis/plugins/sdk.py`)
- Manifest compatibility (semver, SDK major, host min/max), known-capability
  validation, dependency graph with cycle/missing detection, install/update/
  uninstall, catalog, permission gating, execution logs.
- Discovery of `jarvis/plugins/*` no longer crashes on a bad manifest.

### Connectors (`jarvis/integrations/connectors.py`)
- One catalog used by both plugin SDK and API, with real probes for token-based
  services and explicit `blocked`/`unverified` states elsewhere.

### Coding agent (`jarvis/engineering/coding_agent.py`, `routes/developer.py`)
- Bounded, shell-free subprocess runner with stdin task delivery, env allowlist,
  timeout, output cap, cancellation, git change summary and optional pytest
  verification.

### Settings (`jarvis/config/settings.py`)
New env vars (non-secret only; credentials stay in the environment):

| Variable | Default | Purpose |
| --- | --- | --- |
| `JARVIS_MCP_SERVERS` | `""` | JSON array of MCP server definitions |
| `JARVIS_MCP_HOST_ENABLED` | `true` | Enable the MCP host surface |
| `JARVIS_MCP_TIMEOUT_S` | `20` | MCP request timeout |
| `JARVIS_CONNECTOR_TIMEOUT_S` | `10` | Connector probe timeout |
| `JARVIS_CODING_AGENT_COMMAND` | `""` | Agent executable (empty = detect `opencode` on PATH) |
| `JARVIS_CODING_AGENT_ARGS` | `run` | Arguments before the stdin task |
| `JARVIS_CODING_AGENT_TIMEOUT_S` | `300` | Wall-clock budget |
| `JARVIS_CODING_AGENT_MAX_OUTPUT_BYTES` | `200000` | Output cap |

MCP server entries only carry connection details; per-server credentials cannot
be supplied through this JSON.

### API additions
- Memory: `GET /api/memory/{id}/history`, `POST /api/memory/compress`,
  `GET /api/memory/search?mode=&project_ids=&include_expired=`.
- Experience: `GET /api/memory/experience?since=&until=`,
  `/experience/timeline`, `/experience/snapshot`, `/experience/export`,
  `POST /api/memory/experience/purge`, `DELETE /api/memory/experience/{id}`.
- MCP: `GET /api/tools/mcp/health`, `POST /api/tools/mcp/{id}/connect|recover|cancel`,
  `GET /api/tools/mcp/{id}/resources|prompts`,
  `POST /api/tools/mcp/{id}/resources/read|prompts/get`.
- Plugins: `GET /api/plugins/catalog`, `POST /api/plugins/{id}/install|update`,
  `DELETE /api/plugins/{id}`, `GET /api/plugins/{id}/permissions`.
- Connectors: `GET /api/plugins/connectors`,
  `POST /api/plugins/connectors/{id}/probe`.
- Coding agent: `GET /api/developer/coding-agent/status`,
  `POST /api/developer/coding-agent/run` (admin).

No existing endpoint, table or user data was removed or migrated destructively.

## 3. Verified functionality

- `tests/test_model_gateway.py` (18) — fallback, breakers, RPM, budgets,
  pricing honesty, task routing, structured validation, stream events,
  interruption, cancellation.
- `tests/test_extension_platform.py` (23) — MCP client/host, plugin lifecycle and
  permissions, connector honesty and mock probes, coding-agent budget/timeout/
  cancellation, memory isolation/compression/provenance, experience timeline/
  snapshot/deletion.
- Full suite: 159 passed, 3 deselected.

## 4. Not verified / blocked

| Item | Reason |
| --- | --- |
| Any live model provider call | no authorized credentials in this environment |
| Any live MCP server | no server endpoint authorized |
| Connector live auth | no credentials; OAuth needs an interactive grant |
| AWS/GCP/S3 request signing, Docker/SSH sockets, WhatsApp bridge | transport adapters are catalogued but not implemented |
| PostgreSQL/pgvector memory | only SQLite path executed |
| Real OpenCode CLI run | executable not configured here |
| MCP host HTTP mounting | no authenticated external transport chosen; host is ready but not exposed |
| `test_native_win32_dll_and_live_notepad_typing` | interactive desktop required |

## 5. Integration requirements

1. Provide provider credentials via env (e.g. `GROQ_API_KEY`, `OPENROUTER_API_KEY`,
   `OLLAMA_*`). Never place them in `JARVIS_MCP_SERVERS` or source files.
2. To enable MCP, set `JARVIS_MCP_SERVERS` and restart; then call
   `POST /api/tools/mcp/{id}/connect` before `POST /api/tools/mcp`
   discovery if the server needs a handshake.
3. To enable coding-agent runs, install `opencode` on PATH or set
   `JARVIS_CODING_AGENT_COMMAND`; runs are admin-only and should target a
   worktree created via `POST /api/developer/worktrees`.
4. Connector probes only run for configured connectors; `blocked`/`unverified`
   responses are expected until credentials and transports exist.

## 6. Files changed by this agent

```
jarvis/config/settings.py
jarvis/memory/memory_manager.py
jarvis/memory/experience.py
jarvis/plugins/sdk.py
jarvis/server/routes/memory.py
jarvis/server/routes/plugins.py
jarvis/server/routes/tools.py
jarvis/server/routes/developer.py
jarvis/tools/mcp_adapter.py
jarvis/tools/mcp_host.py                 (new)
jarvis/integrations/connectors.py        (new)
jarvis/engineering/coding_agent.py       (new)
tests/test_extension_platform.py         (new)
OPENCODE_IMPLEMENTATION_TRACKER.md       (new)
OPENCODE_HANDOFF.md                      (new)
```

Files owned by other agents (`jarvis/automation/desktop/*`,
`jarvis/server/routes/desktop.py`, `tests/test_desktop_*`, voice docs and
`jarvis/research/*`) were left untouched.

## 7. Suggested next steps

1. Wire `MCPHost` to an authenticated HTTP endpoint once the transport/security
   decision is made, and add a live-server smoke test.
2. Add an approved OAuth token store so Google/Microsoft connectors can move
   from `blocked` to a real probe.
3. Implement SigV4 (S3/AWS) and a Docker socket client if those connectors are
   required; until then keep them marked `unverified`.
4. Run the deselected desktop test and the pgvector path on a machine with the
   required dependencies.
