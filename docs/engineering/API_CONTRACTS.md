# API contracts

These are the paths exercised or inspected for this baseline. The application
builds the full HTTP schema through `jarvis.server.app.create_app().openapi()`.
WebSocket routes are separate. Paths below include the mounted prefix.

## Authenticated local checks

The tests set `personal_prod`, require authentication and generate a disposable
owner key for `X-API-Key`. The app also supports bearer and paired-device identity.
The owner fixture demonstrates one caller role only.

| Request | Input and success response | Error or boundary |
| --- | --- | --- |
| GET `/api/agents/definitions`, `/api/agents/roles`, `/api/tools` | Each returns `count` and its named array. Tool descriptors carry declared and effective risk. | Unknown `/api/agents/roles/{role_ref}` returns 404. |
| POST `/api/tools/execute` | Send `tool_name`, `params` and optionally `target_resource` and `approval_id`. Inspect `success`, `error`, `metadata` and optional `output`. | Missing identity or denied policy returns 403. Missing required arguments return 422. An unavailable tool returns 404. |
| POST `/api/trust/approvals/{approval_id}/approve` | A permitted decision changes the status to `approved`. Resubmit the bound request to execute. | Decision alone does not run the tool. Replay returned 403 in the file test. |
| GET `/api/tools/executions?tool_name=write_file` | Match `executions[].id` with `metadata.tool_call_id`. | The inspector clamps the limit to 1–200. |
| GET `/api/trust/receipts` | Match `receipts[].id` to `metadata.receipt.receipt_id` and compare `tool_call_id`, `status` and `independent_check`. | A receipt may be `unverified` after a successful action. |
| GET `/api/memory/search`, `/api/memory/recent` | Search takes a nonempty `query`. Both return `count` and `results`. | Search limit 1–100, recent limit 1–200. Expired entries do not fill the page. |
| GET `/api/memory/export` | JSON returns `items`. With `format=markdown`, the response contains `content`. Both include `count`. | Export uses up to 200 recent entries. |
| GET `/api/memory/stats`, POST `/api/memory/snapshots` | Statistics include `total` and `by_category`. Snapshot creation accepts a label and optional project and returns `id`, `version` and `node_count` among other fields. | Expired entries are filtered before counting and capture. |
| POST `/api/voice/transcribe` | Multipart audio upload returns `text`, `backend` and `audio_sent_to_cloud`. | Upload size is bounded. Backend field discloses local versus cloud transcription. |
| POST `/api/voice/devices/select` | Accepts optional `input_device` and `output_device`; selected indexes are validated against enumerated physical devices and applied to recorder/player. | Unavailable audio devices return 422; unavailable audio subsystem returns 503. |
| WS `/api/hud/ws` | Receives authenticated, owner-scoped `voice.audio_activity` events during backend PCM capture/playback with measured RMS, peak and dominant frequency. | Events without matching user and organization scope are not forwarded. |

The file test uses `params.file_path` and `params.content`. The initial
response includes `status=awaiting_approval` and `approval_id` even when the
client supplies `confirmed=true`. The regression sets `ttl_seconds` through
`MemoryManager.store`. The current HTTP store schema has no TTL field.

## Other entry points inspected

- POST `/api/chat` accepts a nonempty `message`, channel and optional review
  flag. Its response includes content, provider, model, latency and optional
  plan plus tool results. A context overflow maps to 413.
- WS `/api/chat/stream` authenticates before accepting messages. Its frames
  include `chunk`, `done`, `provider` and optional `model` and `plan`.
- GET `/api/health/live` and `/api/health/ready` return static status.
  The protected details route performs additional checks.
- POST `/api/telegram/reminders` has separate bridge authentication.
  See [integration contracts](INTEGRATION_CONTRACTS.md).
