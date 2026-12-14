# Integration contracts v1.0

Read [architecture](ARCHITECTURE_CONTRACTS.md), [API](API_CONTRACTS.md),
[events](EVENT_CONTRACTS.md) and the [desktop ABI](NATIVE_DESKTOP_ENGINE.md)
as a single version. The tested code pin is 8d5c337. The branch can advance
independently of this record. Require consumer checks for breaking changes.

| Owner | Integration requirement | Acceptance evidence still needed |
| --- | --- | --- |
| Codex | Register once with TeamRegistry. Dispatch through JarvisBrain, UnifiedOrchestrator and Executor. Route mutating work through explicit approved steps. Use stored IDs for resume. | Multi-worker lease, cancellation and process termination drill. |
| OpenCode | Supply authenticated provider events and honest terminal markers. Never replay accepted output after a provider switch. Bind memory reads and writes to the requesting actor and project. Implement tool verification without trusting the original success field. | Test actual usage limits, a mid-stream disconnect, project transfer, expired records, per-adapter postconditions and revoked connectors. |
| GitHub Copilot | Provide domain definitions with descriptive responsibilities, model tier, permission scope, budgets, allowed tools, schemas and an acceptance scenario. Use existing tools. | Independently validate each target role, shared alias and failed handoff. Distinguish review from downstream proof. |
| Cursor | Keep voice, vision, engineering jobs and automation under the same actor, stop and correlation context. Use the desktop gateway for input. | Check cancellation through background jobs, telemetry privacy, offline speech, reconnection, Windows process arguments and final system acceptance. |
| Antigravity | Render server-supplied plan, activity, health, approval and verification states. Unknown remains unknown. Do not place private credentials in clients. | Confirm disabled states, target changes, replay denial, interrupted streams and trusted signed update handling. Keep VAS.AI independent. |

## Storage and migration ownership

Codex coordinates identity, devices, plans, steps, handoffs, receipts and audit.
OpenCode owns memory and tool extensions. Domain owners coordinate any shared keys
before introducing migrations. The code changes here reuse existing columns and JSON
metadata. They introduce no schema migration. Keep actor and organization identifiers,
project fields, retention timestamps and prior data during upgrades.

For each future migration run an empty installation, a populated upgrade, a repeat
and a restore test on the intended database. Verify scope boundaries and persisted
checkpoints after each. Do not use production data in fixtures. Follow the
[recovery policy](../../../JARVIS_FINAL_WALKTHROUGH.md#archive) for backups, key access and recovery.

## Event and error handling

A client may hold one or more references to a request, plan, version, step, handoff,
tool call, receipt and desktop session. Preserve each identifier separately. Treat
provider errors and truncated streams as terminal for that attempt. On interruption
read the persisted trace and inspect the external target before resuming. Keep model
output, execution status and verification status distinct in both logging and UI.
Correlation IDs are diagnostic. They do not confer authority.
