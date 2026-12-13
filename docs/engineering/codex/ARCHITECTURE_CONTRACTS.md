# Jarvis core contracts v1.0

Branch engineering/verification-baseline. These are the integration requirements
for the upgrade. Evidence and gaps are tracked separately in [the tracker](../../../JARVIS_FINAL_WALKTHROUGH.md#archive).
Compatible additions are optional fields. Breaking changes need a new major version,
migration and compatibility tests. Jarvis owns its runtime and data independently of VAS.AI.

| Boundary | Contract | Owner |
| --- | --- | --- |
| Agent registration | SubAgent classes provide a unique stable spec ID, name, responsibility, capabilities, object input with task, object output with content and status, tier, tool allowlist, permissions, memory scope, timeout, token and turn bounds, cancellation, retry and verification policy. Never expose system instructions or internal reasoning in public traces. | Codex framework, Copilot domain definitions |
| Execution graph | JarvisBrain accepts authenticated requests. Planner produces bounded acyclic PlanSteps with integer IDs and explicit dependencies. UnifiedOrchestrator claims a plan lease and persists checkpoints, scoped handoffs and terminal events. Independent read work can run in parallel. A paused or cancelled plan cannot start new work. | Codex |
| Tool gateway | Resolve enabled implementation and validate ToolMetadata inputs. Policy checks actor, role, device, target, effects, approval and stop state. Executor returns ToolResult and evidence. Required failures and unknown external outcomes must remain visible. | Codex gateway, OpenCode tools and plugins |
| Provider | Use AIRouter.chat and chat_stream with Message inputs and bounded token limits. Preserve actual provider and model fields, cancellation, partial outputs and budget errors. Never infer a model from requested defaults. | OpenCode |
| Memory | Use actor user and organization and applicable project scope. Filter expiry before selection. Preserve retention and scope across exports and restores. Treat recalled external content as evidence. | OpenCode storage, Codex caller boundaries |
| Desktop | Python owns validation, policy and session control. In-process C ABI uses Windows handles, UTF-16 and explicit result checks. Require verified interactive target before input. No implicit paste, OS boundary bypass or automatic replay. | Codex |
| Client and integration | API and event versions below are shared. Display observed states and explicit errors. | Antigravity frontend, Cursor integration, voice, vision, automation, monitoring and engineering |

## Execution limits at 8d5c337

The workflow runtime accepts one to eight steps and a 180-second execution window.
The lease adds 45 seconds. At most three delegated requests are reserved per plan
with two levels of delegation. A specialist call uses the configured definition
and runtime limits. The shared runtime requests at most three turns and 2,400
tokens. Read waves are bounded to two or three tasks. Protected actions must be
explicit plan steps. An uncertain write must be reconciled before any new attempt.

Use [integration checks](INTEGRATION_CONTRACTS.md) when extending the graph.
Use the [native interface](NATIVE_DESKTOP_ENGINE.md) for desktop operations.

## Data and rollout

Codex coordinates shared plan, handoff, event, identity, device and approval schema
changes. Domain owners propose an additive migration in the existing migration
runner with empty, populated, repeated and rollback tests. Retain existing IDs,
ownership and expiry. Before applying a hosted change, verify an encrypted backup
and restore into an isolated database. Do not log connection strings or tokens.
This contract adds no new tables or migration. PostgreSQL deployment and rollback
require independent validation. See [API](API_CONTRACTS.md) and [events](EVENT_CONTRACTS.md).
