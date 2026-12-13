# Codex implementation handoff

**Hold production release.** This is a measured integration checkpoint on
engineering/verification-baseline. Source pin 8d5c337337ff5d077e57849ad6f20b18e0e023ed.
All changes are local Git commits. No deployment, remote push, production migration
or account configuration was performed. Work was scoped to Jarvis. Other agents'
concurrent commits remain on the branch.

## Evidence at a glance

The clean export passed **164 tests** with three opt-in GUI skips. The additional
[dispatch probe](../../../tests/audit_agent_dispatch.py) passed and routed 39 of
39 model-backed definitions via the scripted router. It counted 155 registered
tools, 29 plugins and 57 logical roles. The code census found eight Service classes.
Notepad and Chrome passed separate live Unicode typing and readback during native
development. VS Code did not expose its editor and received no input.

The [test report](TEST_REPORT.md) includes the earlier three failures when a Windows
path contained spaces and the remaining static failures. No provider quality,
downstream delivery, timing guarantee or production readiness follows from the pass
count. See [blockers](BLOCKERS.md) and [security report](SECURITY_REPORT.md).

## Changed files by commit

The original [audit](../audits/2026-12-13-c53265b/REPOSITORY_AUDIT.md) and its
six companion files are under docs/engineering/audits/2026-12-13-c53265b. The
scoped audit history includes b726899, 7e3d4e6, 99cc8a7, 5a08f56, 58495d1 and
d52e326. The following table isolates the implementation changes from other
contributors. Use git show with the listed revision to inspect any change.

| Revision | Change | Paths |
| --- | --- | --- |
| 933bc39 | docs(core) — publish v1 integration contracts and scoped phase tracker | `docs/engineering/codex/API_CONTRACTS.md`, `docs/engineering/codex/ARCHITECTURE_CONTRACTS.md`, `docs/engineering/codex/EVENT_CONTRACTS.md`, `docs/engineering/codex/IMPLEMENTATION_TRACKER.md` |
| dc705ce | fix(core) — enforce named dispatch, graph checkpoints and review outcomes through the shared runtime | `jarvis/brain/jarvis_brain.py`, `jarvis/planner/planner.py`, `jarvis/server/routes/agents.py`, `jarvis/server/routes/workflows.py`, `jarvis/team/registry.py`, `jarvis/team/runtime.py`, `jarvis/team/sub_agent.py`, `tests/test_core_contracts.py` |
| de53036 | fix(security) — bind access to live sessions, claim refresh atomically and restrict device authority | `jarvis/security/audit.py`, `jarvis/security/manager.py`, `jarvis/security/policy.py`, `jarvis/server/app.py`, `jarvis/server/auth.py`, `jarvis/server/routes/auth.py`, `tests/test_core_security.py` |
| 6cb8a85 | feat(desktop) — verify UIA targets, stream bounded Unicode input and add WGC and DXGI capture | `jarvis/automation/desktop/keyboard.py`, `jarvis/automation/desktop/mouse.py`, `jarvis/automation/desktop/native/CMakeLists.txt`, `jarvis/automation/desktop/native/bin/jarvis_desktop.dll`, `jarvis/automation/desktop/native/build.bat`, `jarvis/automation/desktop/native/capture.cpp`, `jarvis/automation/desktop/native/jarvis_desktop.cpp`, `jarvis/automation/desktop/native_engine.py`, `jarvis/automation/desktop/tools.py`, `jarvis/automation/desktop/typing_scheduler.py`, `jarvis/automation/desktop/window.py`, `jarvis/server/routes/desktop.py`, `tests/test_desktop_authority.py`, `tests/test_desktop_contracts.py`, `tests/test_native_desktop_engine.py` |
| 88a0488 | docs(core) — checkpoint desktop and graph acceptance evidence | `docs/engineering/codex/IMPLEMENTATION_TRACKER.md` |
| 2c059e0 | fix(trust) — isolate organization evidence and require durable tool receipts | `jarvis/executor/executor.py`, `jarvis/security/approvals.py`, `jarvis/security/policy.py`, `jarvis/server/routes/auth.py`, `jarvis/server/routes/trust.py`, `jarvis/verification/truth_seals.py`, `jarvis/verification/verifier.py`, `tests/test_core_security.py` |
| 2e226f2 | feat(core) — revise rejected specialist drafts within an explicit review budget | `jarvis/brain/jarvis_brain.py`, `jarvis/server/routes/workflows.py`, `jarvis/team/registry.py`, `jarvis/team/runtime.py`, `tests/test_core_contracts.py` |
| 3899bac | fix(desktop) — bind gateway approvals to native targets and redact captured data | `jarvis/automation/desktop/keyboard.py`, `jarvis/automation/desktop/tools.py`, `jarvis/automation/desktop/typing_scheduler.py`, `jarvis/executor/executor.py`, `jarvis/security/audit.py`, `jarvis/server/routes/desktop.py`, `tests/test_desktop_authority.py`, `tests/test_native_desktop_engine.py` |
| d027e50 | test(audit) — make specialist dispatch and inventory census reproducible | `tests/audit_agent_dispatch.py` |
| 8d5c337 | fix(core) — validate service availability and interrupted workflow checkpoints | `jarvis/brain/jarvis_brain.py`, `jarvis/security/policy.py`, `jarvis/team/runtime.py`, `tests/test_core_contracts.py` |
| a2c42c1 | docs(audit) — record measured role coverage, gateway inventory and integration results | `docs/engineering/codex/AGENT_INVENTORY.md`, `docs/engineering/codex/REPOSITORY_AUDIT.md`, `docs/engineering/codex/TEST_REPORT.md`, `docs/engineering/codex/TOOL_INVENTORY.md` |
| Closing documentation | Finalize scoped contracts and acceptance register | docs/engineering/codex/FEATURE_TRACEABILITY_MATRIX.md, SECURITY_REPORT.md, NATIVE_DESKTOP_ENGINE.md, INTEGRATION_CONTRACTS.md, ARCHITECTURE_CONTRACTS.md, API_CONTRACTS.md, EVENT_CONTRACTS.md, IMPLEMENTATION_TRACKER.md, BLOCKERS.md and CODEX_HANDOFF.md in this directory |

## Resume in this order

1. Read [the tracker](IMPLEMENTATION_TRACKER.md), [baseline and delta](REPOSITORY_AUDIT.md)
   and [71-row matrix](FEATURE_TRACEABILITY_MATRIX.md). Run git status and identify
   the common code revision. Avoid replacing another owner's edits or staged work.
2. Close P0 gates before enabling shared desktop access or distribution. Coordinate
   with Antigravity and Cursor for package signing, device pairing and release controls.
3. Follow [integration contracts](INTEGRATION_CONTRACTS.md). OpenCode should prioritize
   verified effects, memory boundaries and runner argument handling. Copilot should
   verify domain output using the [role register](AGENT_INVENTORY.md) and
   [tool register](TOOL_INVENTORY.md). Cursor should test real background stop,
   client events and end-to-end reconnection. Codex retains the graph, trust and
   [native acceptance](NATIVE_DESKTOP_ENGINE.md) backlog.
4. Repeat the complete clean suite on both Windows path types. Run opt-in tests
   on disposable windows, confirm exact readback and record any skip. Repeat the
   client builds and deployment checks from the baseline after other owners merge.
5. Pin the integrated revision and provide it for independent audit. Compare every
   baseline defect and all 17 recovered findings against executable evidence. Record
   remaining unknowns and sign off only after the owners complete acceptance.
