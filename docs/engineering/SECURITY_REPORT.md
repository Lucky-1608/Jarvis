# Security verification · Windows baseline

## Observed in executable tests

- The ASGI test app required credentials in the `personal_prod` profile.
  Anonymous access to the file action returned 403. Omitting the file
  arguments with an authenticated request returned 422.
- A caller-supplied confirmation flag left the action awaiting approval.
  Approval alone created no file. Submitting the approved request produced
  the expected UTF-8 content inside a per-test workspace. Reuse returned
  403 and the inspector contained one execution.
- The completion event, execution row and receipt shared the tool call ID.
  The receipt reported `unverified` and `independent_check=false`.
  Independent filesystem readback occurred in the test.
- Existing tests checked modified arguments, replay, redaction samples,
  selected blocked URLs, sensitive path rejection, injected content and a
  two-user, two-organization memory example. Coverage does not establish
  complete tenant isolation for every route or role.
- The expiry regression checked visibility before physical removal and
  verified that purge left active records intact. The fix does not delete
  production data or perform a migration.

## Residual risks

| Area | Evidence and recommended follow-up |
| --- | --- |
| Snapshot retention | Captured payloads omit expiry timestamps. Evaluate retention on restore with legacy records and explicit user expectations. Preserve existing records. |
| Windows UI test | The existing Notepad fallback selects by process name when the spawned PID has no window. Limit input to an isolated, known target before interactive verification. |
| Evidence persistence | `ToolRegistry.record_execution` and `TruthSealManager.persist_receipt` can return IDs after a database failure. Verify readback and test failure signaling before relying on those IDs alone. |
| Tool registration | Runtime overrides affect file and YouTube tools. Reconcile permissions and accepted input shapes before changing precedence. |
| Activity and success flags | Static system-agent statuses and the deferred GitHub review response are unsuitable as evidence of work. |

Test credentials for the changed fixture are generated per run. SQLite files,
logs, dependencies and reports remain outside tracked files. This report is
limited to inspected code and named local tests. No live service security
assessment or interactive desktop control was performed.
