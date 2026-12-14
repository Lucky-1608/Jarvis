# Workflow, desktop and logging events v1.0

Obtain a single-use audience-bound ticket from POST /api/auth/ws-ticket before
connecting. Use /api/chat/stream for chat, /api/hud/ws for activity,
 /api/hud/events/stream for authenticated SSE and /api/ws/companion for
paired devices. Voice uses /api/voice/stream and /api/voice/tts_stream.

| Data | Required interpretation |
| --- | --- |
| Chat frame | chunk, done, provider, optional model and plan. An error is terminal. Preserve received text on interruption and never repeat accepted actions automatically. |
| HUD | id, type, source and data. Filter by authorized actor. Use plan_id and correlation_id where available. Consumers must reconcile dropped events from authorized trace history. |
| Workflow | goal.received, intent.resolved, agent.assigned, agent.started, agent.handoff, agent.completed or agent.failed, workflow.replanned, workflow.paused, workflow.resumed, workflow.cancelled and terminal workflow results are lifecycle evidence. A handoff is not independent verification. |
| Desktop | desktop.typing_started, desktop.typing_progress, desktop.typing_error and desktop.typing_completed carry session_id, state and counts. Inspect terminal state before reporting success. Never include typed content in status events. |
| Logging | Use structured event names, correlation and plan identifiers, sanitized reason codes and bounded counts. Exclude credentials, raw provider bodies, sensitive text and private model reasoning. |

The workflow.replanned strategy distinguishes retry_specialist_once from
revise_with_critique. A revised version retains previous artifacts. An agent.failed
event can therefore precede a later successful revision. Use the saved plan status
and version to reconcile the full result. The desktop terminal event can carry
cancelled or emergency_stopped. Progress is emitted every 25 accepted characters.
The generic tool lifecycle and a direct desktop scheduler session have different IDs.

Separate transport failure, policy denial, approval pending, cancellation,
budget exhaustion, execution failure and verification outcome. Handle duplicate
events by stable IDs. Unavailable telemetry is unknown. Consult [the tracker](../../../JARVIS_FINAL_WALKTHROUGH.md#archive)
for measured coverage of each contract.
