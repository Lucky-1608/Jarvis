# Repository audit handoff

## Scope and revision

2026-12-13 · Windows · branch `engineering/verification-baseline`

The checkout began at `86eab8e`. The shared branch then gained
`debc820` (settings isolation) and `c53265b` (pytest loop scope).
Unless explicitly marked, line numbers and counts refer to
`c53265b6364a6a707f0bd0a1cc067ffa7c608de4`. Only the settings module,
one test module and pytest configuration changed across that interval.
A separate export of the commit kept probes and local test data independent
of concurrent changes. The existing central tracker was being edited in
parallel, so this directory owns the audit records.

The parallel specialist change at `4f3ccb3` was exported separately.
The D1–D3 results apply only to that revision. Later edits to providers,
routing and knowledge handling require fresh checks once coordinated.
No checkout, reset, staging or commit of those work areas was attempted
as part of this audit.

| Step | Status | Evidence |
| --- | --- | --- |
| Recover December 6 requirements | VERIFIED_WORKING | `a6479ad`, `docs/secretary-milestone.md:34-52`, A1–A17 |
| Reproduce noninteractive suite | VERIFIED_WORKING | 72 selected tests passed. One live desktop test excluded. |
| Measure agent routing | VERIFIED_WORKING | 25 names reached specialist calls and retained handoffs with scripted provider responses. |
| Evaluate tool coverage | VERIFIED_WORKING | Matched implementation classes against runtime registrations and observed test calls. |
| Compile clients and native engine | VERIFIED_WORKING | Vite production build, Rust check, Android debug build and separate MSVC DLL build. |
| Backend checks | BROKEN | 1,139 full Ruff diagnostics and 593 Pyright errors at the pinned revision. |
| Check concurrent specialist change | VERIFIED_WORKING | 90 selected tests and 39 controlled dispatches passed at `4f3ccb3`. D3 reproduced denied tool execution. |
| Consolidate findings and check counts | VERIFIED_WORKING | Seven scoped documents, 73 matrix rows and 187 source references. Product issues remain open below. |

No production file, account, deployment, application database or credential
was changed by this audit. The audit assigns no other coding agent's modules.
Record later repairs in a separate commit with a failing regression, passing
result and the specific affected requirement IDs.

## Ordered work for the next coding agents

Owner labels in the [matrix](FEATURE_TRACEABILITY_MATRIX.md) are proposed
coordination areas. Check current ownership and working changes first.
Use a clean export or a separate worktree for reproduction. Keep both
historical snapshots immutable and record a new comparison for every fix.
Priority indicates sequencing. It is separate from implementation status.

| Order | Status | IDs and proposed owner | Next evidence to collect |
| --- | --- | --- | --- |
| 0 · contain affected releases | BROKEN | S01–S02, R01–R02 · Release and Identity | Withhold automatic installation and privileged client builds. Verify tamper rejection, interrupted launch and absence of a synthetic owner key in packaged output. |
| 1 · enforce authority | PARTIALLY_IMPLEMENTED | S03–S05, S08, S11, A1–A5, R03–R08, R11 · Policy, Identity and Memory | Test capture refusal before device access, target-bound approval, single-winner refresh, two tenants and disabled plugin dispatch. Correct Trust controls against server readback. |
| 2 · stop misleading outcomes | BROKEN | S06–S09, A7–A11, E09–E15, R18 · Providers, Verification and Runtime | Reproduce P3 and P5 and outage cases. Assert zero blocked calls, local-only audio, no deferred success, persistent evidence and safe handling of uncertain requests. |
| 3 · release blocked work | BROKEN | R13–R17, E02–E07, E13 · Desktop, Memory and Agents | Start with P10 using the test engine. Then verify P9 recovery, scoped graph and vector readback, named routing and required domain tool outcomes via the workflow. Coordinate with the specialist owner. |
| 4 · client and service parity | PARTIALLY_IMPLEMENTED | A12, A15, A17, E16–E18, C01–C15 · Frontend and Operations | Replay P4, P6 and P8. Test browser interactions, streaming disconnects, shutdown and multiworker jobs. Record peak memory and latency on the target Windows host. |
| 5 · gate distribution | BROKEN | S10, A14, C16–C20 · QA and Release | Align CI and deployment, require the tested artifact, fix quality failures and repeat builds from clean inputs. Run this work alongside containment before any release. |
| External verification | BLOCKED_EXTERNAL_DEPENDENCY | R09, R12, E14, E18, C19 · Operations and QA | Disposable Windows desktop, PostgreSQL with pgvector, authorized providers and accounts, device lab, signing environment and running Docker engine. |

## Evidence and commit trail

- [Repository assessment](REPOSITORY_AUDIT.md) covers scope and history.
  [Security findings](SECURITY_FINDINGS.md) records evidence and containment.
- [Agent inventory](AGENT_INVENTORY.md) and [tool inventory](TOOL_INVENTORY.md)
  contain the baseline and the specialist follow-up. The
  [baseline test report](BASELINE_TEST_REPORT.md) records T01–T14,
  P1–P10 and D1–D3, including fixture boundaries and untested dependencies.
- The initial scoped tracker entered history in the concurrent documentation
  commit `b726899`. Inventory evidence is in `7e3d4e6`, security and
  baseline results in `99cc8a7`, the specialist follow-up in `5a08f56`
  and initial matrix in `58495d1`. The final audit commit adds the
  consolidated report and R16–R18. Resolve its hash with
  `git log -1 --format=%h -- docs/engineering/audits/2026-12-13-c53265b/REPOSITORY_AUDIT.md`.
