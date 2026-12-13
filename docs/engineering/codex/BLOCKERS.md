# Blockers and open defects

The order below is a release dependency order. No credentials, user data or live
screen recordings are needed in this repository.

| Priority | Status | Limitation | Owner and next acceptance step |
| --- | --- | --- | --- |
| P0 | BROKEN | Baseline update authentication and potential privileged client configuration remain unresolved release risks. | Antigravity and Cursor should require trusted signed updates, remove embedded owner material and test packaged clients. Keep unattended release on hold. |
| P0 | PARTIALLY_IMPLEMENTED | Process-local emergency state and approved target checks cannot guarantee a distributed halt or eliminate OS focus races. | Codex and Cursor should exercise a disposable multi-worker host, disconnects and a controlled focus change during native input. Keep input attended. |
| P1 | BLOCKED_EXTERNAL_DEPENDENCY | VS Code produced a button instead of an accessible document control. | Codex should repeat the opt-in test after the workbench exposes the intended editor. Preserve UIA checks. |
| P1 | BLOCKED_EXTERNAL_DEPENDENCY | A separate DesktopAgentTest C reference was not supplied in the workspace. | Compare it with the existing Win32 implementation if made available. Existing code was upgraded in place. |
| P1 | IMPLEMENTED_NOT_VERIFIED | Display capture, mixed DPI, physical mouse and window operations need a disposable GUI target and independent readback. | Codex and Cursor should validate authorized patterns, coordinates, saved files and application state. No live screen contents were captured. |
| P1 | BLOCKED_EXTERNAL_DEPENDENCY | Authorized provider accounts, bridge sessions, live external actions, hosted database restoration, signed release services and Docker engine were unavailable or outside the authorized test scope. | Owners should use isolated authorized environments and record actual providers, costs, deliveries and readbacks. |
| P1 | PARTIALLY_IMPLEMENTED | Tool-specific postconditions, project-wide isolation, plugin containment and general replanning remain incomplete. | Follow the [matrix](FEATURE_TRACEABILITY_MATRIX.md) and [owner contracts](INTEGRATION_CONTRACTS.md). Keep deferred tools denied until real effects and checks exist. |
| P1 | BROKEN | Coding agent splits arguments at whitespace. A Windows project path with spaces caused three failures. | OpenCode and Cursor should use an argument vector and add regression tests for spaced paths, cancellation, timeout and stream output. |
| P2 | BROKEN | Targeted voice lint, broad Ruff and Pyright still fail. | Cursor should address the two voice fixture findings. Each source owner should reduce outstanding diagnostics without suppressing them. |
| P2 | NOT_IMPLEMENTED | Full simulation and robot control are absent. | Copilot and Cursor should define safe domain tests and implementation paths before advertising either role. |
| P2 | BLOCKED_EXTERNAL_DEPENDENCY | Representative hardware throughput and integrated acceptance across owners remain pending. | Profile on the requested Intel Core Ultra 7, integrated graphics and 16 GB machine. Freeze a revision and rerun an independent audit. |
