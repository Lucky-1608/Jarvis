# Architecture contracts

These boundaries describe Jarvis at `261428d`. The [matrix](../../JARVIS_FINAL_WALKTHROUGH.md#archive)
separates observed behavior from the implementation map.

| Boundary | Existing owner in the codebase | Contract |
| --- | --- | --- |
| Client to server | `jarvis/frontend/src/lib/api.ts`, `jarvis/server/app.py` | Use Jarvis HTTP and authenticated stream endpoints. The frontend builds independently of VAS.AI. |
| Request identity | `server/auth.py`, `server/dependencies.py` | Middleware attaches a principal and correlation ID. Route dependencies retrieve the initialized brain. Preserve caller scope across delegation. |
| Reasoning | `brain/jarvis_brain.py`, `router/ai_router.py` | The brain coordinates context and tools. The router selects providers. Stream consumers use returned provider and model fields. |
| Workflows | `planner/planner.py`, `team/runtime.py` | Persist plan state and owner-scoped events. Resume from saved work and honor approval, cancellation and retry boundaries. |
| Actions | `tools/registry.py`, `executor/executor.py`, `security/policy.py` | Resolve the enabled tool, validate parameters and evaluate policy. Use a durable approval for protected operations. |
| Evidence | `verification/verifier.py`, `verification/truth_seals.py` | Retain the tool result, independent check flag and receipt state separately. Confirm persistence by querying the records. |
| Storage | `database/core.py`, `database/models.py`, `memory/memory_manager.py` | Use the configured async session factory. Production expects a configured database. Tests rebind it to isolated SQLite stores. |

Paths in this table are relative to `jarvis/` unless already prefixed.

## Memory lifetime

An active row has no expiry or an expiry strictly later than the UTC query
cutoff. `active_memory_filter()` applies the rule before duplicate lookup,
search ranking, recent pagination, statistics and new snapshot capture.
Export and consolidation consume recent entries. Purging remains a separate
operation. Saving matching text after expiry creates a new row, while saving
an active duplicate retains the original ID.

No schema or endpoint signature changed. Reads do not remove records. Snapshot
payloads captured before a row expires retain their original contents. Snapshot
restore has separate retention considerations in [blockers](../../JARVIS_FINAL_WALKTHROUGH.md#archive).

## Startup

The full server lifespan initializes the brain and starts background components,
including available Node bridge entry points. The ASGI integration tests instead
initialize the brain and supply isolated state. This validates route handling
without launching messaging clients or a desktop session.
