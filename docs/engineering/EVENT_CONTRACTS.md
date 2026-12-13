# Event contracts

`jarvis/events/bus.py` defines the in-process `Event` envelope. Fields are
`type`, dictionary `data`, string `id`, Unix `timestamp`, `source` and optional
`user_id` and `organization_id`. Live subscribers receive specific types or
the wildcard. Handler exceptions are logged independently. Default history
holds 200 events and the bus retains the latest event by type.

| Producer | Type | Payload and interpretation |
| --- | --- | --- |
| Brain | `system.ready`, `system.shutdown` | Ready includes `tools_registered` and `boot_time_ms`. This signals initialization only. |
| Executor | `executor.tool_started` | Carries `plan_id`, `step_id`, `agent_id` and `tool`. Emitted before policy evaluation. |
| Executor | `approval.required` | Carries `approval_id`. The action waits for a decision and a subsequent invocation. |
| Executor | `executor.tool_completed`, `executor.tool_failed` | A dispatched action includes `success`, `verification_status`, `tool_call_id` and `duration_ms`. Early failures can contain only context and an error. |
| Workflow runtime | `workflow.replanned`, `workflow.paused`, `workflow.resumed`, `workflow.cancelled` | Scoped lifecycle entries include `plan_id` and `correlation_id`. |
| Memory | `memory.stored` | The payload includes `memory_type`, `category`, `ids` and `user_id`. Storage does not promise future visibility after expiry. |
| Voice audio | `voice.audio_activity` | Real PCM callback measurements: `source` (`microphone` or `speaker`), `sample_rate`, `rms`, `peak` and `dominant_frequency_hz`. Emitted only while local audio callbacks are active; not synthesized from UI state. |
| TTS | `voice.tts_started`, `voice.tts_completed` | Contains voice and completion status only; spoken text is excluded from event payloads and logs by default. Completion records actual backend and whether text was sent to a cloud TTS service. |

## Persistence and replay

`publish_workflow` commits a `WorkflowEvent` before broadcasting. The event
key combines plan ID and the producer's key. A repeated existing key is
suppressed. GET `/api/hud/events?after=0&limit=100` returns persisted events
in ascending numeric ID order for the current user and organization.
The limit is clamped to 1–250. Ordinary live events lack this replay guarantee.

## Verified paths

- `test_file_tool_approval_and_evidence` finds one matching completion event
  for the approved write and joins its ID to persisted execution evidence.
- `test_worker_failure_retries_once_and_deduplicates_event` induces a worker
  failure and checks the resulting trace, retry count and resume behavior.
  Live browser delivery over the HUD socket remains unverified.
