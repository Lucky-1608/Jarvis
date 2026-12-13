# Codex core implementation tracker

This scoped tracker avoids edits to other agents' live records. Review the
[baseline](../audits/2026-12-13-c53265b/REPOSITORY_AUDIT.md) and [matrix](../audits/2026-12-13-c53265b/FEATURE_TRACEABILITY_MATRIX.md)
before comparing later results.

| Phase | Status | Evidence or next step |
| --- | --- | --- |
| 1 Audit | VERIFIED_WORKING | d52e326 and preceding scoped audit commits. Measured c53265b and specialist follow-up 4f3ccb3. |
| 6 Contracts | IMPLEMENTED_NOT_VERIFIED | 933bc39 published v1 early. Consumer sign-off remains outstanding. |
| 2 Core graph | PARTIALLY_IMPLEMENTED | dc705ce, 2e226f2 and 8d5c337 add graph controls, bounded revisions and checkpoint guards. General replanning and multi-host operation remain open. |
| 3 Agent framework | PARTIALLY_IMPLEMENTED | dc705ce wires dispatch and domains. d027e50 measures 39 reachable workers. Independent domain acceptance remains. |
| 4 Security | PARTIALLY_IMPLEMENTED | de53036 and 2c059e0 add revocation, organization filtering and durable evidence. Resolve release gates and distributed stop. |
| 5 Native engine | PARTIALLY_IMPLEMENTED | 6cb8a85 and 3899bac compiled and exercised native input and bound approvals. Live Notepad and Chrome passed. VS Code, live capture and mouse acceptance remain. DesktopAgentTest source not found in the checkout. |
| 7 Verification | PARTIALLY_IMPLEMENTED | a2c42c1 records 164 passes, 3 opt-in skips and the separate census. Static checks, provider acceptance and independent audit remain. |

The [71-row matrix](FEATURE_TRACEABILITY_MATRIX.md) is the status register for this
phase. See the [handoff](CODEX_HANDOFF.md) for the commit map, owner queue and
retest order. [Blockers](BLOCKERS.md) must be reviewed before enabling automation.

Other agents are actively editing the shared branch. Use explicit pathspec commits,
avoid touching their work, and record verification against a named code revision.
