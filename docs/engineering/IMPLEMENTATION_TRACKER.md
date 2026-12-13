# Jarvis engineering tracker

## 2026-12-13 · Windows verification

The starting revision is `8a754f9` on `origin/main`. Work is local to
`engineering/verification-baseline`. The engineering contract did not assign a
product module. This pass covers shared tests, evidence and documentation,
plus a bounded repair for the memory expiry failure reproduced during the audit.
The [phase checklist](../../JARVIS_IMPLEMENTATION_TRACKER.md) is historical.

| Work | Status | Evidence or next check |
| --- | --- | --- |
| B01 · Baseline | VERIFIED_WORKING | 65 selected pytest cases passed. Python compilation, targeted Ruff, TypeScript and Vite passed. |
| B02 · Full Python lint | BROKEN | 1,145 findings at baseline and 1,140 after the repair. Scope fixes to the module being worked on. |
| B03 · Inventory | VERIFIED_WORKING | Authenticated local catalog reads returned 25 definitions, 57 roles and 132 tools. Three registrations overwrote earlier names. |
| B04 · Execution evidence | VERIFIED_WORKING | Five security and integration cases passed, including the new inventory and approved file write checks. The test read the file independently and matched the event, execution row and receipt by ID. |
| B05 · Shared documentation | VERIFIED_WORKING | The 12 engineering records are indexed below. Catalog counts and test totals were checked against the local artifacts. |
| M01 · Memory expiry before purge | VERIFIED_WORKING | The new regression failed on `recent?limit=2` at `dbd1670`. Seven focused cases passed after applying a shared SQL filter. Historical snapshots and the cleanup schedule are unchanged. |
| C01 · Ambient environment isolation | VERIFIED_WORKING | An exported `OPENCODE=1` crashed settings construction during collection. Namespaced aliases now ignore bare nested names while provider prefixes still load. Four focused cases and the 72-case suite passed. See the [scoped record](SCOPED_CONFIG_ENV_ISOLATION.md). |
| S01 · Specialist agent completion | VERIFIED_WORKING | Added 14 dedicated specialist agents and deterministic domain workflow tools. Full suite passed 90 tests with one live desktop test deselected. |
| V01 · Voice device routing and audio telemetry | IMPLEMENTED_NOT_VERIFIED | Selected local devices are validated and applied. PCM callback telemetry publishes measured amplitude/frequency. Hardware playback and microphone tests remain unavailable. |
| V02 · Voice capture cancellation and privacy | VERIFIED_WORKING | Cancellation resets the session to idle and stops recorder/TTS; TTS events omit spoken text, report backend/cloud disclosure, and carry owner scope. Offline TTS failure does not silently fall back to cloud. Nine hardware-independent voice tests passed. |

## Changes and evidence

| Commit | Changed paths and validation |
| --- | --- |
| `b4863f9` | Linked the root tracker to this directory and added the repository audit and current tracker. |
| `dbd1670` | Extended `tests/test_security_and_e2e.py` with catalog parity, approval and execution evidence checks. |
| `261428d` | Updated `jarvis/memory/memory_manager.py`, `jarvis/memory/time_travel.py` and the integration suite. Final non-interactive run passed 68 tests with one live desktop test deselected. |
| `debc820`, `c53265b` | Isolated nested settings from ambient variables, added four configuration tests and pinned the pytest-asyncio fixture loop scope. Full suite passed 72 tests with the same deselection. |
| Documentation closeout | Added the contracts, inventories and reports under `docs/engineering/`. Use `git log -1 -- docs/engineering` for the latest documentation revision. |

## Engineering records

- [Repository audit](REPOSITORY_AUDIT.md) and [feature traceability matrix](FEATURE_TRACEABILITY_MATRIX.md)
- [Architecture](ARCHITECTURE_CONTRACTS.md), [API](API_CONTRACTS.md), [events](EVENT_CONTRACTS.md) and [integrations](INTEGRATION_CONTRACTS.md)
- [Agent inventory](AGENT_INVENTORY.md) and [tool inventory](TOOL_INVENTORY.md)
- [Test report](TEST_REPORT.md), [security report](SECURITY_REPORT.md) and [blockers](BLOCKERS.md)
- [Scoped configuration record](SCOPED_CONFIG_ENV_ISOLATION.md)

## Resuming work

Start with [blockers](BLOCKERS.md) and the [repository audit](REPOSITORY_AUDIT.md).
The next suggested check is snapshot restore after expiry. Check the current branch,
working tree and owner of the target module. Add a dated entry with the base
revision, changed paths, exact verification, limits and next action. For
concurrent tasks, use a separate scoped record and link it here when integrating.
