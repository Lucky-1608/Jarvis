# Security findings and isolation record

**Decision at `c53265b` · hold unattended updates, credential-bearing builds
and shared device or memory rollout until the controls below are validated.**
This is an audit recommendation. No deployed system was reconfigured.

## Evidence boundary

The audit used an isolated checkout, temporary SQLite data, an in-process
ASGI transport and repository test fixtures. No live user account, messaging
session, update installer, screen, microphone or physical input device was
used to demonstrate impact. Android was built with an explicitly empty key
and was never installed. The plugin and pause probes ran in the disposable
copy and restored state there. Findings marked “source” describe the code
path and foreseeable consequence. They do not establish external exposure,
exploitation, credential disclosure or financial loss.

P0 findings should be handled before a relevant release. P1 findings
require repairs before broader rollout. P2 denotes hardening and resilience
work. Owner names in the [matrix](FEATURE_TRACEABILITY_MATRIX.md) are proposed
work areas only. Several controls share one dependency, so fix the underlying
decision path before changing the UI around it.

## P0 · release isolation

### S01 · Critical · desktop update authenticity · source

`jarvis/frontend/src/services/UpdateService.ts:148-216,270-298` obtains a
download URL. `jarvis/frontend/src-tauri/src/main.rs:345-389` checks URL form,
then starts a Windows installer flow without verifying a signed release or
trusted publisher. It discards the launch result, schedules exit and reports
success. `jarvis/frontend/src-tauri/tauri.conf.json:20-25` and
`capabilities/default.json:5-17` also warrant review of remote client trust.

**Containment.** Withhold unattended installation and use independently
verified release artifacts. Require trusted release metadata, publisher and
version checks, and a recoverable failed-update state. Reject unsigned,
modified and downgraded packages in a disposable signing test. Keep the
original app running when validation or launch fails. No installer was run.

### S02 · High · privileged credentials in client artifacts · source

`jarvis/frontend/android/app/build.gradle:19-59,81-82` reads settings and
can embed the server key. `JarvisBackgroundService.kt:118-182` uses that
fallback as a shared credential. The browser client also accepts a build-time
key and stores API and session material in local storage
(`jarvis/frontend/src/lib/api.ts:23-60`). A matching server key yields an
owner/admin principal at `jarvis/server/auth.py:154-166`. The Android
configuration permits cleartext traffic (`jarvis/frontend/capacitor.config.ts:7-11`).

**Containment.** Exclude privileged values from client builds. Review previously
distributed artifacts before treating any credential as exposed. Coordinate
rotation with owners if exposure is confirmed, accounting for the encryption
and signing key derivations at `jarvis/security/manager.py:48-80`. Use revocable,
device-scoped enrollment, protected storage and authenticated transport.
Prove with a synthetic sentinel that release packages contain no shared key.

### S03 · High · capture and desktop consent parity · source

`jarvis/server/routes/desktop.py:107-189` evaluates typing policy, but the
approval argument set omits the window handle passed to the scheduler.
The screenshot route at lines 259–280 and direct vision paths at
`jarvis/server/routes/vision.py:117-188` authenticate and call native or
analysis code without the same explicit current-task decision. The December
milestone requires authorization for capture and upload. Inspection alone
cannot establish how a particular operating system session would behave.

**Containment.** Keep real capture, screen transmission and typing off shared
profiles until the same principal, device, action and destination checks cover
every path. Bind approval to the effective target. Test denial with an
instrumented capture adapter and synthetic frames. Confirm no capture or
provider request happens before consent. The existing live test can select an
unrelated Notepad window (`tests/test_native_desktop_engine.py:174-200`), so
the audit excluded it.

### S04 · High · memory and tenant boundaries · source and P3

`jarvis/plugins/vector_memory/tools.py:25-44` creates a manager and performs a
search without the caller's user or organization. A populated local result
currently fails during projection. Fixing projection alone would leave a
scope gap. In contrast, the context snapshot passes the caller and uses
strict scope (`jarvis/memory/context_manager.py:87-94`). Recent and search
routes pass user identity without organization in
`jarvis/server/routes/memory.py:56-94`. Snapshot lookup and restore use the
user ID, and restore drops the original organization and TTL
(`jarvis/memory/time_travel.py:48-65,110-161`). Admin execution and receipt
listings also warrant role-specific tenant tests
(`jarvis/server/routes/tools.py:73-110`, `trust.py:126-188`).

**Containment.** Keep general vector retrieval and cross-tenant restore out of
shared workflows until actor and scope are required throughout. Define explicit
admin scope. Test equal user IDs in different organization fixtures, null scope,
project boundaries and expired snapshots before enabling result projection.
Preserve existing records and require a migration plan for legacy payloads.
The audit did not demonstrate unauthorized data disclosure.

### S05 · High · administrative stop and plugin controls · P4

The Trust Center reads a different status field, issues a pause request even
for resume, and uses unmatched audit and approval paths. During a local pause
the backend remained paused while the client expression would display active.
The document parser manifest returned disabled while its tool remained
listed and resolvable. No parser action was attempted during disable.
See `jarvis/frontend/src/pages/TrustPage.tsx:15-54,85-110`,
`jarvis/server/routes/trust.py:73-113,160-221`,
`jarvis/plugins/sdk.py:237-246` and `jarvis/plugins/manager.py:30-68`.

**Containment.** Do not rely on these UI flags as enforcement evidence. Use
the independently checked server status and restrict the affected actions
until disabled tools are denied at dispatch and after restart. Verify approval
decisions through the supported server routes. Include a failed-state UI test
and keep emergency recovery role-gated.

## P1 · boundary and integrity work

| ID | Severity and evidence | Required change and closure test |
| --- | --- | --- |
| S06 | High · P5. A fixture over the daily ceiling blocked ordinary chat while streaming returned three content chunks. Counters are local to each router. `jarvis/router/ai_router.py:214-250,332-364,397-475`. | Route stream, embedding, retry and ordinary calls through one accounting policy. Test exhaustion, restart, concurrency and cancellation with zero unapproved outbound calls. |
| S07 | High · source. Offline-first speech still constructs cloud fallback lists. `jarvis/voice/stt.py:304-344`, `tts.py:271-309`. | Keep private audio local until a strict offline mode passes network-denial tests for missing models, empty transcripts and synthesis failures. |
| S08 | High · source. Refresh selects a valid session and later sets its revocation field before issuing tokens. No exclusive claim is apparent. `jarvis/server/routes/auth.py:222-259`. | Make rotation a single conditional transition. Submit two concurrent requests in an isolated test database and require exactly one issuance. Race risk is unverified. |
| S09 | High · source and P3. Execution and receipt persistence can swallow errors while returning generated IDs. Several actions report success without a completed side effect. `jarvis/tools/registry.py:153-180`, `jarvis/verification/truth_seals.py:132-163`. | Expose persistence failure separately from action outcome. Require evidence readback, avoid automatic replay of ambiguous writes and test database outage behavior. |
| S10 | High · source. Package installation and deployment do not share the same release gate. `startup.sh:6-22` downloads a fallback runtime without an integrity check. `Dockerfile.backend:20-30` tolerates installation failure, then copies the whole build context. `.dockerignore` omits the local virtual environment and root target directory. | Build from a clean allowlisted context. Exclude virtual environments, generated test data and temporary workspaces. Pin and verify runtime artifacts. Require passing checks before release. |
| S11 | Medium · source. Gateway, emergency and bridge state span memory, local files and the database. Emergency state is written as a whole file. `jarvis/security/policy.py:169-223`. | Test interrupted writes and multiple processes. Use atomic state transitions and expose load failures before claiming cross-worker safety. |

## Defensive checks and limits

The selected suite covered anonymous rejection, authorization-bound file
writes, argument tampering, replay, path restrictions, redaction examples
and a selected device reply. These positive results cover specific paths.
Bandit 1.9.4 produced 102 low and nine medium signals with zero high signals.
Six medium findings concern constructed SQL in analytics and migrations.
Review identifier sanitization and trusted migration inputs before assigning
impact. Two concern network timeouts and one concerns URL handling. No
dependency advisory clearance or penetration test is claimed.

The review used [OWASP authorization guidance](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html)
for per-request enforcement, [OWASP browser storage guidance](https://cheatsheetseries.owasp.org/cheatsheets/HTML5_Security_Cheat_Sheet.html)
for session storage and [OWASP secrets management guidance](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html)
for access and rotation recommendations. Repository findings come from the
pinned source and the [local probes](BASELINE_TEST_REPORT.md).
