# OpenCode Implementation Tracker

Scope: the phases assigned to this agent — universal model runtime/gateway,
memory, Experience Engine, tool registry, MCP, Plugin SDK, connectors,
coding-agent integration, APIs and tests.

Repository: `Jarvis` · Branch: `engineering/verification-baseline`
Tracker state as of commit `f340798` (this agent's last commit).

Status legend: **verified** = exercised by automated tests in this repo ·
**partial** = implemented for the covered path, remaining gaps listed ·
**blocked** = cannot be completed without external credentials/dependencies ·
**unverified** = implemented but never executed against a live service.

---

## Phase 1 — Repository audit

Audited in place (read-only) before changing anything:

| Area | Files | Finding |
| --- | --- | --- |
| Providers/routing | `providers/*`, `router/ai_router.py` | Working adapters; unified SSE/NDJSON parsing, fallback, RPM, budgets already added in earlier commits |
| Memory | `memory/*`, `routes/memory.py` | 8 categories, hybrid search, dedupe, TTL, contradictions, snapshots, digital twin present; missing project allowlist, compression, provenance read API, experience time filters |
| Tools | `tools/{base,registry}.py` | Typed schemas, validation, risk, health, execution records present |
| MCP | `tools/mcp_adapter.py` | Only `tools/list` + `tools/call`; no initialize, resources, prompts, cancellation, recovery, host |
| Plugins | `plugins/sdk.py`, `plugins/manager.py` | Manifests, enable/disable, logs present; no dependency/compat validation, install/update, capability checks, catalog |
| Connectors | `integrations/{google_client,oauth}.py` | Only Google; statuses were presence-only booleans inside the plugin SDK |
| Coding agent | `engineering/{coding_engine,worktree}.py` | Read-only repo engine + worktrees + pytest runner; no external agent runner |
| APIs | `routes/{models,memory,tools,plugins,developer}.py` | Existing endpoints preserved; extended, none removed |

No duplicate services were created; new code extends the existing modules and
registry singletons.

## Phase 2 — Universal model runtime / gateway

**verified**

- Local Ollama, remote Ollama, OpenRouter, NVIDIA NIM, Gemini, Groq, OpenAI-compatible and the existing custom provider are env-configured (`jarvis/config/settings.py`, `jarvis/providers/*`).
- Discovery/liveness: `GET /api/models/providers`, `/api/models/health`, `/api/models/discover`.
- Capability, task, coding, vision, embedding and reasoning routing: `router/ai_router.py` + `capability_for_task`.
- Structured output validated against an explicit JSON-Schema subset (fail-closed on unknown keywords) because `jsonschema` is not installed.
- Streaming uses one shared parser (`providers/sse.py`) with `StreamChunk.type` events; tool calls, usage and finish reason are surfaced and duplicate output is prevented.
- Fallback, health, 40 RPM per provider (configurable), budget ceilings, circuit breakers, backoff, usage/latency tracking, cancellation: covered by `tests/test_model_gateway.py` (18 tests).
- Cost is reported only from operator-configured prices; default `cost_basis: not_configured`. 401/402 credential rotation stays removed from every adapter.

**blocked**: live provider calls (no authorized credentials in this environment).

## Phase 3 — Streaming contracts

**verified**

- Event types for text, tool call, completion, error, cancellation and provider transitions are documented in `docs/engineering/MODEL_RUNTIME_GATEWAY.md`.
- Bounded buffering/backpressure via chunk-by-chunk async generators; no auto-retry after a consequential tool action; cancellation emits the last received chunk then a terminal `cancelled` event and the brain does not persist cancelled turns.
- `routes/desktop.py` only reads `chunk.content`, so added event types cannot duplicate output.

## Phase 4 — Memory

**verified** (SQLite + fake embeddings, plus existing Postgres-capable models)

- 8 categories: conversation, preference, goal, project, episodic, procedural, semantic, working.
- Project isolation is now an **allowlist**: `MemoryManager.search(..., project_ids=[...])` and `/api/memory/search?project_ids=a&project_ids=b` never return memories outside the list; stored `project_id` scoping is preserved.
- Hybrid/vector/keyword ranking selectable (`mode=hybrid|vector|keyword`), rerank, recency/importance weighting, `include_expired`.
- Dedupe via content hash, consolidation, importance, TTL/expiration, contradiction detection.
- New: extractive **compression** (`POST /api/memory/compress`) that writes a summary memory and marks sources `superseded_by` + expiry instead of silently deleting them.
- New: **provenance/version history** (`GET /api/memory/{id}/history`) walking `supersedes_id` / `superseded_by` / `compressed_from`.
- Edit/delete/export already existed and were re-verified (`POST /api/memory`, `DELETE /api/memory/{id}`, `GET /api/memory/export`).
- Cross-user reads are denied at query level; history reads raise `PermissionError` for another user.

**unverified**: pgvector-backed embedding columns (SQLite path is what tests exercise).

## Phase 5 — Experience Engine

**verified**

- Record/query outcomes, successes, failures, corrections, decisions, conventions, agent/tool performance (`memory/experience.py`, `ExperienceRecord`).
- New time filters `since`/`until` on `list_experiences` and `GET /api/memory/experience`.
- New `GET /api/memory/experience/timeline?days=N` — per-day buckets with success/failure counts.
- New `GET /api/memory/experience/snapshot` — decisions, conventions, corrections and performance at a point in time.
- New `GET /api/memory/experience/export`, `DELETE /api/memory/experience/{id}`, `POST /api/memory/experience/purge` (explicit `confirm=true`).
- Planning guidance remains derived from recorded history; no model weights are updated anywhere.

## Phase 6 — Tool registry

**verified**

- Typed schemas, registration/discovery, capability metadata, permissions, validation, timeouts, cancellation, health, result normalization, versioning, structured logs (`tools/base.py`, `tools/registry.py`).
- `GET /api/tools` includes effective risk and revocation; `GET /api/tools/executions`; `POST /api/tools/execute` goes through schema validation and the central policy engine (no self-attested approval bypass).

## Phase 7 — MCP

**verified** (fake JSON-RPC transport; no live server)

- Client (`tools/mcp_adapter.py`): `initialize` handshake, `ping`, `tools/list`, `tools/call`, `resources/list|read`, `prompts/list|get`, `notifications/cancelled`, bounded retry with backoff, allowlist enforcement, connection state and recovery.
- Manager: load non-secret server definitions from `JARVIS_MCP_SERVERS`, add/remove/list, connect, recover, health check all, idempotent tool sync (`mcp_<server>_<tool>`), stale-tool removal.
- Host (`tools/mcp_host.py`): `initialize`, `ping`, `tools/list`, `tools/call`, `resources/list|read`, `prompts/list|get`; never re-exports MCP-discovered tools; refuses `tools/call` without an authorized executor; workspace resources are opt-in and path-jailed; all results labelled untrusted.
- Routes: `GET /api/tools/mcp`, `POST /api/tools/mcp`, `GET /api/tools/mcp/health`, `POST /api/tools/mcp/{id}/connect|recover|cancel`, `GET /api/tools/mcp/{id}/resources|prompts`, `POST /api/tools/mcp/{id}/resources/read|prompts/get`.

**blocked**: live MCP server verification (no server endpoint authorized).

## Phase 8 — Plugin SDK

**verified** (isolated registry + temporary state file)

- Versioned manifests with semver-like version, SDK major check, host min/max compatibility.
- Capability declarations validated against a known set; unknown capabilities are rejected.
- Dependency validation: missing dependency, self-dependency and dependency cycles are rejected; uninstall is blocked while dependents exist.
- Install/update/enable/disable/uninstall with an execution log; downgrades refused.
- Catalog merging installed plugins with supplied entries and compatibility issues.
- Permission gate (`check_tool_allowed`) requires enabled state plus all declared permissions.
- Discovery from `jarvis/plugins/*` no longer crashes on an invalid manifest; issues are logged.
- Routes: `GET /api/plugins`, `GET /api/plugins/catalog`, `POST /api/plugins/{id}/install|update|enable|disable`, `DELETE /api/plugins/{id}`, `GET /api/plugins/{id}/permissions`, `GET /api/plugins/logs`.

## Phase 9 — Connectors

**partial + verified status reporting**

- Catalog (`integrations/connectors.py`) covers GitHub, GitLab, Notion, Figma, Gmail/Calendar/Drive (Google Workspace), Outlook/Microsoft 365, Slack, Discord, Telegram, WhatsApp, Home Assistant, Docker, SSH, REST, Webhooks, S3, AWS, Azure, GCP, Cloudflare and V-Nexus/LifeOS.
- Each connector declares required/optional env, auth kind and probe strategy. Placeholder values (`your_...`, `secret_your...`, `<...>`) are never treated as credentials.
- Status: `unconfigured` / `configured` / `configured_unverified`, derived from the live process environment.
- Read-only probes: GitHub, GitLab, Notion, Figma, Slack (`auth.test`), Discord, Telegram (`getMe`), Home Assistant, Cloudflare. OAuth connectors are reported **blocked** until a delegated token exists; signing connectors (S3/AWS/GCP) and socket connectors (Docker/SSH/WhatsApp) are **unverified** because this adapter does not implement those transports.
- Routes: `GET /api/plugins/connectors`, `POST /api/plugins/connectors/{id}/probe`.

**blocked**: live connector verification for every service (no credentials). No connector is ever reported connected without a 2xx probe.

## Phase 10 — Coding-agent integration

**verified** (local Python subprocess as the agent; no OpenCode CLI run)

- `engineering/coding_agent.py`: runs an external coding agent with no shell (task text goes to stdin, so no command injection), workdir jailed to the repository/worktree, environment allowlist, wall-clock budget, output cap, cooperative cancellation, streamed `stdout`/`stderr`/`status`/`done` events, git-based changed-file and diff summary, explicit verification command.
- Empty configuration reports unavailable instead of guessing; a configured command or `opencode` on PATH is required.
- Routes: `GET /api/developer/coding-agent/status`, `POST /api/developer/coding-agent/run` (admin only; optional `create_worktree`, existing `worktree`, `test_target`, `timeout_s`).
- Worktree creation/cleanup, bounded pytest execution and PR summary were already present and re-verified by reading the implementation.

**blocked**: running the real OpenCode CLI end-to-end (binary not configured in this environment).

## Phase 11 — APIs

| Area | Endpoints |
| --- | --- |
| Providers/models | `GET /api/models/providers`, `/health`, `/usage`, `/capabilities`, `/discover`, `/budget` |
| Memory | `GET /api/memory/stats`, `/recent`, `/search`, `/export`, `/memory/{id}/history`; `POST /api/memory`, `/memory/compress`, `/memory/consolidate`, `/memory/contradictions` |
| Snapshots | `GET/POST /api/memory/snapshots`, `POST /api/memory/snapshots/{id}/restore` |
| Experience | `GET /api/memory/experience`, `/timeline`, `/snapshot`, `/export`; `POST /api/memory/experience`, `/purge`; `DELETE /api/memory/experience/{id}` |
| Digital twin | `GET/DELETE /api/memory/digital-twin` |
| Tools | `GET /api/tools`, `/tools/executions`, `/tools/mcp`, `/tools/mcp/health`; `POST /api/tools/execute` |
| MCP | connect/recover/cancel/resources/prompts routes listed in Phase 7 |
| Plugins | catalog/install/update/enable/disable/permissions/logs listed in Phase 8 |
| Connectors | `GET /api/plugins/connectors`, `POST /api/plugins/connectors/{id}/probe` |
| Developer/coding agent | `GET/POST /api/developer/coding-agent/...` plus existing index/search/patch/worktree/test/PR routes |

Embeddings are exposed through the memory runtime and the `/api/models/capabilities` matrix; there is no standalone embedding endpoint, and none was added because no provider was available to verify it.

## Phase 12 — Tests

**verified**: 159 passed, 3 deselected (`test_native_win32_dll_and_live_notepad_typing`,
requires the interactive Windows desktop).

New coverage in `tests/test_extension_platform.py` (23 tests):

- MCP: lifecycle/discovery, allowlist without network call, cancellation notification, transport retry, failed recovery honesty, proxy schema/untrusted output, host surface and authorization, executor-only execution.
- Plugins: manifest rejection (unknown capability, bad version, host version, self dependency), install/update/downgrade/uninstall/permission gate, missing dependency.
- Connectors: placeholder rejection, configured-unverified states, OAuth/socket/signing honesty, mock HTTP probe success and 401 failure, unconfigured request refusal.
- Coding agent: unavailable without executable, bounded run + event stream + change summary, time budget, cooperative cancellation.
- Memory: project allowlist isolation, keyword/vector/hybrid validation, cross-user denial, compression provenance, history permission, export.
- Experience: time-window listing, timeline buckets, snapshot, export, scoped deletion and permissions.

Existing provider failure/fallback/rate-limit/malformed-response/stream-interruption/
cancellation tests remain green (`tests/test_model_gateway.py`).

## Commits added by this agent

- `952a986` providers: unified stream events and safe credential policy
- `10b95ea` router: task routing, cancellation, configurable limits and cost basis
- `1782c25` tests + gateway docs
- `ef22f63` memory: project allowlists, compression, provenance, experience timeline
- `7722960` platform: MCP lifecycle + host, connector catalog, plugin lifecycle APIs
- `f340798` developer: bounded coding agents in worktrees with verification summaries

## Remaining work / blockers

1. **Live verification**: providers, MCP servers and every connector need authorized
   credentials/endpoints. Status APIs deliberately report `blocked`/`unverified`
   until then.
2. **PostgreSQL/pgvector**: only the SQLite path is exercised here.
3. **Connector transports**: OAuth token exchange, AWS/GCP SigV4 signing, Docker/SSH
   sockets are not implemented; they are catalogued as contract-only.
4. **MCP host wiring**: `MCPHost` is implemented but not mounted on an HTTP endpoint
   for external clients; that requires an authenticated transport decision owned
   by the orchestration/security track.
5. **Shared files**: `jarvis/automation/desktop/*`, `jarvis/server/routes/desktop.py`,
   `tests/test_desktop_*` and voice docs belong to other agents and were not touched.
