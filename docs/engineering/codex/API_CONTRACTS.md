# Core API v1.0

Existing unversioned /api routes retain their paths. This document versions the
payload contract. Authenticate by session, authorized device or trusted server
credential. Browser and device builds must not embed owner credentials. Use
X-Correlation-ID for diagnostics. Do not treat it as permission or proof of delivery.

| Interface | Input and response |
| --- | --- |
| POST /api/chat | message, channel and optional review_plan. Return content, provider, model, tool_results and optional plan. |
| GET /api/agents/definitions and /api/agents/roles | Count and definitions or roles. Use stable agent_id or role code. Directory entries include deterministic systems. |
| GET /api/agents/definitions?capability=... and /api/agents/{agent_id}/history | Optional capability filter and 1 to 100 historical events, default 25. Health is the latest observed status or unknown. |
| POST /api/agents/spawn | task and registered name. A supplied persona cannot change system policy. Return success, result, plan and tool_calls. |
| POST /api/plans/collaborate | goal, specialist, context and max_review_turns from 1 to 5, default 2. The reviewer cannot be the worker. Return status, plan, plan_id and final_output. |
| POST /api/plans/{plan_id}/pause, /resume, /execute or /cancel | Require the saved plan owner. A pause takes effect at a wave boundary. The optional approval_map must match saved step approvals. A busy execution returns 409. |
| GET /api/plans/{plan_id}/trace | Owner-authorized plan, events and handoff artifacts. Use the persisted plan ID for resume, pause and cancellation. |
| POST /api/tools/execute | Validate declared tool parameters, check policy and approval. Inspect outcome and verification separately. |
| POST /api/trust/approvals/{id}/approve or /reject | Use authenticated authorization. The original action must be resubmitted with approval_id. Match actor, organization, tool, arguments, target, step and plan. Single use before expiry. |
| GET /api/trust/audit and /api/trust/emergency/status | Read events and global_autonomous_paused. Use distinct POST /api/trust/emergency/pause and /resume operations. |
| POST /api/desktop/type | Exactly one of text and stream_prompt. Supply an expected target. Prefer expected_hwnd, expected_pid and expected_process together. Include profile and optional wpm. Match the exact approved target and options. Return awaiting_approval with approval_id, or session state and counts. |
| POST /api/desktop/screenshot | Authorized monitor_index and backend, optional GDI region, followed by same request with approval_id. Return PNG data only after policy approval. |
| POST /api/desktop/pause, /resume, /cancel, /emergency-stop and /emergency-reset | Apply to the desktop scheduler. Only privileged recovery may reset a stop. |

Reject invalid inputs with 422 or 400, unauthenticated requests with 401,
unauthorized operations with 403, missing resources with 404, conflicts with
409 and unavailable devices with 503. A 200 with awaiting_approval has no
completed effect. Never automatically resubmit an interrupted external write.
For typing requests, awaiting_approval binds the normalized request including exact
text or prompt, options and observed identity. Use the same endpoint to redeem.
The native tool gateway computes its own binding. UIA focus must remain unchanged.
Changes to client controls must be coordinated with Antigravity.
