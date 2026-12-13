# Security review and recovery policy

Scope is the defensive review of 8d5c337. The [original security findings](../audits/2026-12-13-c53265b/SECURITY_FINDINGS.md)
include source references, affected surfaces and initial containment. Priorities below
describe release decisions. No production configuration, credential or user data was changed.

## Release gates in order

| Priority | Scope and current finding | Required disposition |
| --- | --- | --- |
| P0 | S01 and S02. Update authenticity and potential owner credentials in client builds remain release blockers. | Antigravity and Cursor should withhold unattended updates and privileged client artifacts. Verify trusted signing, version policy, build contents, scoped pairing and rollback on disposable devices. Rotate exposed values through the responsible operator if exposure is confirmed. |
| P0 | Desktop execution in shared sessions. Approval binds an observed target but Windows can change focus between check and event. | Keep privileged desktop execution in an attended owner session. Reject inaccessible, elevated, password or ambiguous controls. Require a fresh action after interruption. |
| P1 | S03. Screen capture options, keyboard targets and generic input now pass deterministic gates. UIA data and screen contents can still be sensitive. | Keep inspection owner-only. Verify packaged permissions, real capture and display changes in a test environment. Do not persist raw screenshots as telemetry. |
| P1 | S04 and S08. Session rotation, trust queries and explicit actor checks improved. Scope of cross-project recall, tool history and exports must be reconfirmed. | OpenCode and Codex should test two organizations and separate projects through every data path and reject foreign references. |
| P1 | S05 and S11. Stop state and revocations persist locally. Multi-worker coordination and plugin lifecycle remain unproven. | Keep a single interactive host until every worker, adapter and background job acknowledges pause and revocation. |
| P1 | S06 and S07. Streaming limits and offline speech behavior were concerns at baseline. | OpenCode and Cursor should independently rerun the original probes after their changes. Never treat fixture tokens as real usage. |
| P1 | S09. Durable record checks improved. All 155 registrations inherit Tool.verify. | Require separate downstream evidence for consequential operations. Check target state explicitly before another attempt. |
| P2 | S10. Compatibility checks pass but dependency and release integrity are incomplete. | Review the nine medium Bandit signals, rescan pinned dependencies using an advisory feed and verify signed artifacts before distribution. |

## Enforced controls and boundaries

- Server-issued access now references a live user session. Refresh uses a conditional
  update. The integration test obtained exactly one winner and validated logout.
  Standalone legacy tokens remain valid until expiry. Previously opened connections
  require separate testing for mid-session revocation. WebSocket tickets are
  audience-bound and checked on redemption.
- Only a trusted bootstrap actor may create the first hosted owner. Ordinary devices
  cannot grant themselves wildcard access or use the desktop routes. Do not expose
  local-development authentication or the owner API key to shared clients.
- Approval creation stores redacted arguments and a digest over normalized inputs
  and target. Decision scope includes organization. Consumption additionally
  checks requester, workflow, step, tool, expiry and one-time state. Trust Center
  lists use the actor's organization. Receipts derive scope through their call or
  plan. Unattached legacy records require the same user.
- Tool risk, permissions, stops and approval binding run outside model control.
  Legacy confirmed and enforce_policy arguments cannot opt out. Untrusted content
  wrapping supplements the gateway. It offers no complete defense on its own.
  The four unsupported tool names are listed in [the inventory](TOOL_INVENTORY.md).
- Security audit filtering covers common inline credential forms and desktop
  gateway input fields. Persisted goals, plan parameters, third-party exceptions,
  screenshots and general tool output can still contain sensitive data. Minimize
  retention, restrict file access and avoid private content in tests and logs.
- Existing password and session hashes, Fernet support and environment key
  derivation remain in security/manager.py:48-120. Use distinct managed keys.
  The ephemeral development fallback cannot support durable encrypted recovery.
  A Windows credential store migration and key rotation drill remain open.
- File and network validation live in security/files.py:43 and security/network.py:13.
  Inspect every connector for actual reuse. An in-process plugin has the process's
  privileges. Do not treat the input schema or approval prompt as a process sandbox.

## Operator procedure

1. Use POST /api/trust/emergency/pause or the owner desktop emergency stop.
   Check global state, persistence state, outstanding plans, device bindings and
   native scheduler status. Record only redacted identifiers. Corrupt state at
   startup pauses the policy engine. A storage error must be corrected before reuse.
2. Reconcile uncertain external writes using independent downstream records. Review
   permissions and pending approvals. Never blindly retry a partially typed stream.
3. Restore only with a trusted administrator. Desktop emergency reset also resumes
   the global policy. Review both scopes before reset. Resume eligible workflows
   individually and monitor their traces. A stop cannot retract an event already sent.

## Backup and restoration

Before a migration, record the version, outstanding plans and approval state. Pause
writers, take a consistent database-native backup including SQLite WAL state where
applicable, encrypt it, restrict access and retain encryption keys separately. Include
required local policy state and approved configuration without copying secrets into Git.
Verify checksums and restore into an isolated environment with providers and workers
disabled. Compare row counts, ownership, retention, decryption and schema versions.
Invalidate restored sessions, device grants and pending approvals before reconnecting.
Reconcile interrupted effects manually. Roll back to the last verified compatible
snapshot on failure. No hosted restore or disaster recovery interval was measured.
