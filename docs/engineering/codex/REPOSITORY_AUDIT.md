# Jarvis audit and implementation delta

The [repository audit](../audits/2026-12-13-c53265b/REPOSITORY_AUDIT.md),
[73-row traceability matrix](../audits/2026-12-13-c53265b/FEATURE_TRACEABILITY_MATRIX.md),
[baseline tests](../audits/2026-12-13-c53265b/BASELINE_TEST_REPORT.md) and
[security findings](../audits/2026-12-13-c53265b/SECURITY_FINDINGS.md) are the
immutable pre-change record. They cover repository structure and Git history, reachable
execution paths, server and client controls, workers, providers, memory, storage, voice,
vision, APIs, background jobs, deployment, dependencies and test gaps. The audit found
the December 6 list A1 through A17 at a6479ad in docs/secretary-milestone.md:34-52.
Its stated baseline was 0c4ef1e. A separate original report was not found.

## Measured changes

Branch engineering/verification-baseline. This delta measures the Git export of
8d5c337337ff5d077e57849ad6f20b18e0e023ed with 545 tracked paths and 227 reachable
commits. The branch includes parallel work from other owners. VAS.AI remained separate.

| Measurement | c53265b | 4f3ccb3 specialist check | 8d5c337 |
| --- | --- | --- | --- |
| Registered workers and observed dispatches | 25 and 25 | 39 and 39 | 39 and 39 |
| Logical roles including Desktop | 57 | 57 | 57 |
| Enabled tools | 132 | 132 | 155 |
| Backend classes ending in Service | 8 | See earlier inventory | 8 |
| OpenAPI paths and operations | 190 and 208 | See earlier audit | 217 and 235 |
| Mapped database tables | 38 | See earlier audit | 38 |
| Noninteractive pytest passes | 72 | 90 | 164 |

The five WebSocket handlers remain chat, companion, HUD and two voice streams.
The new census found 29 loaded plugins and nine provider registrations, of which
five initialized under the fixture. Initialization does not imply credentials or
successful inference. Static coverage and runtime results use different denominators.
See [agents](AGENT_INVENTORY.md), [tools](TOOL_INVENTORY.md) and [tests](TEST_REPORT.md).

## Reachable paths and review priorities

1. **Hold release.** Resolve unsigned update handling and privileged client credentials.
   Coordinate with Antigravity and Cursor. No updater, production account, hosted
   migration, real message, purchase or install was exercised. Read the [security report](SECURITY_REPORT.md).
2. **Use one execution path.** Chat enters JarvisBrain.process and named spawn uses
   run_specialist. Both call execute_workflow and UnifiedOrchestrator. A graph task
   reaches either Executor.execute_step or the scoped specialist gateway. Review-driven
   revisions run only for the read-only collaboration pair. Legacy orchestration still
   exists. Do not add a second registry or switch clients to the legacy path.
3. **Separate result and evidence.** The old no-tool shortcut could report verified
   reasoning without a worker. It now fails in Executor. Unknown evidence and durable
   receipt failures surface explicitly. The generic inspector still catches persistence
   failures internally. The executor reads back the database record. Direct calls
   outside the gateway require a separate audit.
4. **Contain incomplete operations.** Four deferred or simulated implementations are
   blocked at the gateway. Named dispatch and all 20 domain registrations now resolve.
   Only a subset of domain actions has functional evidence. The historical service
   names for simulation, robotics and IoT overstate the available capabilities.
5. **Retest integrations.** Run project and memory isolation, provider budgets and
   fallback, voice privacy, connectors, plugin stop, HUD reconnection and client
   controls against the combined branch. Earlier reproducers remain historical
   evidence until owners supply a matching rerun. The new coding runner reproduces a
   Windows path handling defect in engineering/coding_agent.py:108. See [blockers](BLOCKERS.md).

The [delta matrix](FEATURE_TRACEABILITY_MATRIX.md) records individual acceptance gates.
This snapshot has no independent release acceptance.
