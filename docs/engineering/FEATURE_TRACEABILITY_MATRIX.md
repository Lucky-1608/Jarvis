# Feature traceability matrix

This pass covers the named behavior at `261428d`. A passing row applies only
to its stated boundary. Earlier phase claims remain in the
[historical matrix](../../JARVIS_FEATURE_TRACEABILITY_MATRIX.md).
Reproduction commands and test totals are in the [test report](TEST_REPORT.md).

| ID | Behavior and implementation | Status | Evidence or missing check |
| --- | --- | --- | --- |
| B01 | Compile and build the existing clients and server | VERIFIED_WORKING | Python compileall, targeted CI lint, frontend TypeScript and Vite build passed. |
| B02 | Backend-wide Ruff check | BROKEN | 1,140 findings after the repair. CI marks this scan nonblocking. |
| B03 | Catalog parity in `server/routes/agents.py` and `tools.py` | VERIFIED_WORKING | `test_inventory_matches_runtime` matched enabled names, role codes and definitions, and checked missing-role 404. |
| B04 | Authorize one workspace file write and retain evidence | VERIFIED_WORKING | `test_file_tool_approval_and_evidence` checked validation, approval, disk contents, event, history, receipt and replay denial. |
| C01 | Startup settings under an arbitrary host environment | VERIFIED_WORKING | `test_settings_env_isolation.py` proved a bare `OPENCODE=1` no longer overrides nested settings while `OPENCODE_*`, `JARVIS_*` and root scalar names still load. Full suite passed with the variable exported. |
| M01 | Expiry in `memory_manager.py` and `time_travel.py` | VERIFIED_WORKING | `test_expired_memory_hidden_before_purge` failed before the fix. It passed with live and expired SQLite records, two export formats, paging, counts, new snapshot, repeat save and purge. |
| M02 | Snapshot retention through later restoration | PARTIALLY_IMPLEMENTED | New captures filter expired rows. Existing snapshot entries lack the original expiry. Restoring a prior capture can reintroduce text. |
| R01 | Workflow retries, deduplicated events, approval replay and cancellation | VERIFIED_WORKING | `test_unified_intelligence.py` used scripted workers with persisted workflow state and API requests. |
| R02 | Provider gateway parsing, schema limits, retry and streaming behavior | VERIFIED_WORKING | 21 cases in `test_ollama_gateway.py` used controlled transports. |
| R03 | Live generation, embedding quality and usage data | BLOCKED_EXTERNAL_DEPENDENCY | No configured live model endpoint or embedding service was selected for measurement. |
| R04 | Companion task replies bound to the selected device | VERIFIED_WORKING | `test_task_reply_is_bound_to_selected_device` passed with local connections in the test. |
| R05 | Reminder recovery, delivery states and duplicate suppression | VERIFIED_WORKING | Ten cases in `test_reminders.py` including worker restart with a test bridge. |
| R06 | Live Telegram and WhatsApp delivery | BLOCKED_EXTERNAL_DEPENDENCY | Requires authorized accounts, sessions and a delivery target. |
| R07 | V-Nexus routing and method risk classification | VERIFIED_WORKING | `test_vnexus_lifeos_wiring_selector_policy_and_connector` exercised the local selector, policy and configuration flag. |
| R08 | V-Nexus remote data operations | BLOCKED_EXTERNAL_DEPENDENCY | Requires an authorized test account and service endpoint. |
| R09 | Desktop scheduler guards and emergency stop | VERIFIED_WORKING | Two tests in `test_native_desktop_engine.py` covered scheduler logic and policy. Synthetic input used a test engine. |
| R10 | Live Windows capture and typing | BLOCKED_EXTERNAL_DEPENDENCY | Requires a controlled interactive session with an unambiguous target. The test was deselected. |
| R11 | Voice state transitions | VERIFIED_WORKING | `test_voice_state_machine_and_plugin_sdk` reached speaking and interrupted back to idle. |
| R12 | Browser interaction, native wrappers, audio and iGPU performance | IMPLEMENTED_NOT_VERIFIED | No interactive session, native package run or hardware measurement in this pass. |
| R13 | Agent activity indicators | PARTIALLY_IMPLEMENTED | Workflow traces exist. `_get_system_agents` supplies static values for the system entries. |
| R14 | GitHub pull request review action | NOT_IMPLEMENTED | `GitHubReviewTool.execute` returns a deferred message. No review is submitted. |
| R15 | Tool name collision handling | PARTIALLY_IMPLEMENTED | The registry logs overrides. Three existing names are replaced during startup. See the [tool inventory](TOOL_INVENTORY.md). |
