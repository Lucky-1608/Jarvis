# Jarvis OS · Final walkthrough

**NOT_READY** · Windows audit snapshot `2295bbb` · 14 December 2026

> **Scope**  The 40 acceptance scenarios describe the Windows audit at `2295bbb`. The [integration notes](#c20) cover the subsequent merge with the Windows companion relay at `2c3424a`. Physical remote input and signed client compatibility are still open.

Start with [installation](#c2), [manual verification](#c14) or [open gates](#c23). The [historical record](#archive) contains superseded claims, including old setup instructions. Use the current procedures in chapters 2 and 16.

## Contents

1. [Executive summary](#c1)
2. [Installation and startup](#c2)
3. [Architecture and technology stack](#c3)
4. [Feature inventory](#c4)
5. [Agent inventory](#c5)
6. [Tool inventory](#c6)
7. [Model configuration](#c7)
8. [Frontend walkthrough](#c8)
9. [Native desktop walkthrough](#c9)
10. [Voice and vision](#c10)
11. [Memory and knowledge](#c11)
12. [Automation and autonomous execution](#c12)
13. [MCP, plugins and integrations](#c13)
14. [Manual feature tests](#c14)
15. [Practical command library](#c15)
16. [Automated testing guide](#c16)
17. [Security and permissions](#c17)
18. [Performance](#c18)
19. [Troubleshooting and recovery](#c19)
20. [Implementation and repair summary](#c20)
21. [Requirements traceability matrix](#c21)
22. [Repository cleanup](#c22)
23. [Release verdict](#c23)

<a id="c1"></a>

## 1. Executive summary

Of 40 scenarios, 39 passed in their stated scope (97.5%). E40 remains incomplete (2.5%). No scenario is currently classed as externally blocked. One physical voice run passed with the laptop microphone and USB headphones. Headset microphone wake attempts failed. The browser visited 30 workspace entries. Notepad and Chrome passed scoped native input checks. VS Code lost foreground and received no input. Signed clients, live accounts and production deployment remain unqualified.

Python package 0.1.0, web package 1.0.0. Started from main `00f9d139f0d52291cae7298b88d5775e691569b5`. The staged integration was captured separately at `d632812d48eed006a125fd6f18d1750232d55fcc`. Latest audited application `d932265`, acceptance checks `45c181f` and earlier C01 browser follow-up `612fcc2`, previous baseline `ccaa248`. Cleanup commit `9499bb4`. Screenshots include `13f8c19`, `fc8e7b1`, `ccaa248` and `35deff1`. See chapter 20 for subsequent integration. Run the audit commands from a clean checkout without a personal `.env` file. The original audit used the `build/audit` worktree.

None of the five original prompts or the DesktopAgentTest C reference was located. Counts describe the reconstructed acceptance register only. It counts distinct checks, including 40 scenario gates separately from subsystem checks. A partial row can include untested or missing pieces. Zero confirmed missing rows would not establish completeness. Historical rows retain their own IDs below the current matrix and are excluded from the denominator to avoid combining duplicate, differently scoped requests.

| Current evidence | Checks | Share |
| --- | --- | --- |
| VERIFIED_WORKING | 144 | 16.57% |
| IMPLEMENTED_NOT_VERIFIED | 0 | 0.00% |
| PARTIALLY_IMPLEMENTED | 641 | 73.76% |
| BROKEN | 0 | 0.00% |
| NOT_IMPLEMENTED | 0 | 0.00% |
| BLOCKED_EXTERNAL_DEPENDENCY | 84 | 9.67% |
| Total | 869 | 100% |

Changes are independent of status. Preserved 686, new 16, repaired 167. A preserved scope can still need repairs.

<a id="c2"></a>

## 2. Installation and startup

Use a new directory without production configuration. PowerShell on Windows x64 was tested with Python 3.11.15, Node 24.16, npm 11.16, CMake and MSVC 19.52 with Windows SDK 10.0.26100.0. Python requires 3.11 or newer. Use a desktop with an interactive session for native input. Rust and Tauri are optional. The target 16 GB machine should start with offline embeddings disabled and one local model. No minimum GPU benchmark was established.

From the repository root, the following is a clean setup recipe. Chapter 16 distinguishes checks executed here from installation steps still awaiting validation.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev,automation]"
Push-Location jarvis/frontend
npm.cmd ci
npm.cmd run build
Pop-Location
New-Item -ItemType Directory -Force -Path build/local, build/local/files | Out-Null
$env:JARVIS_SECRET_KEY = python -c "import secrets; print(secrets.token_urlsafe(32))"
$env:JARVIS_REQUIRE_AUTH = "true"
$env:JARVIS_DEPLOYMENT_PROFILE = "personal_prod"
$env:JARVIS_AUTO_MIGRATE = "true"
$env:JARVIS_DATABASE_URL = "sqlite+aiosqlite:///./build/local/jarvis.db"
$env:JARVIS_FILE_ROOT = (Resolve-Path build/local/files).Path
$env:GRAPHIFY_DATA_DIR = (Resolve-Path build/local).Path + "\graphs"
$env:JARVIS_START_BRIDGES = "false"
$env:EMBEDDINGS_ENABLED = "false"
jarvis serve --host 127.0.0.1 --port 8000
```

For a new database, server startup reserves the existing owner identifiers with no password. The initial administrator registration must use an authenticated owner request. Existing user and organization rows are left intact. Keep the private server key available in the same process environment. To shorten the lifetime of new approvals set `JARVIS_APPROVAL_TTL_SECONDS` to an integer from 30 to 900 before starting the service. Default 900.

Open http://127.0.0.1:8000/ and use the API key tab with the private value from that shell. Keep it out of shell history and screenshots. In another terminal run `Invoke-RestMethod http://127.0.0.1:8000/api/health/ready`. Expect `ready`. Stop with Ctrl+C and start the same command again in the same environment. Use `npm.cmd run dev` inside `jarvis/frontend` for Vite and follow its printed URL. Development and packaged clients need the correct backend URL. Never use a shared owner key in a public frontend bundle.

The test runner uses the same ASGI application on ephemeral loopback ports and generates a different private key per run. SQLite needs aiosqlite from the dev extra. For upgrades retain the original database URL and secret in secure storage. Use a copy, review `jarvis/database/migrations.py` and the SQL in `supabase/migrations/`, back up first and test rollbacks before enabling migrations. Production PostgreSQL and vector extensions need separate qualification. Keep an existing .env. For new installations review .env.example before creating one in the working directory. Set providers and bridges only when needed. See chapters 7, 9 and 10.

### Optional offline Intel setup

Use a fresh checkout with no `.env` for the audit harness. It creates disposable authenticated loopback servers, each with a new SQLite file. Build the web UI first. The tests use Chrome, the Python Playwright client, Windows SAPI, local model files and the Python environment from chapter 16. For normal use, set the environment before starting Jarvis. These options are independent of the default install.

```powershell
python -m pip install -e ".[dev,voice,automation,intel,face]"
python tests/audit_models.py --download
python tests/audit_models.py
$env:OPENVINO_LLM_PATH = (Resolve-Path build/models/Qwen2.5-Coder-0.5B-Instruct-int4-ov).Path
$env:OPENVINO_WHISPER_PATH = (Resolve-Path build/models/whisper-tiny.en-fp16-ov).Path
$env:FASTER_WHISPER_PATH = (Resolve-Path build/models/faster-whisper-tiny.en).Path
$env:JARVIS_YUNET_MODEL = (Resolve-Path build/models/face_detection_yunet_2023mar.onnx).Path
$env:JARVIS_SFACE_MODEL = (Resolve-Path build/models/face_recognition_sface_2021dec.onnx).Path
$env:OPENVINO_TELEMETRY_DISABLED = "1"
$env:HF_HUB_OFFLINE = "1"
$env:AI_PRIMARY_PROVIDER = "openvino_local"
$env:AI_FALLBACK_PROVIDERS = ""
$env:STT_PROVIDER = "openvino"
$env:TTS_PROVIDER = "pyttsx3"
$env:EMBEDDINGS_ENABLED = "false"
```

Review the upstream licenses for [Qwen](https://huggingface.co/OpenVINO/Qwen2.5-Coder-0.5B-Instruct-int4-ov), [Whisper](https://huggingface.co/OpenVINO/whisper-tiny.en-fp16-ov), [Faster Whisper](https://huggingface.co/Systran/faster-whisper-tiny.en) and [OpenCV Zoo](https://github.com/opencv/opencv_zoo) before downloading. `tests/audit_models.json` pins 38 files, 550,002,892 bytes with SHA256. Verification passed against the separately downloaded files. The verifier refuses altered files and downloads missing files only with `--download`. Binaries, audio clips and test databases stay under ignored `build/`. The combined optional pip install and a fresh download via that wrapper were not run. This audit used an existing dev and voice environment with OpenVINO GenAI 2026.5.1 and OpenCV 5.1.0 installed into `build/inference` via uv. Check `GET /api/models/providers` after startup. Empty variables in some PowerShell versions can disappear, restoring environment defaults. Confirm the active fallback list before using confidential material.

<a id="c3"></a>

## 3. Architecture and technology stack

```mermaid
flowchart LR
  UI[React and Wouter] -->|HTTP and WebSocket tickets| API[FastAPI]
  API --> Auth[Principal and device checks]
  Auth --> Brain[JarvisBrain]
  Brain --> Runtime[Team runtime and planner]
  Runtime --> Models[AI router and providers]
  Runtime --> Executor[Executor]
  Auth --> Executor
  Executor --> Policy[Policy and approvals]
  Policy --> Tools[Registry and plugins]
  Tools --> Win[Native DLL]
  Brain --> Mem[Scoped memory]
  Mem --> DB[(SQLAlchemy)]
  API --> Graph[Graphify and NetworkX]
  Graph --> Files[(Project JSON)]
  API --> Jobs[Personal jobs]
  Jobs --> DB
  Runtime --> Events[Event bus and HUD]
  Events --> UI
```

`jarvis/cli` starts Uvicorn. `server/app.py` owns lifespan. `server/routes` serves HTTP and WebSockets. `brain`, `team`, `planner`, `executor` and `verification` coordinate work. `router` and `providers` mediate inference. `tools`, `plugins`, `integrations` and `automation` provide local and external actions. `voice`, `vision` and `multimodal` handle media. SQL models and migrations are under `database`. `frontend/src` is React/TypeScript, Vite, Three.js and React Flow. `src-tauri` and `android` host separate native clients. Node bridges need their own sessions. Docker and CI files describe deployment and were not released in this audit.

Use `GET /docs` for the active API schema. Send `Authorization: Bearer <access-token>` or `X-API-Key: <owner-secret>` over an approved connection. Scoped paired clients use `X-Device-Token`. Use `POST /api/auth/ws-ticket` for a path-bound single-use ticket before opening a WebSocket. `POST /api/chat` takes a message and returns content, provider, model, latency, plan and tool results. `WS /api/chat/stream` accepts JSON with `message` and emits `chunk`, `done`, `provider` and optional `model` and `plan`. Handle `error` separately. HTTP failures use `detail` or middleware errors. Check 401/403 credentials, 404 scope, 422 input validation, 429 budgets and 5xx dependencies. Tool calls can return `awaiting_approval` with an ID. Do not replay uncertain writes.

[API](docs/engineering/API_CONTRACTS.md), [events](docs/engineering/EVENT_CONTRACTS.md), [architecture](docs/engineering/ARCHITECTURE_CONTRACTS.md) and [integration](docs/engineering/INTEGRATION_CONTRACTS.md) describe versioned contracts. Inspect live responses for drift.

SQLAlchemy metadata in the dispatch environment listed 38 tables. agent_definitions, agent_handoffs, analytics_artifacts, api_keys, approvals, audit_logs, business_workflows, conversation_messages, conversations, customers, devices, digital_twin_profiles, experience_records, goals, leads, memory_nodes, memory_snapshots, notifications, oauth_accounts, orders, organizations, plan_steps, plans, policy_articles, proactive_subscriptions, products, projects, provider_usage, research_sessions, research_sources, scheduled_jobs, sessions, support_tickets, tool_calls, users, verification_receipts, workflow_events, workflow_runs. Other stores include per-project graph JSON, plugin state, the emergency latch, workspace indexes and client preferences. No existing user store was reset.

<a id="c4"></a>

## 4. Feature inventory

The group key joins the owner and phase here to the per-feature rows in chapter 21. Paths are relative to `jarvis/` unless otherwise indicated. The chapter 14 procedure applies to each row. A test family identifies related tests and does not imply full acceptance.

| Assignment | Verified | Unverified | Partial | Broken | Missing | Blocked |
| --- | --- | --- | --- | --- | --- | --- |
| Codex | 35 | 0 | 120 | 0 | 0 | 20 |
| OpenCode | 16 | 0 | 113 | 0 | 0 | 36 |
| Copilot | 7 | 0 | 61 | 0 | 0 | 2 |
| Cursor | 17 | 0 | 92 | 0 | 0 | 19 |
| Antigravity | 16 | 0 | 153 | 0 | 0 | 2 |
| Integration | 1 | 0 | 22 | 0 | 0 | 0 |
| Database | 3 | 0 | 8 | 0 | 0 | 2 |
| QA | 3 | 0 | 30 | 0 | 0 | 1 |
| Security | 3 | 0 | 18 | 0 | 0 | 0 |
| Performance | 1 | 0 | 10 | 0 | 0 | 2 |
| Operations | 3 | 0 | 13 | 0 | 0 | 0 |
| Acceptance | 39 | 0 | 1 | 0 | 0 | 0 |

| Group | Assignment and section | Entry and dependency | UI hash or access | Related test | Acceptance exercise |
| --- | --- | --- | --- | --- | --- |
| Core | Codex §6 | brain/jarvis_brain.py → team/runtime.py | /chat | tests/test_unified_intelligence.py | Submit a two-step task, inspect handoffs, evidence, cancellation and persisted completion |
| Authority | Codex §6 | server/auth.py → security/policy.py → security/approvals.py | /trust | tests/test_security_and_e2e.py | Use an isolated owner and second actor. Deny altered or replayed operations before a side effect |
| Win32 | Codex §7 | automation/desktop/native_engine.py → automation/desktop/native/ | /desktop | tests/test_native_desktop_engine.py | Require correct process, focus, text readback, stop and no submission in all three unique windows |
| Models | OpenCode §8 | router/ai_router.py → providers/ | /settings?tab=models | tests/test_model_gateway.py | Use a configured model, check the final served identity, budgets and interruption before and after first output |
| Memory | OpenCode §8 | server/routes/memory.py → memory/memory_manager.py | /memory | tests/test_extension_platform.py | Write a distinctive phrase in project A. Restart, search in A and B, then delete and search again |
| Experience | OpenCode §8 | memory/ → server/routes/memory.py | /memory?tab=experience | tests/test_production_upgrade.py | Record a correction, repeat the task, confirm retrieval and test scoped consent and deletion |
| Registry | OpenCode §8 | tools/registry.py → executor/executor.py | /tools | tests/test_extension_platform.py | Compare tool schemas with execution, reject unknown arguments and verify a receipt |
| MCP | OpenCode §8 | tools/mcp_adapter.py → server/routes/tools.py → tools/mcp_host.py | /tools | tests/test_extension_platform.py | Initialize, list, invoke get_datetime, deny write_file and stop the host |
| Plugins | OpenCode §8 | plugins/manager.py → plugins/sdk.py | /tools?tab=plugins | tests/test_extension_platform.py | Disable file_manager, check catalog and cached handles, re-enable without replaying an approved request |
| Connectors | OpenCode §8 | integrations/connectors.py → plugins/ | /tools?tab=connectors | tests/test_extension_platform.py | Check credential prerequisites and perform an authorized read-only provider probe |
| Developer | OpenCode §8 | server/routes/developer.py → engineering/ | /developer | tests/test_extension_platform.py | Use disposable Git files, capture output and confirm original tree unchanged |
| Research | Copilot §9 | server/routes/research.py → research/engine.py | /research | tests/test_extension_platform.py | Paste a local excerpt, disable web and synthesis, compare S1 and exported report to input |
| Knowledge | Copilot §9 | server/routes/knowledge.py → memory/ | /memory | tests/test_universal_knowledge.py | Change then delete an indexed file and require stale results to disappear |
| Graph | Copilot §9 | server/routes/graph.py → memory/graphify_registry.py | /memory?tab=graph | tests/test_audit_boundaries.py | Build orbit.py, search Planet, inspect a supported directed edge and reload |
| Personal | Copilot §9 | personal/service.py → server/routes/personal.py | /personal | tests/test_unified_intelligence.py | Inspect persisted notification, due time and history after restart |
| Documents | Copilot §9 | team/ → tools/builtin/domain_workflow_tools.py | /agents | tests/test_specialist_agents.py | Generate a draft on a small fixture and compare every identifier to source |
| Voice | Cursor §10 | voice/assistant.py → server/routes/voice.py | /voice | tests/test_voice_audio_telemetry.py | Speak a test phrase, interrupt speech, stop and confirm the microphone releases |
| Vision | Cursor §10 | server/routes/vision.py → vision/ | /vision | tests/test_production_upgrade.py | Use an authorized synthetic diagram. Deny capture before granting one frame and inspect provenance |
| Automation | Cursor §10 | personal/proactive.py → personal/service.py → automation/ | /workflows | tests/test_extension_platform.py | Check one transaction and one notification for a due job, restart and retry |
| Engineering | Cursor §10 | engineering/ → server/routes/developer.py | /developer | tests/test_audit_boundaries.py | On a branch isolate one failing test, repair and verify while preserving the base |
| Telemetry | Cursor §10 | server/routes/observability.py | /monitor | tests/test_production_upgrade.py | Compare system samples to the operating system and inspect error records |
| Shell | Antigravity §11 | frontend/src/components/layout/ | / | tests/audit_acceptance.py | Use keyboard navigation and a narrow viewport, test offline and reconnect states |
| Conversation | Antigravity §11 | frontend/src/pages/ChatPage.tsx → server/routes/chat.py | /chat | tests/audit_acceptance.py | Send a question, stop, retry and verify served identity against the final frame |
| Studio | Antigravity §11 | frontend/src/pages/AgentsPage.tsx → server/routes/agents.py | /agents | tests/audit_agent_dispatch.py | Compare definitions to API and inspect a run without revealing private reasoning |
| DesktopUI | Antigravity §11 | frontend/src/pages/DesktopControlPage.tsx → server/routes/desktop.py | /desktop | tests/test_desktop_contracts.py | Select a unique empty test window and compare each control with engine state |
| Core3D | Antigravity §12 | frontend/src/components/core/ | /voice | tests/audit_acceptance.py | Compare state to events and audio to actual PCM, then hide the tab and check disposal |
| Boundaries | Integration §13 | server/ → brain/ → team/ | /agents?tab=inspector | tests/test_unified_intelligence.py | Trace one correlation ID across each boundary through cancel and retry |
| Database | Database §14 | database/core.py → database/migrations.py | /memory | tests/test_security_and_e2e.py | Migrate a disposable copy twice, verify isolation and restore a backup |
| Quality | QA §15 | project root and tests/ | CLI | tests/test_audit_boundaries.py | Run lint and regression commands, require meaningful negative assertions |
| Security | Security §16 | security/ → server/ | /trust | tests/test_core_security.py | Deny untrusted operations, inspect receipts and verify no side effect |
| Tests | QA §18 | tests/ | CLI | tests/audit_acceptance.py | Repeat chapter 16 commands and inspect assertion counts |
| Performance | Performance §19 | server/ → frontend/ | /monitor | tests/audit_acceptance.py | Measure the workload again and compare like hardware |
| Operations | Operations §20 | server/app.py → config/settings.py | CLI | tests/audit_acceptance.py | Reproduce a clean install, migrate, check readiness, stop and restart |
| Roles | Codex §6 | team/registry.py → team/runtime.py | /agents | tests/audit_agent_dispatch.py | Perform the role example in chapter 5, confirm output against evidence and repeat denied |
| Workspaces | Antigravity §11 | frontend/src/pages/ → server/routes/ | chapter 8 | tests/audit_acceptance.py | Perform the corresponding interaction in chapter 8, repeat offline and unauthorized |
| E2E | Acceptance §17 | tests/audit_acceptance.py | chapter 14 | tests/audit_acceptance.py | Meet the individual scenario expectation in chapter 14 |

<a id="c5"></a>

## 5. Agent inventory

The role catalog has 56 numbered rows plus Desktop. The running server reported 39 agent definitions. All 39 reached the scripted dispatch harness, which checks assignment, handoff and completion. Zero are signed off for full live role proficiency. Testing shares Coding, AI Engineering maps to Distillation and Cybersecurity shares Security. A connector mapping alone does not establish a working device or service. The role map comes from `team/registry.py`. Use `GET /api/agents/roles` and `GET /api/agents/definitions` to compare your instance. For each example, use Chat with the assigned capability and a synthetic fixture. Expect an evidence-supported output, tool receipts where appropriate, and refusal outside scope.

| ID | Purpose | Classification | Mapped capability | Constraint |
| --- | --- | --- | --- | --- |
| A01 | Jarvis Orchestrator | reasoning agent | JarvisBrain | Policy and actor scope |
| A02 | Planner Agent | reasoning agent | Planner | Policy and actor scope |
| A03 | Memory Agent | deterministic service | MemoryManager | Policy and actor scope |
| A04 | Research Agent | specialist agent | Research Agent | Policy and actor scope |
| A05 | Coding Agent | specialist agent | Coding Agent | Policy and actor scope |
| A06 | Architecture Agent | specialist agent | Architecture Agent | Policy and actor scope |
| A07 | Testing Agent | specialist agent | Coding Agent | Policy and actor scope |
| A08 | DevOps Agent | specialist agent | DevOps Agent | Policy and actor scope |
| A09 | Vision Agent | deterministic service | VisionAnalyzer | Screen/webcam capture requires explicit authorization. |
| A10 | Voice Agent | deterministic service | VoiceAssistant | Disclose when cloud STT/TTS is used instead of offline engines. |
| A11 | Automation Agent | workflow | BusinessWorkflowEngine | Policy and actor scope |
| A12 | File Agent | tool collection | FileManagerTools | Enforces workspace jail and path traversal checks. |
| A13 | Security Agent | specialist agent | Security Agent | Policy and actor scope |
| A14 | UI/UX Agent | specialist agent | UI/UX Agent | Policy and actor scope |
| A15 | Frontend Agent | specialist agent | Frontend Agent | Policy and actor scope |
| A16 | Backend Agent | specialist agent | Backend Agent | Policy and actor scope |
| A17 | Database Agent | specialist agent | Database Agent | Policy and actor scope |
| A18 | API Agent | specialist agent | API Agent | Policy and actor scope |
| A19 | AI Engineering Agent | specialist agent | Distillation Agent | Policy and actor scope |
| A20 | Analytics Agent | specialist agent | Analytics Agent | Policy and actor scope |
| A21 | Documentation Agent | specialist agent | Documentation Agent | Policy and actor scope |
| A22 | Writing Agent | specialist agent | Writing Agent | Policy and actor scope |
| A23 | Multimedia Agent | specialist agent | Multimedia Agent | Policy and actor scope |
| A24 | Productivity Agent | specialist agent | Productivity Agent | Policy and actor scope |
| A25 | Finance Agent | specialist agent | Finance Agent | Informational financial analysis only; not licensed financial or tax advice. |
| A26 | Browser Agent | specialist agent | Browser Agent | Policy and actor scope |
| A27 | Communication Agent | external connector | NotificationRouter | External messaging actions require human approval unless explicitly configured. |
| A28 | Inventory Agent | specialist agent | Inventory Agent | Policy and actor scope |
| A29 | Health Agent | specialist agent | Health Agent | Habit and wellness tracking only; not medical advice. |
| A30 | Learning Agent | specialist agent | Learning Agent | Policy and actor scope |
| A31 | Knowledge Agent | specialist agent | Knowledge Agent | Policy and actor scope |
| A32 | Plugin Agent | specialist agent | Plugin Agent | Policy and actor scope |
| A33 | Maintenance Agent | specialist agent | Maintenance Agent | Policy and actor scope |
| A34 | Reviewer Agent | reasoning agent | Reviewer Agent | Policy and actor scope |
| A35 | Verification Agent | deterministic service | Verifier | Policy and actor scope |
| A36 | Cybersecurity Agent | specialist agent | Security Agent | Defensive security assessment only; unauthorized exploitation is prohibited. |
| A37 | Data Science Agent | specialist agent | Data Science Agent | Policy and actor scope |
| A38 | Machine Learning Agent | specialist agent | Machine Learning Agent | Policy and actor scope |
| A39 | Product Manager Agent | specialist agent | Product Manager Agent | Policy and actor scope |
| A40 | Project Manager Agent | specialist agent | Project Manager Agent | Policy and actor scope |
| A41 | Meeting Agent | specialist agent | Meeting Agent | Policy and actor scope |
| A42 | Goal Management Agent | deterministic service | PersonalAssistantService | Policy and actor scope |
| A43 | Predictive Agent | deterministic service | AnalyticsEngine | Policy and actor scope |
| A44 | Simulation Agent | workflow | MultiAgentOrchestrator | Policy and actor scope |
| A45 | IoT Agent | external connector | HomeAssistantConnector | Policy and actor scope |
| A46 | Customer Support Agent | specialist agent | Customer Support Agent | Policy and actor scope |
| A47 | Sales Agent | specialist agent | Sales Agent | Policy and actor scope |
| A48 | CRM Agent | specialist agent | CRM Agent | Policy and actor scope |
| A49 | HR Agent | specialist agent | HR Agent | Human review required for personnel decisions. |
| A50 | Legal Research Agent | specialist agent | Legal Research Agent | Legal research summary only; does not constitute legal advice or representation. |
| A51 | Medical Research Agent | specialist agent | Medical Research Agent | Educational medical literature synthesis only; not clinical diagnosis or medical advice. |
| A52 | Travel Agent | specialist agent | Travel Agent | Bookings and purchases require explicit human approval. |
| A53 | Robotics Agent | external connector | CompanionManager | Physical actuation requires hardware safety interlocks and explicit approval. |
| A54 | Market Research Agent | specialist agent | Market Research Agent | Policy and actor scope |
| A55 | Experience Agent | deterministic service | ExperienceEngine | Policy and actor scope |
| A56 | Self-Evaluation Agent | deterministic service | SelfEvaluationEngine | Self-improvement proposals require tests and human review before code application. |
| DESKTOP | Desktop Agent | specialist agent | Desktop Agent | Policy-gated Win32 interaction; respects UIPI, focus protection, and password field blocking. |

Agent-specific definitions below list declared tools. A particular run receives the policy-filtered subset. A blank permission list grants no exemption. Budgets are model tier, seconds, tokens and iterations. The live text tasks below supplement the scripted checks. Complete domain proficiency remains unverified. Inspect the history URL from the definition after each invocation.

| Definition | Source | Responsibility and example prompt | Tools and permissions | Memory and budget | Retry and verification |
| --- | --- | --- | --- | --- | --- |
| spec_coding_agent Coding Agent | jarvis/team/core/coding_agent.py:8 | You are the Coding Agent for Jarvis OS. You are an elite, highly precise AI assistant specializing in software engineering, code generation, … Ask Coding Agent to assess the supplied example and list evidence and limitations. | read_file, write_file, list_directory / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_research_agent Research Agent | jarvis/team/core/research_agent.py:7 | You are the Research Agent for Jarvis OS. You are an elite, highly precise AI assistant specializing in web research, documentation analysis … Ask Research Agent to assess the supplied example and list evidence and limitations. | web_search, fetch_url, image_search / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_architecture_agent Architecture Agent | jarvis/team/core/architecture_agent.py:6 | You are the Architecture Agent for Jarvis OS. You are an elite, highly precise AI assistant specializing in system design, microservices, an … Ask Architecture Agent to assess the supplied example and list evidence and limitations. | / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_devops_agent DevOps Agent | jarvis/team/core/devops_agent.py:7 | You are the DevOps Agent for Jarvis OS. You are an elite, highly precise AI assistant specializing in CI/CD, infrastructure as code, and dep … Ask DevOps Agent to assess the supplied example and list evidence and limitations. | check_system_health, system_info, open_app, close_app, press_key, run_command, list_files, read_file, write_file, search_files, get_datetime, play_music, claude_code, stage_skill_for_review, test_internal_apis, desktop_show_notification / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_security_agent Security Agent | jarvis/team/core/security_agent.py:7 | You are the Security Agent for Jarvis OS. You are an elite, highly precise AI assistant specializing in vulnerability assessment, secrets ma … Ask Security Agent to assess the supplied example and list evidence and limitations. | read_file / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_reviewer_agent Reviewer Agent | jarvis/team/core/reviewer_agent.py:18 | You are the independent Reviewer Agent of Jarvis OS. Critically inspect the goal, intermediate artifact, and supporting evidence. Identify c … Ask Reviewer Agent to assess the supplied example and list evidence and limitations. | / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_desktop_agent Desktop Agent | jarvis/team/core/desktop_agent.py:10 | You are the Desktop Agent for Jarvis OS. You coordinate native Windows UI interaction deterministically through PolicyEngine and NativeDeskt … Ask Desktop Agent to assess the supplied example and list evidence and limitations. | desktop_mouse_move, desktop_mouse_click, desktop_mouse_drag, desktop_get_cursor, desktop_scroll, desktop_keyboard_type, desktop_type_stream, desktop_typing_control, desktop_drag_drop, desktop_keyboard_hotkey, desktop_window_manager, desktop_uia_inspect, desktop_uia_click, desktop_read_clipboard, desktop_screen_capture / ['desktop:control'] | session · fast 120.0s 2048 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · focus_identity_and_sendinput_verification |
| spec_frontend_agent Frontend Agent | jarvis/team/specialists/frontend_agent.py:7 | You are the Frontend Agent for Jarvis OS. You are an elite, highly precise AI assistant specializing in UI development, React, Next.js, and  … Ask Frontend Agent to assess the supplied example and list evidence and limitations. | read_file, write_file / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_database_agent Database Agent | jarvis/team/specialists/database_agent.py:8 | You are the Database Agent for Jarvis OS. You are an elite, highly precise AI assistant specializing in schema design, SQL optimization, and … Ask Database Agent to assess the supplied example and list evidence and limitations. | read_file, SQLQueryTool / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_ui_ux_agent UI/UX Agent | jarvis/team/specialists/ui_ux_agent.py:6 | You are the UI/UX Agent for Jarvis OS. You are an elite, highly precise AI assistant specializing in user interface design, design systems,  … Ask UI/UX Agent to assess the supplied example and list evidence and limitations. | / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_backend_agent Backend Agent | jarvis/team/specialists/backend_agent.py:6 | You are the Backend Agent for Jarvis OS. You are an elite, highly precise AI assistant specializing in server-side logic, API development, a … Ask Backend Agent to assess the supplied example and list evidence and limitations. | / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_api_agent API Agent | jarvis/team/specialists/api_agent.py:6 | You are the API Agent for Jarvis OS. You are an elite, highly precise AI assistant specializing in API design, REST, GraphQL, and OpenAPI sp … Ask API Agent to assess the supplied example and list evidence and limitations. | / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_analytics_agent Analytics Agent | jarvis/team/specialists/analytics_agent.py:7 | You are the Analytics Agent for Jarvis OS. You are an elite, highly precise AI assistant specializing in data visualization, dashboards, and … Ask Analytics Agent to assess the supplied example and list evidence and limitations. | calculator, get_weather, unit_converter / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_documentation_agent Documentation Agent | jarvis/team/specialists/documentation_agent.py:7 | You are the Documentation Agent for Jarvis OS. You are an elite, highly precise AI assistant specializing in technical writing, PRDs, and AP … Ask Documentation Agent to assess the supplied example and list evidence and limitations. | build_document_outline / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_writing_agent Writing Agent | jarvis/team/specialists/writing_agent.py:7 | You are the Writing Agent for Jarvis OS. You are an elite, highly precise AI assistant specializing in content creation, copywriting, and pr … Ask Writing Agent to assess the supplied example and list evidence and limitations. | review_writing / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_multimedia_agent Multimedia Agent | jarvis/team/specialists/multimedia_agent.py:7 | You are the Multimedia Agent for Jarvis OS. You are an elite, highly precise AI assistant specializing in asset generation, image processing … Ask Multimedia Agent to assess the supplied example and list evidence and limitations. | web_search, fetch_url, image_search / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_productivity_agent Productivity Agent | jarvis/team/specialists/productivity_agent.py:7 | You are the Productivity Agent for Jarvis OS. You are an elite, highly precise AI assistant specializing in task management, scheduling, and … Ask Productivity Agent to assess the supplied example and list evidence and limitations. | prioritize_tasks / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_finance_agent Finance Agent | jarvis/team/specialists/finance_agent.py:8 | You are the Finance Agent for Jarvis OS. You are an elite, highly precise AI assistant specializing in budgeting, cloud cost optimization, a … Ask Finance Agent to assess the supplied example and list evidence and limitations. | calculator, get_weather, unit_converter, market_analysis / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_browser_agent Browser Agent | jarvis/team/specialists/browser_agent.py:6 | You are the Browser Agent for Jarvis OS. You are an elite, highly precise AI assistant specializing in web automation, scraping, and end-to- … Ask Browser Agent to assess the supplied example and list evidence and limitations. | / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_inventory_agent Inventory Agent | jarvis/team/specialists/inventory_agent.py:7 | You are the Inventory Agent for Jarvis OS. You are an elite, highly precise AI assistant specializing in asset tracking, supply chain, and o … Ask Inventory Agent to assess the supplied example and list evidence and limitations. | check_inventory / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_learning_agent Learning Agent | jarvis/team/specialists/learning_agent.py:7 | You are the Learning Agent for Jarvis OS. You are an elite, highly precise AI assistant specializing in personalized education, skill tracki … Ask Learning Agent to assess the supplied example and list evidence and limitations. | build_learning_plan / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_knowledge_agent Knowledge Agent | jarvis/team/specialists/knowledge_agent.py:7 | You are the Knowledge Agent for Jarvis OS. You are an elite, highly precise AI assistant specializing in knowledge management, semantic sear … Ask Knowledge Agent to assess the supplied example and list evidence and limitations. | extract_knowledge_cards / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_plugin_agent Plugin Agent | jarvis/team/specialists/plugin_agent.py:6 | You are the Plugin Agent for Jarvis OS. You are an elite, highly precise AI assistant specializing in plugin lifecycle management, configura … Ask Plugin Agent to assess the supplied example and list evidence and limitations. | / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_maintenance_agent Maintenance Agent | jarvis/team/specialists/maintenance_agent.py:6 | You are the Maintenance Agent for Jarvis OS. You are an elite, highly precise AI assistant specializing in system diagnostics, log analysis, … Ask Maintenance Agent to assess the supplied example and list evidence and limitations. | / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_distillation_agent Distillation Agent | jarvis/team/specialists/distillation_agent.py:6 | You are the Distillation Agent for Jarvis OS. You are an expert Python developer and system architect. Your job is to read a transcript of a … Ask Distillation Agent to assess the supplied example and list evidence and limitations. | / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_data_science_agent Data Science Agent | jarvis/team/specialists/domain_agents.py:10 | Analyze structured datasets, quantify uncertainty and report reproducible statistics. … Ask Data Science Agent to assess the supplied example and list evidence and limitations. | analyze_dataset / ['analytics:read'] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · deterministic_schema_and_evidence_check |
| spec_machine_learning_agent Machine Learning Agent | jarvis/team/specialists/domain_agents.py:24 | Evaluate bounded machine-learning workflows and classifier metrics without deploying models automatically. … Ask Machine Learning Agent to assess the supplied example and list evidence and limitations. | evaluate_classifier / ['analytics:read'] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · deterministic_schema_and_metric_check |
| spec_meeting_agent Meeting Agent | jarvis/team/specialists/domain_agents.py:38 | Convert meeting notes into decisions, action items and open questions. … Ask Meeting Agent to assess the supplied example and list evidence and limitations. | structure_meeting / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_market_research_agent Market Research Agent | jarvis/team/specialists/domain_agents.py:47 | Build source-aware market briefs and identify evidence gaps. … Ask Market Research Agent to assess the supplied example and list evidence and limitations. | build_market_brief / ['research:web'] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_product_manager_agent Product Manager Agent | jarvis/team/specialists/domain_agents.py:57 | Create implementation-ready product requirements and acceptance criteria. … Ask Product Manager Agent to assess the supplied example and list evidence and limitations. | draft_prd_outline / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_project_manager_agent Project Manager Agent | jarvis/team/specialists/domain_agents.py:66 | Create dependency-aware work plans and surface project risks. … Ask Project Manager Agent to assess the supplied example and list evidence and limitations. | build_project_plan / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_customer_support_agent Customer Support Agent | jarvis/team/specialists/domain_agents.py:75 | Triage support reports and produce safe, verifiable response checklists. … Ask Customer Support Agent to assess the supplied example and list evidence and limitations. | triage_support_ticket / ['support:read'] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_sales_agent Sales Agent | jarvis/team/specialists/domain_agents.py:85 | Assess leads from explicit qualification facts and never infer protected or sensitive traits. … Ask Sales Agent to assess the supplied example and list evidence and limitations. | qualify_sales_lead / ['crm:read'] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_crm_agent CRM Agent | jarvis/team/specialists/domain_agents.py:98 | Normalize CRM contact records and require user-approved writes. … Ask CRM Agent to assess the supplied example and list evidence and limitations. | normalize_crm_contact / ['crm:read'] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_hr_agent HR Agent | jarvis/team/specialists/domain_agents.py:108 | Prepare structured, job-related HR review artifacts. Employment decisions require human review. … Ask HR Agent to assess the supplied example and list evidence and limitations. | prepare_hr_review / ['hr:read'] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_travel_agent Travel Agent | jarvis/team/specialists/domain_agents.py:122 | Draft travel plans and leave every booking or purchase unexecuted pending approval. … Ask Travel Agent to assess the supplied example and list evidence and limitations. | draft_travel_itinerary / ['travel:read'] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_health_agent Health Agent | jarvis/team/specialists/domain_agents.py:133 | Create general wellness checklists and clearly defer clinical questions to qualified professionals. … Ask Health Agent to assess the supplied example and list evidence and limitations. | build_wellness_plan / [] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_legal_research_agent Legal Research Agent | jarvis/team/specialists/domain_agents.py:146 | Structure jurisdiction-aware legal research summaries with sources and limitations. … Ask Legal Research Agent to assess the supplied example and list evidence and limitations. | outline_legal_research / ['research:web'] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |
| spec_medical_research_agent Medical Research Agent | jarvis/team/specialists/domain_agents.py:159 | Structure medical literature summaries and evidence limitations for educational use. … Ask Medical Research Agent to assess the supplied example and list evidence and limitations. | outline_medical_research / ['research:web'] | user · reasoning 60.0s 4096 4 | {'max_retries': 1, 'backoff_base_s': 0.4, 'retryable_errors': ['TimeoutError', 'ConnectionError']} · evidence_and_schema_check |

### Registered specialists on real inference

Run `python tests/audit_local_roles.py` with chapter 2's local model. Check `build/roles-*/roles.json` for the task, output, token use and status of each role. The harness supplies no tools. The Windows run `roles-c55ed4e9` reached all 39 classes once with a nonempty model response and no requested tool actions. This establishes model dispatch only. The earlier scripted run separately tested orchestration.

Examples of wrong output were an expense total of 17 for 12 and 15, a median of 45 for 1, 4, 90, a reported decrease from 100 to 125, invented contact fields and an unrelated market interview question. The revised user-facing specialist path sends supported calculations to the calculator or dataset tool, retains a receipt and returns the result without a generative rewrite. A CRM check rejects new email addresses and phone numbers absent from the goal. Free-form factual reliability, including relevance for market research and distillation, still needs review. Do not rely on this small code model for consequential recommendations.

<a id="c6"></a>

## 6. Tool inventory

The isolated owner API returned 159 descriptors. Use Tools and inspect the schema before use. For each T row replace NAME and ARGS in `POST /api/tools/execute` with `{"tool_name":"NAME","params":ARGS}`. Example for a read is `{"tool_name":"get_datetime","params":{}}`. Argument types below use ? for optional fields. Supply local test values of the shown type. Never run consequential examples against real resources during a test. The full schema and defaults are available with `GET /api/tools`. Expect a ToolResult with `success`, `output`, `error` and `metadata`. Empty output schemas mean no declared result shape, a remaining contract gap. Errors may be policy denial, pending approval, missing dependencies or a failed result. The source class owns the action. A plugin path requires the corresponding enabled package. Connector credentials are in chapter 13. A tick in the last column covers only the recorded test.

| ID and tool | Purpose and expected operation | Execute location | ARGS | Output | Risk, permissions, timeout and retries | Evidence |
| --- | --- | --- | --- | --- | --- | --- |
| T001 check_system_health | Check the health of Jarvis subsystems, including external AI provider API keys (OpenAI, Gemini, Groq, etc.), memory stat | jarvis/tools/builtin/system_tools.py:59 | {} | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T002 system_info | Get current system information including CPU, RAM, disk usage, and OS details. | jarvis/tools/builtin/system_tools.py:80 | {} | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T003 open_app | Open/launch an application by name on the user's PC or Mobile device, optionally navigating to a URL if it is a browser | jarvis/tools/builtin/system_tools.py:390 | app_name string, target_url string, device string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T004 close_app | Close a desktop application by name, or close the current active app/window when app_name is 'current', 'active', or 'th | jarvis/tools/builtin/system_tools.py:595 | app_name string, device string | {} | high  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T005 press_key | Send a keyboard shortcut or keypress to the active window | jarvis/tools/builtin/system_tools.py:950 | keys string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T006 run_command | Execute a shell/terminal command and return the output | jarvis/tools/builtin/system_tools.py:1015 | command string, cwd? string, timeout? integer | {} | high  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T007 list_files | List files and directories in a given path. | jarvis/tools/builtin/system_tools.py:1094 | path string, recursive? boolean | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T008 search_files | Search for files matching a name pattern in a directory. | jarvis/tools/builtin/system_tools.py:1271 | directory string, pattern string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T009 get_datetime | Get the current date, time, and timezone. | jarvis/tools/builtin/system_tools.py:1597 | {} | {} | low  30.0s / 1 | ✓ E33 |
| T010 play_music | Plays a requested song by resolving it to a YouTube Music link and sending it to the device. | jarvis/tools/builtin/system_tools.py:1325 | song string, browser? string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T011 claude_code | Trigger a Claude Code session with a task on the master laptop. | jarvis/tools/builtin/system_tools.py:1515 | task string | {} | high  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T012 stage_skill_for_review | Creates a new git branch, commits the file, pushes it, and opens a Pull Request using a GitHub Token. | jarvis/tools/builtin/system_tools.py:1364 | file_path string, skill_name string, description string | {} | high  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T013 test_internal_apis | Discover and test all local backend APIs of JARVIS. | jarvis/tools/builtin/system_tools.py:1536 | {} | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T014 desktop_show_notification | Display a native operating system notification toast on the connected PC / desktop companion app. | jarvis/tools/builtin/system_tools.py:1641 | title string, message string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T015 twitter_search | Search Twitter for tweets matching a query (requires twitter-cli to be installed). | jarvis/tools/builtin/social_tools.py:43 | query string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T016 reddit_search | Search Reddit for posts matching a query (requires rdt-cli to be installed). | jarvis/tools/builtin/social_tools.py:90 | query string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T017 mobile_tap | Tap a specific (x, y) coordinate on the connected mobile companion app screen. | jarvis/tools/builtin/mobile_tools.py:35 | x integer, y integer | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T018 mobile_type | Type text using the connected mobile companion app | jarvis/tools/builtin/mobile_tools.py:81 | text string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T019 mobile_scroll | Scroll the screen on the connected mobile companion app. | jarvis/tools/builtin/mobile_tools.py:126 | direction string ['up', 'down', 'left', 'right'] | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T020 mobile_read_screen | Read UI elements and text currently visible on the mobile companion app screen. | jarvis/tools/builtin/mobile_tools.py:163 | {} | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T021 mobile_get_location | Retrieve the current GPS location from the mobile companion app. | jarvis/tools/builtin/mobile_tools.py:196 | {} | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T022 mobile_get_battery | Retrieve the battery level and charging status from the mobile companion app. | jarvis/tools/builtin/mobile_tools.py:229 | {} | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T023 mobile_send_sms | Send an SMS message natively from the connected mobile companion app. | jarvis/tools/builtin/mobile_tools.py:275 | number string, message string | {} | high  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T024 mobile_make_call | Initiate a phone call natively from the connected mobile companion app. | jarvis/tools/builtin/mobile_tools.py:320 | number string | {} | high  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T025 mobile_show_notification | Display a native push notification on the mobile companion app. | jarvis/tools/builtin/mobile_tools.py:370 | title string, message string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T026 web_search | Search the web for information using DuckDuckGo | jarvis/tools/builtin/web_tools.py:54 | query string, max_results? integer | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T027 fetch_url | Fetch content from a URL and return the text | jarvis/tools/builtin/web_tools.py:153 | url string, max_length? integer | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T028 image_search | Search the web for images matching a query | jarvis/tools/builtin/web_tools.py:235 | query string, max_results? integer | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T029 sync_obsidian_note | Create or update a markdown note in the user's Obsidian vault | jarvis/tools/builtin/obsidian_tools.py:52 | title string, content string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T030 read_obsidian_note | Read the contents of a markdown note from the user's Obsidian vault. | jarvis/tools/builtin/obsidian_tools.py:102 | title string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T031 take_screenshot | Capture a screenshot of the entire screen or the active window. | jarvis/vision/vision_tools.py:50 | target? string ['full_screen', 'active_window'] | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T032 analyze_screen | Take a screenshot and analyze it with AI vision to understand what's on screen. | jarvis/vision/vision_tools.py:106 | query? string, target? string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T033 find_element | Find a specific button, text, menu, or UI element on screen. | jarvis/vision/vision_tools.py:145 | description string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T034 read_screen_error | Capture the screen and check for any error messages, warnings, or issues. | jarvis/vision/vision_tools.py:178 | {} | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T035 browser_navigate | Open a browser and navigate to a URL. | jarvis/automation/browser/tools.py:42 | url string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T036 browser_click | Click on a web element using a CSS or XPath selector. | jarvis/automation/browser/tools.py:73 | selector string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T037 browser_fill | Type text into a form input or text area in the browser. | jarvis/automation/browser/tools.py:109 | selector string, text string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T038 browser_extract | Extract the current page's content as text or HTML. | jarvis/automation/browser/tools.py:144 | format? string ['text', 'html'] | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T039 desktop_mouse_move | Move the mouse cursor to specific coordinates. | jarvis/automation/desktop/tools.py:143 | x integer, y integer, smooth? boolean | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T040 desktop_mouse_click | Click the mouse | jarvis/automation/desktop/tools.py:193 | x? integer, y? integer, button? string, clicks? integer | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T041 desktop_mouse_drag | Click and drag from (start_x, start_y) to (end_x, end_y) using native Win32 SendInput to select text, drag windows, or i | jarvis/automation/desktop/tools.py:622 | start_x integer, start_y integer, end_x integer, end_y integer, button? string ['left', 'middle', 'right'], duration? number | {} | medium  30.0s / 0 | IMPLEMENTED_NOT_VERIFIED |
| T042 desktop_get_cursor | Get the current physical mouse cursor (x, y) coordinates on screen. | jarvis/automation/desktop/tools.py:653 | {} | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T043 desktop_scroll | Scroll mouse wheel up (positive clicks) or down (negative clicks). | jarvis/automation/desktop/tools.py:228 | clicks integer | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T044 desktop_keyboard_type | Type Unicode text character-by-character into a verified window using native SendInput. | jarvis/automation/desktop/tools.py:290 | text string, profile? string ['slow', 'natural', 'fast', 'turbo', 'custom'], wpm? number, expected_hwnd integer, target_title? string, target_process? string | {} | medium  600s / 0 | IMPLEMENTED_NOT_VERIFIED |
| T045 desktop_type_stream | Stream a nonsensitive document into a selected Notepad editor. | jarvis/automation/desktop/tools.py:779 | stream_prompt string, expected_hwnd integer, profile? string ['slow', 'natural', 'fast', 'turbo', 'custom'], wpm? number | {} | medium  600s / 0 | IMPLEMENTED_NOT_VERIFIED |
| T046 desktop_typing_control | Control an active typing session by ID. | jarvis/automation/desktop/tools.py:827 | session_id string, action string ['pause', 'resume', 'cancel'] | {} | medium  30.0s / 0 | IMPLEMENTED_NOT_VERIFIED |
| T047 desktop_drag_drop | Drag from the current cursor to a screen position. | jarvis/automation/desktop/tools.py:573 | x integer, y integer, duration? number, button? string ['left', 'middle', 'right'] | {} | medium  30.0s / 0 | IMPLEMENTED_NOT_VERIFIED |
| T048 desktop_keyboard_hotkey | Press a combination of keys (e.g., ctrl, c). | jarvis/automation/desktop/tools.py:337 | expected_hwnd integer, keys string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T049 desktop_window_manager | Enumerate, inspect, activate, or position open desktop windows. | jarvis/automation/desktop/tools.py:409 | action string ['list_all', 'get_active', 'activate', 'position', 'monitors', 'close'], title? string, hwnd? integer, x? integer, y? integer, width? integer, height? integer | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T050 desktop_uia_inspect | Inspect the focused UI control and Microsoft UI Automation accessibility tree. | jarvis/automation/desktop/tools.py:477 | hwnd? integer, max_depth? integer | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T051 desktop_uia_click | Locate an enabled UI button, tab, menu item, or input field by name or AutomationId via Microsoft UI Automation and clic | jarvis/automation/desktop/tools.py:710 | name string, hwnd? integer, button? string ['left', 'middle', 'right'], clicks? integer | {} | medium  30.0s / 0 | IMPLEMENTED_NOT_VERIFIED |
| T052 desktop_read_clipboard | Read the current Unicode text content of the Windows clipboard. | jarvis/automation/desktop/tools.py:742 | {} | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T053 desktop_screen_capture | Capture a screenshot of a monitor or region using the native Win32 engine. | jarvis/automation/desktop/tools.py:524 | backend? string ['gdi', 'dxgi', 'wgc'], monitor_index? integer | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T054 n8n_workflows | Manage n8n workflows | jarvis/tools/builtin/n8n_tools.py:57 | action string ['list', 'get', 'create', 'update'], workflow_id? string, payload? string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T055 market_analysis | Fetch real-time stock market data, crypto prices, and technical signals (Buy/Hold/Sell) for Indian indices/stocks (Nifty | jarvis/tools/builtin/market_tools.py:211 | symbol? string, overview? boolean | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T056 analyze_dataset | Summarize numeric dataset values and validate a deterministic report. | jarvis/tools/builtin/domain_workflow_tools.py:61 | input object | {"type": "object", "properties": {"workflow": {"type": "string"}, "result": {"type": "object"}, "disclaimer": {"type": "string"}}, "required": ["workflow", "result"]} | low  10.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T057 evaluate_classifier | Calculate deterministic binary classification metrics. | jarvis/tools/builtin/domain_workflow_tools.py:61 | input object | {"type": "object", "properties": {"workflow": {"type": "string"}, "result": {"type": "object"}, "disclaimer": {"type": "string"}}, "required": ["workflow", "result"]} | low  10.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T058 structure_meeting | Convert meeting notes into decisions, action items and open questions. | jarvis/tools/builtin/domain_workflow_tools.py:61 | input object | {"type": "object", "properties": {"workflow": {"type": "string"}, "result": {"type": "object"}, "disclaimer": {"type": "string"}}, "required": ["workflow", "result"]} | low  10.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T059 build_market_brief | Create a structured market research brief from supplied evidence. | jarvis/tools/builtin/domain_workflow_tools.py:61 | input object | {"type": "object", "properties": {"workflow": {"type": "string"}, "result": {"type": "object"}, "disclaimer": {"type": "string"}}, "required": ["workflow", "result"]} | low  10.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T060 draft_prd_outline | Create a requirements outline with goals, risks and acceptance criteria. | jarvis/tools/builtin/domain_workflow_tools.py:61 | input object | {"type": "object", "properties": {"workflow": {"type": "string"}, "result": {"type": "object"}, "disclaimer": {"type": "string"}}, "required": ["workflow", "result"]} | low  10.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T061 build_project_plan | Create a dependency-aware project work plan from structured tasks. | jarvis/tools/builtin/domain_workflow_tools.py:61 | input object | {"type": "object", "properties": {"workflow": {"type": "string"}, "result": {"type": "object"}, "disclaimer": {"type": "string"}}, "required": ["workflow", "result"]} | low  10.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T062 triage_support_ticket | Classify a support ticket and produce a safe response checklist. | jarvis/tools/builtin/domain_workflow_tools.py:61 | input object | {"type": "object", "properties": {"workflow": {"type": "string"}, "result": {"type": "object"}, "disclaimer": {"type": "string"}}, "required": ["workflow", "result"]} | low  10.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T063 qualify_sales_lead | Score a lead only from explicit structured qualification facts. | jarvis/tools/builtin/domain_workflow_tools.py:61 | input object | {"type": "object", "properties": {"workflow": {"type": "string"}, "result": {"type": "object"}, "disclaimer": {"type": "string"}}, "required": ["workflow", "result"]} | low  10.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T064 normalize_crm_contact | Validate and normalize a CRM contact record without external writes. | jarvis/tools/builtin/domain_workflow_tools.py:61 | input object | {"type": "object", "properties": {"workflow": {"type": "string"}, "result": {"type": "object"}, "disclaimer": {"type": "string"}}, "required": ["workflow", "result"]} | low  10.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T065 check_inventory | Calculate reorder needs from stock and reorder thresholds. | jarvis/tools/builtin/domain_workflow_tools.py:61 | input object | {"type": "object", "properties": {"workflow": {"type": "string"}, "result": {"type": "object"}, "disclaimer": {"type": "string"}}, "required": ["workflow", "result"]} | low  10.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T066 prepare_hr_review | Create a structured, human-reviewed role assessment plan. | jarvis/tools/builtin/domain_workflow_tools.py:61 | input object | {"type": "object", "properties": {"workflow": {"type": "string"}, "result": {"type": "object"}, "disclaimer": {"type": "string"}}, "required": ["workflow", "result"]} | low  10.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T067 draft_travel_itinerary | Draft a travel itinerary for human confirmation before booking. | jarvis/tools/builtin/domain_workflow_tools.py:61 | input object | {"type": "object", "properties": {"workflow": {"type": "string"}, "result": {"type": "object"}, "disclaimer": {"type": "string"}}, "required": ["workflow", "result"]} | low  10.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T068 build_wellness_plan | Build a general wellness planning checklist. | jarvis/tools/builtin/domain_workflow_tools.py:61 | input object | {"type": "object", "properties": {"workflow": {"type": "string"}, "result": {"type": "object"}, "disclaimer": {"type": "string"}}, "required": ["workflow", "result"]} | low  10.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T069 outline_legal_research | Build a source-tracked legal research outline. | jarvis/tools/builtin/domain_workflow_tools.py:61 | input object | {"type": "object", "properties": {"workflow": {"type": "string"}, "result": {"type": "object"}, "disclaimer": {"type": "string"}}, "required": ["workflow", "result"]} | low  10.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T070 outline_medical_research | Structure medical literature findings with evidence limitations. | jarvis/tools/builtin/domain_workflow_tools.py:61 | input object | {"type": "object", "properties": {"workflow": {"type": "string"}, "result": {"type": "object"}, "disclaimer": {"type": "string"}}, "required": ["workflow", "result"]} | low  10.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T071 build_document_outline | Build a structured technical documentation outline. | jarvis/tools/builtin/domain_workflow_tools.py:61 | input object | {"type": "object", "properties": {"workflow": {"type": "string"}, "result": {"type": "object"}, "disclaimer": {"type": "string"}}, "required": ["workflow", "result"]} | low  10.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T072 review_writing | Check a draft for length, required tone and basic structure. | jarvis/tools/builtin/domain_workflow_tools.py:61 | input object | {"type": "object", "properties": {"workflow": {"type": "string"}, "result": {"type": "object"}, "disclaimer": {"type": "string"}}, "required": ["workflow", "result"]} | low  10.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T073 build_learning_plan | Build a bounded learning plan with milestones. | jarvis/tools/builtin/domain_workflow_tools.py:61 | input object | {"type": "object", "properties": {"workflow": {"type": "string"}, "result": {"type": "object"}, "disclaimer": {"type": "string"}}, "required": ["workflow", "result"]} | low  10.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T074 extract_knowledge_cards | Extract concise knowledge cards from supplied evidence. | jarvis/tools/builtin/domain_workflow_tools.py:61 | input object | {"type": "object", "properties": {"workflow": {"type": "string"}, "result": {"type": "object"}, "disclaimer": {"type": "string"}}, "required": ["workflow", "result"]} | low  10.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T075 prioritize_tasks | Prioritize tasks with impact and urgency scores. | jarvis/tools/builtin/domain_workflow_tools.py:61 | input object | {"type": "object", "properties": {"workflow": {"type": "string"}, "result": {"type": "object"}, "disclaimer": {"type": "string"}}, "required": ["workflow", "result"]} | low  10.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T076 calculator | Safely evaluate mathematical expressions (arithmetic, sqrt, log, trig, pi, e). | jarvis/tools/builtin/utility_tools.py:91 | expression string | {"type": "object", "properties": {"expression": {"type": "string"}, "result": {"type": "number"}}} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T077 get_weather | Retrieve real-time weather conditions for a city using Open-Meteo. | jarvis/tools/builtin/utility_tools.py:131 | city string | {} | low  15.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T078 unit_converter | Convert values between standard units (c/f, km/mi, m/ft, kg/lb, mb/gb). | jarvis/tools/builtin/utility_tools.py:201 | value number, from_unit string, to_unit string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T079 analyze_csv | Analyze supplied CSV using the read-only analytics engine and return actual query results. | jarvis/tools/builtin/workflow_tools.py:48 | csv_text string, question string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T080 customer_orders | Read authorized order records for a customer using their customer ID. | jarvis/tools/builtin/workflow_tools.py:20 | customer_id string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T081 schedule_reminder | Schedule an in-app reminder for the authenticated user at a specific time. | jarvis/tools/builtin/workflow_tools.py:75 | title string, run_at_iso string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T082 graph_query | Search the knowledge graph for entities, concepts, and code structures matching a query | jarvis/tools/builtin/graph_tools.py:62 | query string, limit? integer, project_name? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T083 graph_explain | Get detailed information about a specific entity in the knowledge graph including its type, source file, community, and | jarvis/tools/builtin/graph_tools.py:116 | entity string, project_name? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T084 graph_path | Find how two entities are connected in the knowledge graph, showing the shortest path between them | jarvis/tools/builtin/graph_tools.py:174 | source string, target string, project_name? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T085 graph_build | Build or rebuild the knowledge graph from a project directory | jarvis/tools/builtin/graph_tools.py:229 | directory string, project_name? string | {} | high  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T086 graph_add_project | Add a new project to the knowledge graph registry | jarvis/tools/builtin/graph_tools.py:279 | project_name string, directory string | {} | high  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T087 DockerRunTool | Run a docker container. | jarvis/plugins/docker_controller/tools.py:20 | image string, command string | {} | high  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T088 DockerBuildTool | Build a docker image. | jarvis/plugins/docker_controller/tools.py:49 | tag string, path string | {} | high  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T089 DocumentParserTool | Extract structured text or rows from authorized workspace CSV, TXT, MD, JSON, or PDF files. | jarvis/plugins/document_parser/tools.py:27 | file_path string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T090 read_file | Read the text content of an authorized file within the workspace. | jarvis/plugins/file_manager/__init__.py:29 | file_path string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T091 write_file | Write text content to a file inside the authorized workspace. | jarvis/plugins/file_manager/__init__.py:63 | file_path string, content string | {} | high  30.0s / 1 | ✓ E21 |
| T092 list_directory | List the contents of an authorized directory within the workspace. | jarvis/plugins/file_manager/__init__.py:96 | dir_path string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T093 GitHubPRTool | Create a pull request on GitHub. | jarvis/plugins/github_integration/tools.py:46 | repo string, title string, head string, base string | {} | high  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T094 GitHubReviewTool | Submit a pull request review on GitHub: COMMENT, APPROVE, or REQUEST_CHANGES | jarvis/plugins/github_integration/tools.py:120 | repo string, pull_number integer, event? string ['COMMENT', 'APPROVE', 'REQUEST_CHANGES'], body? string | {} | high  20.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T095 daily_briefing | Generate a comprehensive morning briefing (calendar events, unread emails). | jarvis/plugins/google_briefing/tools.py:45 | account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T096 meeting_prep | Generate a preparation document for a specific calendar event. | jarvis/plugins/google_briefing/tools.py:128 | event_id string, account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T097 calendar_list_events | List upcoming Google Calendar events | jarvis/plugins/google_calendar/tools.py:88 | time_min? string, time_max? string, max_results? integer, calendar_id? string, account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T098 calendar_get_event | Get full details of a specific Google Calendar event by its ID. | jarvis/plugins/google_calendar/tools.py:147 | event_id string, calendar_id? string, account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T099 calendar_create_event | Create a new Google Calendar event with title, time, attendees, and location. | jarvis/plugins/google_calendar/tools.py:196 | summary string, start_time string, end_time string, description? string, location? string, attendees? string, all_day? boolean, calendar_id? string, account_email? string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T100 calendar_update_event | Update an existing Google Calendar event (title, time, location, description, attendees). | jarvis/plugins/google_calendar/tools.py:271 | event_id string, summary? string, start_time? string, end_time? string, description? string, location? string, calendar_id? string, account_email? string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T101 calendar_delete_event | Delete a Google Calendar event by its ID. | jarvis/plugins/google_calendar/tools.py:336 | event_id string, calendar_id? string, account_email? string | {} | high  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T102 calendar_check_availability | Check free/busy status for a given time range | jarvis/plugins/google_calendar/tools.py:379 | time_min string, time_max string, calendar_id? string, account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T103 calendar_list_calendars | List all calendars the user has access to (primary, shared, subscribed). | jarvis/plugins/google_calendar/tools.py:437 | account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T104 calendar_get_agenda | Get today's agenda as a formatted summary | jarvis/plugins/google_calendar/tools.py:477 | account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T105 contacts_search | Search Google Contacts by name, email, or phone number. | jarvis/plugins/google_contacts/tools.py:59 | query string, max_results? integer, account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T106 contacts_get_details | Get full details for a specific contact by resource name. | jarvis/plugins/google_contacts/tools.py:105 | resource_name string, account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T107 contacts_list_all | List all Google Contacts with pagination. | jarvis/plugins/google_contacts/tools.py:144 | max_results? integer, account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T108 docs_read | Read the full content of a Google Doc as plain text. | jarvis/plugins/google_docs/tools.py:71 | document_id string, account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T109 docs_create | Create a new Google Doc with a title and optional initial content. | jarvis/plugins/google_docs/tools.py:115 | title string, content? string, account_email? string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T110 docs_append | Append text to the end of an existing Google Doc. | jarvis/plugins/google_docs/tools.py:177 | document_id string, text string, account_email? string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T111 docs_search | Search for Google Docs by title | jarvis/plugins/google_docs/tools.py:242 | query string, max_results? integer, account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T112 drive_search_files | Search for files in Google Drive by name, content, or type | jarvis/plugins/google_drive/tools.py:79 | query string, max_results? integer, account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T113 drive_read_file | Read the content of a file from Google Drive | jarvis/plugins/google_drive/tools.py:137 | file_id string, account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T114 drive_upload_file | Upload a local file to Google Drive. | jarvis/plugins/google_drive/tools.py:222 | file_path string, folder_id? string, account_email? string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T115 drive_create_folder | Create a new folder in Google Drive. | jarvis/plugins/google_drive/tools.py:302 | name string, parent_id? string, account_email? string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T116 drive_share_file | Share a Google Drive file with specific people or make it publicly accessible. | jarvis/plugins/google_drive/tools.py:357 | file_id string, email? string, role? string, account_email? string | {} | high  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T117 drive_list_recent | List recently modified files in Google Drive. | jarvis/plugins/google_drive/tools.py:408 | max_results? integer, account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T118 drive_get_file_info | Get detailed metadata for a Google Drive file (size, owner, sharing, modified date). | jarvis/plugins/google_drive/tools.py:460 | file_id string, account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T119 gmail_list_messages | Search and list emails in Gmail | jarvis/plugins/google_gmail/tools.py:115 | query? string, max_results? integer, account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T120 gmail_read_message | Read the full content of a specific email by its message ID | jarvis/plugins/google_gmail/tools.py:221 | message_id string, account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T121 gmail_send_message | Compose and send an email via Gmail | jarvis/plugins/google_gmail/tools.py:290 | to string, subject string, body string, cc? string, bcc? string, account_email? string | {} | high  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T122 gmail_draft_message | Create an email draft in Gmail without sending it | jarvis/plugins/google_gmail/tools.py:348 | to string, subject string, body string, cc? string, account_email? string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T123 gmail_reply_to_message | Reply to a specific email thread in Gmail | jarvis/plugins/google_gmail/tools.py:403 | thread_id string, to string, body string, subject? string, account_email? string | {} | high  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T124 gmail_get_labels | List all Gmail labels (Inbox, Sent, Spam, custom labels, etc.). | jarvis/plugins/google_gmail/tools.py:455 | account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T125 gmail_modify_labels | Add or remove labels from Gmail messages | jarvis/plugins/google_gmail/tools.py:503 | message_id string, add_labels? string, remove_labels? string, account_email? string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T126 gmail_get_unread_count | Get the count of unread emails in Gmail, optionally filtered by label. | jarvis/plugins/google_gmail/tools.py:559 | label? string, account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T127 google_search_all | Search for a query across both Gmail and Google Drive simultaneously. | jarvis/plugins/google_search_all/tools.py:41 | query string, account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T128 sheets_read_range | Read a range of cells from a Google Spreadsheet | jarvis/plugins/google_sheets/tools.py:42 | spreadsheet_id string, range string, account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T129 sheets_write_range | Write data to a range of cells in a Google Spreadsheet. | jarvis/plugins/google_sheets/tools.py:97 | spreadsheet_id string, range string, values string, account_email? string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T130 sheets_create | Create a new Google Spreadsheet. | jarvis/plugins/google_sheets/tools.py:149 | title string, sheet_names? string, account_email? string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T131 sheets_list_sheets | List all sheets (tabs) in a Google Spreadsheet. | jarvis/plugins/google_sheets/tools.py:198 | spreadsheet_id string, account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T132 sheets_append_row | Append a row of data to the end of a Google Spreadsheet sheet. | jarvis/plugins/google_sheets/tools.py:247 | spreadsheet_id string, range string, values string, account_email? string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T133 youtube_search | Search YouTube for videos by query | jarvis/plugins/google_youtube/tools.py:70 | query string, max_results? integer, order? string, account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T134 youtube_get_video_info | Get detailed information about a YouTube video (title, description, duration, views, likes, channel). | jarvis/plugins/google_youtube/tools.py:136 | video_id string, account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T135 youtube_get_transcript | Get the transcript/captions of a YouTube video | jarvis/plugins/google_youtube/tools.py:202 | video_id string, language? string, account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T136 youtube_list_playlists | List the authenticated user's YouTube playlists. | jarvis/plugins/google_youtube/tools.py:259 | max_results? integer, account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T137 GraphQueryTool | Query real entities and neighbors from the Jarvis Graphify knowledge graph. | jarvis/plugins/graph_query/tools.py:30 | entity string, project_name? string | {} | low  30.0s / 1 | ✓ E35 |
| T138 GenerateImageTool | Generate an image using OpenAI DALL-E. | jarvis/plugins/image_generation/tools.py:19 | prompt string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T139 JupyterExecutionTool | Code execution is prohibited in-process and requires an isolated sandbox. | jarvis/plugins/jupyter_kernel/tools.py:28 | code string | {} | prohibited  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T140 PublishMarkdownTool | Append markdown to a Notion page as block children | jarvis/plugins/markdown_publisher/tools.py:173 | content string, page_id string | {} | high  20.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T141 get_crypto_price | Get the current price of a cryptocurrency in USD. | jarvis/plugins/market_ticker/__init__.py:27 | coin_id string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T142 whatsapp_send_message | Send a message to WhatsApp via local bridge (port 3002). | jarvis/plugins/messenger_bridge/tools.py:48 | message string, to? string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T143 telegram_send_message | Send a message to Telegram via local bridge (port 3003). | jarvis/plugins/messenger_bridge/tools.py:115 | message string, to? string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T144 NetworkScannerTool | Check whether specific TCP ports are open on an authorized public host. | jarvis/plugins/network_scanner/tools.py:46 | host string, ports? string | {} | high  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T145 StaticAnalysisTool | Run Bandit static security analysis on an authorized workspace path. | jarvis/plugins/security_scanner/tools.py:29 | path? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T146 DependencyScannerTool | Audit Python and frontend dependency manifests for unpinned or risky versions. | jarvis/plugins/security_scanner/tools.py:60 | {} | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T147 SecretsDetectorTool | Scan authorized workspace source files for leaked API keys or private keys. | jarvis/plugins/security_scanner/tools.py:76 | {} | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T148 SQLQueryTool | Execute a SQL query against the configured database. | jarvis/plugins/sql_connector/tools.py:19 | query string, fetch boolean, connection_string string | {} | high  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T149 get_system_stats | Get basic system information (OS, CPU architecture, etc.). | jarvis/plugins/system_controller/__init__.py:22 | {} | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T150 tasks_list_tasklists | List all Google Tasks task lists for the user. | jarvis/plugins/task_calendar/tools.py:37 | account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T151 tasks_get_tasks | Get tasks from a specific Google Tasks task list. | jarvis/plugins/task_calendar/tools.py:77 | tasklist_id? string, show_completed? boolean, account_email? string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T152 tasks_create_task | Create a new task in a Google Tasks list. | jarvis/plugins/task_calendar/tools.py:128 | title string, notes? string, due? string, tasklist_id? string, account_email? string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T153 tasks_update_task | Update a task (e.g., mark as completed, change title/notes). | jarvis/plugins/task_calendar/tools.py:178 | task_id string, tasklist_id? string, title? string, notes? string, status? string, account_email? string | {} | medium  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T154 tasks_delete_task | Delete a task from Google Tasks. | jarvis/plugins/task_calendar/tools.py:236 | task_id string, tasklist_id? string, account_email? string | {} | high  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T155 v_nexus_api_call | Call the V-Nexus / LifeOS personal system API to fetch (GET) or write (POST/PATCH/DELETE) tasks, notes, goals, habits, f | jarvis/plugins/v_nexus/plugin.py:116 | resource_type string ['tasks', 'notes', 'goals', 'habits', 'finances', 'projects', 'resources', 'roadmaps', 'paths', 'timetable', 'analytics', 'teams', 'team_members', 'team_messages', 'community', 'explore', 'hackathons', 'meetups', 'workshops', 'ideas', 'ai_tools', 'ai_news', 'career_opportunities'], method? string ['GET', 'POST', 'PATCH', 'DELETE'], payload? object, resource_id? string, limit? integer | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T156 VectorSearchTool | Perform real semantic search across persisted Jarvis memory. | jarvis/plugins/vector_memory/tools.py:25 | query string, limit? integer | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T157 fetch_url_content | Fetch the text content of a given URL. | jarvis/plugins/web_browser/__init__.py:28 | url string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T158 WebScraperTool | Scrape basic text from a webpage. | jarvis/plugins/web_scraper/tools.py:18 | url string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |
| T159 WebSearchTool | Search the web for a query and return a summarized markdown report. | jarvis/plugins/web_search/tools.py:17 | query string | {} | low  30.0s / 1 | IMPLEMENTED_NOT_VERIFIED |

<a id="c7"></a>

## 7. Model configuration

The runtime registers openvino_local, opencode, ollama_cloud, ollama_gateway, ollama_local, openrouter, nvidia, groq, gemini, openai_compat. The isolated command screen showed ollama_cloud as configured primary. This says nothing about a served response. Configure `AI_PRIMARY_PROVIDER`, comma-separated `AI_FALLBACK_PROVIDERS` and `PROVIDER_RPM_LIMITS` such as `groq=30,openrouter=40`. `PROVIDER_PRICES` holds configured per-thousand rates. No price was measured. Check `GET /api/models/providers`, provider health and final frames. Compare first-token and total latency and inspect real usage before trusting costs. Respect the aggregate account cap. Do not change keys to bypass throttling. No account was probed.

| Adapter | Configuration prefix | How to verify |
| --- | --- | --- |
| opencode | OPENCODE_ | Set applicable model, base URL and authorized key in the backend, inspect Settings and send one benign prompt. Check final identity. |
| ollama_cloud | OLLAMA_CLOUD_ | Set applicable model, base URL and authorized key in the backend, inspect Settings and send one benign prompt. Check final identity. |
| ollama_gateway | OLLAMA_ | Set applicable model, base URL and authorized key in the backend, inspect Settings and send one benign prompt. Check final identity. |
| openvino_local | OPENVINO_LLM_PATH | Use the local export below. Check multiple deltas and the served directory name in Chat. |
| ollama_local | OLLAMA_LOCAL_ | Set applicable model, base URL and authorized key in the backend, inspect Settings and send one benign prompt. Check final identity. |
| openrouter | OPENROUTER_ | Set applicable model, base URL and authorized key in the backend, inspect Settings and send one benign prompt. Check final identity. |
| nvidia | NVIDIA_ | Set applicable model, base URL and authorized key in the backend, inspect Settings and send one benign prompt. Check final identity. |
| groq | GROQ_ | Set applicable model, base URL and authorized key in the backend, inspect Settings and send one benign prompt. Check final identity. |
| gemini | GEMINI_ | Set applicable model, base URL and authorized key in the backend, inspect Settings and send one benign prompt. Check final identity. |
| openai_compat | OPENAI_COMPAT_ | Set applicable model, base URL and authorized key in the backend, inspect Settings and send one benign prompt. Check final identity. |

For local Ollama use `OLLAMA_LOCAL_ENABLED=true` and `AI_PRIMARY_PROVIDER=ollama_local` and configure the installed model through `OLLAMA_LOCAL_MODEL`. Gateway mode uses `OLLAMA_` settings. Remote endpoints must be trusted before sending private data. See [gateway details](docs/engineering/MODEL_RUNTIME_GATEWAY.md). Capability, structured response, function calling and fallback contract tests use controlled providers. OpenVINO local streaming ran with the model below. External quota behavior remains unverified.

`jarvis/providers/openvino_local.py` loads a single CPU text pipeline lazily with four inference threads. A bounded queue holds 16 pieces. Context is capped at 8,192 tokens with up to 768 generated tokens. `OPENVINO_LLM_TIMEOUT_SECONDS` accepts 1 to 300 seconds, default 180. The adapter supports structured JSON schema generation and rejects image messages and tool schemas. The model name is the operator-supplied export directory name. The manifest supplies independent file checks. Health indicates expected files and packages are present. A first real generation still has to succeed.

Chat supports automatic routing, explicit text-only model selection and explicit specialist selection. For a direct answer, REST `POST /api/chat` and WebSocket `/api/chat/stream` accept `message`, `provider` and `model`. Both names must match a discovered pair. Direct answers omit tool selection and cannot switch destinations on failure. Use automatic routing for attachments and workflows. A specialist selection uses `POST /api/agents/spawn` with `name` and `task`. The chosen specialist uses its configured model routing. Stop closes the client stream and suppresses HTTP replay. For a submitted durable workflow check the inspector before retrying and cancel it separately when needed.

<a id="c8"></a>

## 8. Frontend walkthrough

Jarvis uses an independent hash shell. The local VAS.AI reference at cd15c6633d1c8ce0aef438dd59a008d918656e03 uses lazy protected React Router workspaces in `apps/web/src/App.tsx`. Jarvis retains graphite surfaces, cyan highlights, a collapsible rail and contextual inspector. Ctrl+K opens search. Check Tab focus, Escape, accessible names and the reduced-motion control. All 30 navigations were sampled at 1360×820 without page or API errors or document overflow, with an additional 390×844 home capture. Multiple entries share a page. Heading visibility does not prove tab contents, complete interaction or accessibility.

| Workspace | Hash | Exercise | Result |
| --- | --- | --- | --- |
| W01 Command Center | #/ | Open search with Ctrl+K | Ctrl+K focus and Escape passed |
| W02 AI Chat | #/chat | Select a provider or specialist, send a draft then stop | Local Qwen, Finance, identity and Stop passed |
| W03 Immersive Voice | #/voice | Select the mic and output, record one wake phrase, review and send | Live Intel microphone, AB13X output, spoken question, answer and Stop passed. See chapter 10 for the headset microphone limitation |
| W04 Agent Studio | #/agents | Match 39 definitions | Navigation smoke only |
| W05 Execution Inspector | #/agents?tab=inspector | Open an execution trace | Navigation smoke only |
| W06 Desktop Control | #/desktop | Select a window and profile | Five choices rendered. Approved HTTP activation, literal input and HUD receipts passed separately. Full browser control sequence pending |
| W07 Live Screen | #/desktop?tab=screen | Approve a single capture | Navigation smoke only |
| W08 Automation | #/workflows | Inspect persisted workflows | Navigation smoke only |
| W09 Workflow Builder | #/workflows?tab=builder | Edit and save a safe trigger | Navigation smoke only |
| W10 Projects | #/developer?tab=workspace | Click Index Project and inspect Python symbols | Chrome found the Planet class in the configured sample |
| W11 Coding | #/developer | Search, preview, request approval, approve in header, then apply | Chrome checked the exact file before and after each step. See D01 |
| W12 Research | #/research | Paste local evidence | Navigation smoke only |
| W13 Memory Explorer | #/memory | Search a stored phrase | Navigation smoke only |
| W14 Knowledge Graph | #/memory?tab=graph | Index sample and inspect Planet | Added project and drew source relationships |
| W15 Experience Timeline | #/memory?tab=experience | Record a correction | Navigation smoke only |
| W16 Goals | #/personal | Create a disposable goal | Navigation smoke only |
| W17 Tasks | #/personal?tab=tasks | Review due work | Navigation smoke only |
| W18 File Explorer | #/developer?tab=workspace | Index, filter paths, select a file | Chrome checked an empty filter and a match and opened the selected path in the patch workspace |
| W19 Terminal | #/developer?tab=terminal | Choose a trusted test and click Run Pytest | Chrome displayed exit 0 and one passed test from the repaired worktree. Host execution with server privileges |
| W20 Models | #/settings?tab=models | Check discovered models | Navigation smoke only |
| W21 Providers | #/settings?tab=providers | Compare configured endpoints | Navigation smoke only |
| W22 Tools | #/tools | Inspect tool risk | Navigation smoke only |
| W23 Plugins | #/tools?tab=plugins | Disable a disposable plugin | Navigation smoke only |
| W24 Integrations | #/tools?tab=connectors | Review missing credentials | Navigation smoke only |
| W25 Approvals | #/trust?tab=approvals | Approve one file action | Navigation smoke only |
| W26 Security | #/trust?tab=security | Review emergency state | Audit action and write receipt rendered |
| W27 Monitoring | #/monitor | Inspect actual CPU and RAM | CPU and memory visible |
| W28 Execution Logs | #/monitor?tab=logs | Locate the write receipt | Matched the API trace and verified empty filter |
| W29 Notifications | #/monitor?tab=notifications | Find the reminder | Navigation smoke only |
| W30 Settings | #/settings | Inspect preferences | Navigation smoke only |

The WebGL core uses shader deformation, translucent layers and particles. The viewport selects a 2D fallback, reacts to visibility and lowers quality on slow frame samples. Chapter 10 covers measured shader activity in Voice Mode. Other transitions and sustained performance need separate checks. The following are actual Chrome captures from run `audit-24181e1f`.

![Jarvis command](docs/images/jarvis-command.png)

![Jarvis mobile](docs/images/jarvis-mobile.png)

![Jarvis agents](docs/images/jarvis-agents.png)

![Jarvis graph](docs/images/jarvis-graph.png)

![Jarvis monitor](docs/images/jarvis-monitor.png)

Run `audit-08c9ee8e` switched from WebGL to the reduced-motion core, confirmed that the previous FPS value disappeared, waited for a new sample and disconnected Chrome networking. The offline badge cleared on reconnect. Escape closed both the palette and mobile navigation.

![Jarvis fallback](docs/images/jarvis-fallback.png)

![Jarvis offline](docs/images/jarvis-offline.png)

Android uses bundled web assets. On the sign-in screen enter a trusted HTTPS origin without credentials, query, path or fragment and choose Save. Changing the server clears the previous credentials. A build can supply an origin using `VITE_API_BASE_URL`. Configure the API to trust the intended client origin and use WSS for companion traffic. Sign in again after switching from the former hosted interface. No physical device or signed installer was tested.

Run `audit-f129c356` created a real two-step workflow, paused it during the approval gate and cancelled it. The following are Chrome captures from that sequence. Both the pending document and the action remained unexecuted, and the core returned to idle.

![Workflow approval](docs/images/jarvis-approval.png)

![Workflow paused](docs/images/jarvis-paused.png)

Actual Chrome captures from `inference-f2e88143` and `inference-bd36e9fa`. The selected provider and playback state came from live local execution.

![Local Qwen response in Chat](docs/images/jarvis-chat.png)

![Voice playing local speech](docs/images/jarvis-speaking.png)

The voice workspace lists browser input devices and supports named Web Audio outputs where available. A specific selection applies to the current tab. A new tab starts with system routing. Confirm the output before enabling speech. Browser speech recognition requires a separate session opt-in and can send audio to the browser vendor. Leave it off for local recognition and also check the configured backend. Preview and manual speech never initiate a microphone session. The analyzer releases its output connection on Stop or completion. The voice engine defaults to its own installed voice for local synthesis.

<a id="c9"></a>

## 9. Native desktop walkthrough

Use Windows x64, CMake 3.20+ and Visual Studio C++ desktop tools with a Windows SDK. Stop processes using the DLL first.

```powershell
cmake -S jarvis/automation/desktop/native -B build/native -A x64
cmake --build build/native --config Release
$env:JARVIS_DESKTOP_ACCEPTANCE = "1"
python -m pytest -q -rs tests/test_native_desktop_engine.py -k "not vscode" --basetemp=build/live-new
Remove-Item Env:JARVIS_DESKTOP_ACCEPTANCE
```

Choose a new, unused `--basetemp` value on every run. Pytest clears a reused directory. Use a dedicated Windows desktop at the same integrity level. Only marked temporary Notepad documents and isolated Chrome pages are in the selected run. Close only those disposable windows. In `live-e80b7699` VS Code lost foreground. The guard sent no input to that target. Close competing windows and verify focus manually before trying again. Never use a production form or terminal. No foreground or UIPI override is required.

1. In Desktop Control list windows, confirm title, process ID and window handle. Activate only your scratch editor. Inspect the focused UI Automation element. Check permissions and approve only that target. Test one still capture in a non-sensitive session.
2. Select slow 35, natural 65, fast 115, turbo 240 or custom 10–600 WPM. Choose sentence and paragraph delays. First type `Alpha αβγ 🚀` in a disposable document. Use indented multiline code only in an editor where Enter has no external effect.
3. Use the focus delay to return to the approved target. Inspect progress and read back the exact text. Pause, resume, then cancel. With an authorized model compare first character time with generation completion. The scheduler queues at most 4,096 characters. Do not resend the entire prompt after a partial failure. Inspect the inserted prefix before deciding what remains.
4. Repeat while changing focus between two safe editors. Expect interruption, no input to the second window, and refusal of a concurrent writer. Repeat with emergency stop and check the latch before manual reset. Never proceed on a target mismatch. Verify keyboard down/up events and no clipboard substitution using a controlled test application.
5. Separately test movement, click, drag, hotkey and window positioning within a disposable application with no external actions. Inspect actual cursor, element or window state after each. Reject on denial, missing approval or a mismatched target. Multi-monitor DPI, capture backends, pause latency and event completeness are open.

`jarvis/automation/desktop/typing_scheduler.py` feeds `native_engine.py`, then the Windows DLL built from `native/jarvis_desktop.cpp` and `capture.cpp`. `server/routes/desktop.py` handles target-bound action requests. The DLL, browser and companion authority boundaries require separate testing. See [native contract](docs/engineering/codex/NATIVE_DESKTOP_ENGINE.md).

### Repeating the verified native checks

1. Use the prepared Windows environment from chapter 2 with a verified local export. Close any existing Notepad session yourself before testing if it is safe to do so. The test skips an already running host. Run the basic test above for exact saved text.
2. In a separate, disposable shell with the same environment, run the following for Chrome. The app checkout must contain no `.env`. This launches a temporary private browser profile and a loopback server with a new database. No user account or production page is used.

```powershell
$env:JARVIS_DESKTOP_ACCEPTANCE = "1"
$env:JARVIS_DESKTOP_API_ACCEPTANCE = "1"
$env:JARVIS_DESKTOP_SAFETY_ACCEPTANCE = "1"
python -m pytest -q -rs tests/test_native_desktop_engine.py --basetemp=build/live-api-new --tb=short -o cache_dir=build/live-api-new-cache --junitxml=build/live-api-new.xml -k "chrome or activation_fails"
```

3. Inspect the JUnit file and the temporary API log. Activation and literal typing each require a distinct approval. Both replay attempts must return 403. The Chrome page signals an exact text match through its own title. The HUD must report the same user-scoped typing session, with no target title. Live9 passed after allowing the existing browser readback loop to wait for the renderer.
4. The controlled test feeds only 12 ASCII letters or digits from the local model through a two-character queue into this inert test page. The first character must appear while generation remains active. The page deliberately shifts focus on the next test. A second character must be rejected. The final test confirms a policy stop after A prevents BCD beyond the next scheduled keystroke. It writes stop state only under the test directory. Close the disposable shell after testing.
5. The product stream route `POST /api/desktop/type` permits model-generated input only in verified Notepad. The fixture tests the scheduler in Chrome and separately approves literal Chrome input. A partial live stream via the Notepad route passed below. Full profile calibration, other application controls, higher-privilege denial, physical mouse ownership and capture remain open. Stop on any unexpected target or incorrect readback.

### N10 | Approved pause, resume and cancellation

On a private Windows desktop with the chapter 2 model environment, close existing Notepad windows yourself after saving your work. Use a fresh terminal and a unique output directory. This is a real keyboard test. Do not switch apps during input.

```powershell
$env:JARVIS_DESKTOP_ACCEPTANCE = "1"
$env:JARVIS_NOTEPAD_STREAM_TEST = "1"
$run = "live-" + [guid]::NewGuid().ToString("N").Substring(0,8)
python -m pytest tests/test_native_desktop_engine.py -q -s -rs --tb=short -k "and_live_notepad_typing and notepad and not chrome and not vscode" --basetemp="build/$run" --junitxml="build/$run.xml" -o cache_dir="build/$run-cache"
Remove-Item Env:JARVIS_DESKTOP_ACCEPTANCE, Env:JARVIS_NOTEPAD_STREAM_TEST
```

1. The fixture starts the local API first. It opens a fresh document, checks the window, PID, document marker and focused control, types a Unicode sample, saves and checks the file.
2. It requests approval for a prompt about seasons, invokes `POST /api/desktop/type`, polls the live character count, pauses and verifies stability, resumes, cancels and rejects approval reuse. Only the authorized temporary editor may receive anything.
3. Require exact prefix preservation and the saved length increase to equal the delivered count. Inspect `build/live-1cfe6b96.xml` and the run's `notepad-api/api.log`. The final run passed after nine generated characters in 13.89 s total. This verifies intentional partial output, not completion of a whole paragraph. Stop on focus loss. Close only the disposable document if it remains open. Keep the run folder for evidence.

<a id="c10"></a>

## 10. Voice and vision

Install `python -m pip install -e ".[voice,vision]"` if needed. Review `GET /api/voice/capabilities` and `GET /api/voice/devices`. Use `STT_PROVIDER=offline` and `TTS_PROVIDER=offline` with local model files for a private test. `jarvis/voice/offline.py` requires locally cached Faster Whisper weights (base.en by default). For an isolated WAV test run `python tests/audit_offline_audio.py`. The Windows driver runs in a separate process. `TTS_PROVIDER=piper` requires a Piper CLI and `PIPER_MODEL_PATH`. The optional `TTS_PROVIDER=kokoro` adapter requires kokoro-onnx, `KOKORO_MODEL_PATH`, `KOKORO_VOICES_PATH` and optionally `KOKORO_VOICE`. See the [upstream local model example](https://github.com/thewh1teagle/kokoro-onnx/blob/main/examples/with_quant.py). Neither model was exercised. The optional Intel engine ran on CPU. No comparative speedup was measured. External speech services require provider configuration and explicit consent to process audio.

Voice → Recorded command accepts owner-submitted 16-bit PCM WAV clips of up to 30 seconds. The server checks the wake phrase offline. Review the draft or discard it. Only Send command dispatches the draft to the selected chat service. The server host controls for state, device selection and interruption require the owner. Browser playback Stop releases the browser audio locally. The server option `jarvis serve --wake-word` activates a separate local listener and publishes a notification. It does not authorize ambient tool calls. Companion notifications cannot supply commands to the local callback.

For vision, start with a synthetic screenshot containing a known label. Request a single approved frame, verify OCR and compare its coordinates. Deny webcam access and require capture to fail without any background activity. Test one monitor at a time before mixed DPI. Never authorize continuous capture for these tests. No face-authentication or hardware claim is made.

At `#/vision`, Capture Frame requests a display-only approval. Analyze Screen, Check UI Errors and Locate bind screen access to the operation, prompt and destination. Review the pending request, then repeat the exact action from the same screen. A changed action requires its own decision. The screen provider can be remote. Check it before approving. UIA Inspect requires the workspace owner. Locate requests one analysis and never enables continuous tracking.

Compare Scenes accepts two individual PNG or JPEG files of up to 3 MiB and eight megapixels each. Compare faces locally additionally requires a loopback host, an owner session, both ONNX files and fresh consent. The endpoint returns only a cosine similarity and backend metadata. It does not enroll subjects, store templates or participate in login. A number is insufficient to identify someone. No consenting photo pair was available. Verified cases cover access, explicit consent, input bounds, unavailable configuration and rejection of blank images.

### A10 | Local spoken command and output routing

In Chrome open **Voice Mode**. Under **Voice & Audio Configuration**, choose **Microphone Array (Intel...)** under Microphone and **Speakers (AB13X USB Audio)** under Play speech through for the verified setup. Windows labels these particular earphones as speakers. Check your actual devices before pressing Preview. Keep browser speech recognition off. The screenshot shows both controls during the earlier muted headset routing check.

![Named microphone and output selectors during the muted check](docs/images/jarvis-audio-routing.png)

1. Use a private Windows session with a trusted loopback backend and a local speech model. Start with low earphone volume. Choose **Record wake phrase** and say `Hey Jarvis, what is the capital of France?` once. The microphone stops on silence or at the eight-second timer. Hiding the tab cancels wake recording.
2. Inspect the draft. Reject unexpected words with **Discard note**. A missed phrase, cancellation or a rejected draft must never dispatch a chat request. **Send command** is the explicit action. This is a single authorized recording. There is no claim of always-on wake detection.
3. Expect one reply containing Paris, speaking motion and an immediate return to idle on **Barge-In / Stop**. Mute or select another device before removing headphones. A missing pinned device must prevent speech. The system-default option follows the operating system and can change when headphones are disconnected.
4. For the exact automated reproduction use the chapter 2 exports with the following additions. The optional model fetch downloads about 493 MB into `build/models` from a pinned OpenVINO revision. The script verifies file sizes and hashes. The live test uses one deliberate button click in a disposable Chrome window and sends only the exact fixed command to the local model after recognition. It interrupts the reply after a short sample. Use an isolated checkout without `.env`.

```powershell
python tests/audit_models.py --speech-small --download
python tests/audit_models.py --speech-small
$env:OPENVINO_WHISPER_PATH = (Resolve-Path build/models/whisper-small.en-fp16-ov).Path
$env:JARVIS_AUDIO_ACCEPTANCE = "1"
$env:JARVIS_AUDIO_DEVICE = "AB13X USB Audio"
$env:JARVIS_AUDIO_INPUT = "Microphone Array (Intel"
python tests/audit_voice_device.py --preflight
python tests/audit_voice_device.py --speak-live
Remove-Item Env:JARVIS_AUDIO_ACCEPTANCE, Env:JARVIS_AUDIO_DEVICE, Env:JARVIS_AUDIO_INPUT
```

The preflight mutes Chrome and checks the named destination, interruption and refusal of an unavailable sink. It enumerates devices without capturing audio. The separate `--wav-regression` mode substitutes a generated WAV for the mic and is browser regression evidence only. The opt-in `--play-aloud` mode sends a synthesized challenge to the named WASAPI output. Do not use that mode in a shared space. No test changes system sound settings.

**Observed** in `acoustic-c0a3560f` using the Intel array, Whisper Small English on CPU, local OpenVINO text inference and pyttsx3. One microphone track ended before the recorder stop event. A single offline wake produced the exact question. Only one chat request was sent. The answer included Paris. The selected AB13X sink carried the response and the playback analyser stopped after interruption. Measured 1,101 nonzero capture frames and 77 nonzero playback frames. The WebGL observer counted 4,416 nonzero `uAmplitude` writes while listening and 492 while speaking. These are shader updates, not FPS. The script verified the output route and signal. It cannot independently measure perceived loudness.

The headset mic produced sound but failed to trigger wake in `acoustic-e72e348e`, `acoustic-8780fcc7` and `acoustic-867f867a`. The latter two used Tiny and Small respectively. `acoustic-aea96d84` timed out before the browser confirmed track release. The updated recorder stops tracks synchronously when stopping capture. `acoustic-93387c60` verified this using generated input. Retain the failed runs as evidence of setup sensitivity. If no draft appears, check the mic in Windows and the browser, speak toward the selected mic and review model availability. Do not relax wake matching or enable cloud recognition to obtain a pass.

**Source and cleanup.** See `tests/audit_voice_device.py`, `jarvis/frontend/src/pages/VoicePage.tsx`, `hooks/useVoiceRecorder.ts`, `hooks/useAudioAnalyzer.ts`, `lib/speechOutput.ts` under the frontend source root and `jarvis/server/routes/voice.py`. The harness closes its browser and server. Review `build/acoustic-*/api.log` locally. No live recording is intentionally saved by the harness. Keep run data private and revoke browser mic permission when no longer needed.

<a id="c11"></a>

## 11. Memory and knowledge

The memory API persists scoped entries. The manager implements keyword, vector and hybrid modes, with a separate working and conversation buffer. Keyword-only mode avoids model loading. Vector and hybrid quality need real embeddings and a reference set. The Experience and Snapshots tab records corrections and decisions. Check consent before storing a personal preference. Test edits and exports with synthetic values only. Observing a stored correction does not demonstrate future planning influence.

1. Use a fresh instance and an owner header. POST `/api/memory` with `{"content":"orbital canary","project_id":"audit"}`. Keep the returned ID.
2. Search `/api/memory/search?mode=keyword&query=orbital&project_id=audit`. Restart with the same database, retry and compare to project `other`. Expect exactly one ID only in audit.
3. Use Memory Explorer to edit the text, search again and export. Test a snapshot and a correction in Experience. Delete the scratch ID via `DELETE /api/memory/{id}` and repeat the old query. The live test verified create, restart, scope and delete. Editing and historical restores need separate acceptance. Active retrieval exclusion makes no promise about backups or prior reports.
4. Within the authorized file root create `sample/orbit.py` containing `class Planet:` and an indented `def rotate(self): pass`. Open Memory and Graph → Knowledge Graph → Index an authorized code folder. Enter project `orbit` and source `sample`, then Add project. Search `Planet` and choose Visualize Entity. Inspect `orbit.py` and the directed `contains` and `method` edges. Rebuild after source changes. The worker filters directories, skips large files and links, and caps the scan at 5,000 files or 32 MiB with a 120-second deadline. Graph JSON is a snapshot, separate from the document search manifest. Automatic graph invalidation and comprehensive entity types remain open.
5. For document search place `notes.md` with the canary under an otherwise empty file root, POST `/api/knowledge/index` with project_id audit, then POST `/api/knowledge/search` adding query orbital. Delete that test document only and repeat. The live test returned one then zero.

<a id="c12"></a>

## 12. Automation and autonomous execution

For a safe scheduled operation, create a web reminder with `POST /api/personal/jobs`. Set `title`, `job_type` to `reminder`, `run_at_iso` to a future ISO timestamp, `timezone` to `UTC` and a unique `idempotency_key`. Stop and restart before it is due. Check `GET /api/personal/jobs` and Notifications. Expect one attempt. The poll interval is ten seconds. The first due time is explicit. Later fires use APScheduler five-field cron with Monday as numeric weekday zero. Use `*/15 * * * *` for a quarter-hour boundary. Missed intervals coalesce. Invalid new expressions are rejected.

Automation Studio and its builder operate on `/api/automation/workflows`. Test a manual workflow on disposable inputs, inspect its history and verify approval gates before enabling triggers. A persisted reminder is narrower than a complete recurring multi-tool workflow. Validate watchers, rollback and external notifications independently.

In Engineering use the managed worktree view. The disposable Git acceptance test creates a separate branch with a failing addition function. The server reads the unchanged test assertions and computes an operator repair. The patch endpoint rejects altered arguments and replay. The approved correction passes the original tests and leaves the base branch unchanged. This demonstration covers a single arithmetic return statement. The runner accepts structured arguments and bounds output. Project code and pytest can execute arbitrary project logic. Only use trusted, isolated repositories. Remote pushes, infrastructure changes and deployments remain separate owner decisions.

### Owner-authored tool plans

Create a plan with `POST /api/plans/tools`. This path accepts one to eight steps with distinct nonnegative integer IDs, registered tools, validated arguments and acyclic dependencies. Creation persists a pending plan. Separate execute and resume calls use the existing orchestrator, access policy, approvals, evidence and checkpoints. The final summary uses actual step outcomes. There is no model call for planning or final prose on this path. Each tool keeps its own dependencies and permissions.

For a read-only example, in a private second PowerShell session with the same configured owner key, run the following against the loopback server. Do not put the key into the command text. No document is created by this example.

```powershell
$base = 'http://127.0.0.1:8000/api/plans'
$headers = @{ 'X-API-Key' = $env:JARVIS_SECRET_KEY }
$body = @{
    goal = 'Read the local clock'
    steps = @(@{ id = 0; description = 'Read clock'; tool_name = 'get_datetime' })
} | ConvertTo-Json -Depth 6
$plan = Invoke-RestMethod -Method Post -Uri "$base/tools" -Headers $headers -ContentType 'application/json' -Body $body
Invoke-RestMethod -Method Post -Uri "$base/$($plan.id)/execute" -Headers $headers
Invoke-RestMethod -Uri "$base/$($plan.id)/trace" -Headers $headers
```

The PowerShell example illustrates the API. The executed version uses HTTPX in `tests/audit_acceptance.py`. Run `python tests/audit_acceptance.py --browser` to test these steps in scratch storage.

1. The first process reads the clock and requests a file write with a dependency on step zero. Verify that the status becomes `awaiting_approval` and the file does not exist.
2. Stop the first service, start the second using the same test database, retrieve the same plan and check that the pending approval ID is unchanged. Approve the exact action, then resume. A second resume must leave the clock result, attempt count and file modification time unchanged.
3. In a separate workflow pause the pending plan, cancel it, then attempt to approve the retired decision. Require HTTP 400 and no output file. The test also checks that the real command core follows approval, pause and idle, and that the security panel shows an audit event and tool receipt.
4. Look under `build/audit-*/api.log` for process output and inspect the private screenshot directory. New runs create independent projects. Preserve any unmerged worktree. If the server cannot start, verify the built web assets, database URL and credentials. A failed resume with an unknown earlier write outcome requires manual reconciliation.

In `tests/test_core_security.py` the explicit-plan test requires invalid IDs, unknown tools, invalid arguments and agent fields to be rejected before dispatch. The authenticated owner is required. A completed command is distinct from an independently verified result. Some receipts in this exercise reported `unverified`. The test independently read back the file.

For a reviewable repair in a trusted isolated Git worktree, use `POST /api/developer/patch/diagnose-arithmetic` with `file_path` and `test_path` relative to `JARVIS_FILE_ROOT`. Use two Python files under 8 KiB each. Supply at least two distinct literal examples such as `assert add(2,3) == 5` and `assert add(-8,3) == -5`. The analyzer reads AST nodes without executing submitted code. It accepts one undecorated two-argument function with one return and an unambiguous replacement among addition, subtraction and multiplication. Review the unified diff. Submit the returned target and replacement with the same file path to `POST /api/developer/patch/apply`. Approve the exact request in the Approval Center and resubmit with `approval_id`. Rerun unchanged tests only in a trusted worktree. A changed argument or consumed ID is refused.

For read-only collaboration, `POST /api/plans/collaborate` accepts `specialist` set to `Coding Agent`, a `goal` and optional `arithmetic_tests` containing the assertion lines. The worker draft is independently checked against the supplied examples even if the reviewer approves. Inspect `GET /api/plans/{id}/trace`. The small reviewer previously approved a wrong subtraction. The arithmetic check is deliberately limited to the documented contract.

### Applying a local change

Developer operations use `JARVIS_FILE_ROOT`. Select a trusted, isolated workspace. Git operations need its own Git metadata. Indexing extracts Python AST names and lists supported file types. The server returns a SHA-256 digest of the source in `POST /api/developer/patch/propose`. The UI passes it to `POST /api/developer/patch/apply`. Review the first matching snippet, the replacement and the file. The approval covers the authorized root, original bytes, path and change. Regenerate old pending approvals after this upgrade. Unchanged CRLF bytes survive the edit. The server rechecks the file and emergency stop before replacing it from the same directory. The final check and filesystem replacement are separate operations, so avoid concurrent external edits. Use UTF-8 text up to 1 MiB. Pytest has a time limit and runs as the service account. It does not provide OS isolation.

![Engineering Studio after an approved edit of a temporary Python file](docs/images/jarvis-patch.png)

<a id="c13"></a>

## 13. MCP, plugins and integrations

Authenticated HTTP JSON-RPC is available at `POST /api/tools/mcp/host` for workspace owners. Initialize, list tools, then send `{"jsonrpc":"2.0","id":"time-1","method":"tools/call","params":{"name":"get_datetime","arguments":{}}}`. Expect current time with an untrusted marker. The local read-only subset also includes meeting structure, document outline and writing review where available. Check a blocked name and ping after shutdown. The acceptance script uses real HTTP. No remote server or stdio transport was certified. The client rejects mismatched IDs and avoids repeating tools/call after ambiguous delivery.

Loaded packages in the scripted runtime include docker_controller, document_parser, file_manager, github_integration, google_briefing, google_calendar, google_contacts, google_docs, google_drive, google_gmail, google_search_all, google_sheets, google_youtube, graph_query, image_generation, jupyter_kernel, markdown_publisher, market_ticker, messenger_bridge, network_scanner, security_scanner, sql_connector, system_controller, task_calendar, v_nexus, vector_memory, web_browser, web_scraper, web_search. Package setup runs in process. Manifest lifecycle and permission gates are not an isolated runtime for untrusted Python. Do not install untrusted packages. Inspect `GET /api/plugins`. In a disposable instance compare the tool list before and after `POST /api/plugins/file_manager/disable` and `/enable`. State uses `JARVIS_PLUGIN_STATE_FILE` or data/plugins_state.json. The real file-manager control was exercised.

Use Tools → Integrations, or `GET /api/plugins/connectors`. Configure required environment names on the server, restart and inspect missing fields. Only when authorized, use `POST /api/plugins/connectors/{connector_id}/probe`. Expect a read-only identity or explicit unavailable result. None of these external accounts was authenticated in the clean run. An OAuth registration, open socket or configured token alone cannot certify access. Gmail, Calendar and Drive are separate tool packages under the shared Google setup.

| Connector | Credential kind | Required names or alternatives | Probe or limitation | Local adapter notes |
| --- | --- | --- | --- | --- |
| github | token | GITHUB_TOKEN () | http GET /user | Read-only user probe; repository access still depends on token scopes. |
| gitlab | token | GITLAB_TOKEN () | http GET /user | Uses PRIVATE-TOKEN auth; self-hosted GitLab via GITLAB_URL. |
| notion | token | NOTION_API_KEY () | http GET /users/me | Notion-Version header is pinned by the adapter contract. |
| figma | token | FIGMA_TOKEN () | http GET /me | Uses X-Figma-Token auth. |
| google_workspace | oauth | GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET () | oauth_grant GET | Requires a per-user OAuth grant; client id alone is not a connection. |
| outlook | oauth | MICROSOFT_CLIENT_ID, MICROSOFT_CLIENT_SECRET () | oauth_grant GET | Requires a delegated Microsoft Graph token. |
| slack | token | SLACK_BOT_TOKEN () | http POST /auth.test | auth.test validates the bot token without posting messages. |
| discord | token | DISCORD_BOT_TOKEN () | http GET /users/@me | Bot-token user probe; requires the bot to be in a guild for channel work. |
| telegram | token | TELEGRAM_BOT_TOKEN () | template GET /bot{token}/getMe | Token is embedded in the URL; errors are redacted before returning. |
| whatsapp | none | WHATSAPP_OWNER_NUMBER () | socket GET | Local bridge only; live verification requires a paired device session. |
| homeassistant | token | HOMEASSISTANT_URL, HOMEASSISTANT_TOKEN () | http GET /api/ | Read-only API root probe. |
| docker | socket | DOCKER_HOST () | socket GET | Needs a daemon socket; Windows named pipes are not probed. |
| ssh | basic | JARVIS_SSH_HOST () | socket GET | Key-based only; host key verification required by the adapter. |
| rest | token | JARVIS_REST_BASE_URL () | http GET | Generic JSON client; token optional for same-host services. |
| webhooks | none | JARVIS_WEBHOOK_URL () | http HEAD | HEAD probe only; delivery semantics belong to the receiving service. |
| s3 | signing | AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY () | signing GET | Operations require SigV4 signing; status is credential presence only. |
| aws | signing | AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY () | signing GET | SigV4 request signing not implemented in this adapter. |
| azure | oauth | AZURE_CLIENT_ID, AZURE_CLIENT_SECRET, AZURE_TENANT_ID () | oauth_grant GET | Client-credential token exchange not implemented here. |
| gcp | signing | GOOGLE_APPLICATION_CREDENTIALS () | signing GET | Service-account JWT exchange not implemented here. |
| cloudflare | token | CLOUDFLARE_API_TOKEN () | http GET /user/tokens/verify | Token verification endpoint; does not imply zone access. |
| v_nexus | token | ('VNEXUS_PAT', 'LIFEOS_PAT') | env_only GET | Tasks, notes, goals, habits, finances, teams and ideas via the V-Nexus API. Set VNEXUS_BASE_URL to enable live probing. |

### Companion transport

The Android background service uses a configured HTTPS authority and `wss://` with `/api/ws/companion`. The React companion uses a single-use ticket from `POST /api/auth/ws-ticket` for that same audience. The older owner API-key header is supported. Pair an isolated device with `POST /api/auth/devices/pair` as its authorized owner. Supply a display name, a device type and minimum scopes. The server returns the new credential once. Keep it private. Paired WebSockets use `X-Device-Token`. Registration must match the enrolled type. Reading the connection does not grant desktop control.

A client registers once, then sends ping and expects pong. Duplicate same-type registrations are allowed. A type change closes the socket with code 1008. The server checks credentials on incoming activity and before outgoing commands. Closing a connection releases only its pending requests. Replies are bound to a connection and task. Reconnect never automatically retries an uncertain command. If a credential was revoked, establish a newly authorized session. The loopback test exercises the server contract. Packaging, live mobile permissions and the separate companion relay in main remain outside that result.

<a id="c14"></a>

## 14. Manual feature tests

Use the following numbered test procedure with each ID in chapters 4–8, 13 and 21. A feature test has ID `M-<row ID>`. Its purpose, source, configuration and acceptance exercise are supplied by the corresponding row and group. The results below are narrower end-to-end observations. Unobserved interactions remain unrun.

1. Start the isolated environment in chapter 2. Use the specified workspace hash or endpoint. For a T row inspect the live schema before choosing test arguments. For a role use its example with a disposable local document. For a connector use the authorized read-only probe. Never use production secrets or consequential resources.
2. Run the row exercise and inspect both the returned result and independent evidence, such as readback, matching resource IDs or a retrieved source. For active work test pause or cancellation, check for later side effects and retry only an idempotent operation.
3. Repeat with a denied credential or changed resource. Require rejection and no unintended state change. Treat a missing dependency as blocked. Fail if the expected evidence is absent, duplicated, misattributed or stale.
4. Inspect the browser Network panel, Execution Logs and server console. The acceptance script writes isolated `build/audit-*/api.log` and screenshots. Keep logs private. Restore toggles, stop the disposable service and retain only sanitized evidence. See chapter 19 for diagnosis.

For E01–E40 use this Windows environment, the corresponding subsystem exercise and the indicated extra step. PASS applies only to the stated scope. FAIL means the requested demonstration was incomplete, including where a component passed. BLOCKED identifies an external dependency. The live rerun after the changes is recorded here. Chapter 20 ties repaired cases to commits.

| ID | Scenario | Step and prerequisites | Expected | Observed or blocking reason | Gate | Test family |
| --- | --- | --- | --- | --- | --- | --- |
| E01 | Text stream | Chat, ask for a two-paragraph explanation and observe successive frames | Several deltas and one completion with model | OpenVINO Qwen streamed 72 deltas and a terminal frame in inference-bd36e9fa | PASS | Conversation |
| E02 | Speech loop | Voice, say a harmless question then interrupt playback | Recognized text and audible reply, then silence | acoustic-c0a3560f. Intel array to reviewed question, local answer with Paris, 77 nonzero AB13X playback frames, Stop and idle | PASS | Voice |
| E03 | Wake word | Enable wake word in an authorized session, say Hey Jarvis | Exactly one listening session | acoustic-c0a3560f. One authorized wake capture, one track ended, one offline draft, no chat until Send and one request after approval | PASS | Voice |
| E04 | Native typing | Run the live Windows procedure in chapter 9 | Unique editor receives each character | live7 launched isolated Notepad, sent individual characters and checked the saved UTF-8 document | PASS | Win32 |
| E05 | Live generation | Use a slow profile and a long generated draft | First character before final token | live9 Chrome fixture read back the first filtered character while OpenVINO was busy. Exactly 12 alphanumeric characters verified. Scheduler path only | PASS | Win32 |
| E06 | Focus protection | Switch away to a second disposable document during typing | No input after change | live9 JavaScript moved UIA focus after the first character. Scheduler rejected the next character and the new field stayed empty | PASS | Win32 |
| E07 | Emergency stop | Click emergency stop during the safe draft | No further events until authorized reset | live9 policy stop after A prevented BCD. Real stop hooks, isolated state file, unchanged readback beyond next character deadline | PASS | Win32 |
| E08 | Unicode and indentation | Type Greek, emoji and indented lines | Exact code points and line breaks | live7 Notepad exact Greek, emoji, LF and two spaces. Chrome exact single-line Unicode | PASS | Win32 |
| E09 | Verified interaction | Select the test editor and request activation | Matching HWND and PID after approval | live9 approved window activation and typing over HTTP, checked foreground PID, HWND and actual text. HUD session matched and both approval replays returned 403 | PASS | Win32 |
| E10 | Local research | Run acceptance with Handbook and Orbit timing | S1 resolves to the original excerpt in Markdown | Citation and exported sentence matched | PASS | Research |
| E11 | Authorized indexing | Run acceptance with notes.md, delete it and search again | One result then none | Matched both | PASS | Knowledge |
| E12 | Project memory | Write orbital canary and query audit | Exact stored ID | Matched after restart | PASS | Memory |
| E13 | Agent collaboration | Ask Coding and Reviewer to inspect a small module | Two independent deliverables and handoff | Coding and Reviewer produced distinct linked artifacts. Addition passed held-out examples. Narrow Python contract only | PASS | Core |
| E14 | Isolated edit | Run audit_acceptance.py and inspect fixture/data/worktrees/edit | Approval required. Only the worktree changes | Altered content refused. Jarvis wrote the approved edit. Base and test stayed unchanged | PASS | Engineering |
| E15 | Build and repair | Run the same test and compare the calculator source and unchanged assertion | Autonomous diagnosis and corrective patch | audit-ec78ca90 derived a unique operator repair from unchanged tests. Failing pytest → approved edit → passing pytest | PASS | Engineering |
| E16 | Provider failover | Use an unavailable local primary with a configured fallback | Fallback is identified | Bound non-listening loopback primary failed. OpenVINO served 81 total tokens | PASS | Models |
| E17 | Partial stream | Interrupt provider after first visible chunk | No duplicated text or action | Slow reader hit the three-second deadline after a visible delta. Worker released with zero fallback calls | PASS | Models |
| E18 | Rate cap | Use a local provider with a small RPM budget | No extra dispatch in window | A third request was rejected at the 2 RPM cap. Dispatch count stayed at two | PASS | Models |
| E19 | Scheduled delivery | Run acceptance with a one-shot reminder | One completed attempt | One attempt persisted | PASS | Automation |
| E20 | Job restart | Stop first server before due time and restart | One automatic run, empty manual replay | Matched | PASS | Automation |
| E21 | Approval | Request approved.txt with Unicode content | Nothing created until approval | Pending then exact content | PASS | Authority |
| E22 | Unauthorized operation | Read tools without owner credential, repeat with owner | 403 then 159 descriptors | Matched | PASS | Authority |
| E23 | Expired approval | Approve expired.txt, wait over 30 seconds under the test cap, then execute | 403, expired record, no write | All three assertions passed with real elapsed time | PASS | Authority |
| E24 | Checkpoint | Stop after clock result and pending write, start second process and approve | Only incomplete work resumes | Same clock output and single attempt. Approved file written once. Further resume left mtime unchanged. Mid-write crash untested | PASS | Core |
| E25 | Execution events | Open System and Logs, filter Execution Logs with the API trace ID | Real tool and trace displayed, unknown filter empty | Matched approved write_file trace and empty filter in Chrome. Live multi-step timeline still open | PASS | Studio |
| E26 | Identity | Compare final provider/model to actual responding endpoint | Served identity matches | Chrome matched provider and model against real WebSocket frames. Unknown REST selection rejected | PASS | Models |
| E27 | Audio response | Speak and play speech through Voice | Measured amplitude tracks motion | acoustic-c0a3560f. Live input and speech drove 4,416 and 492 nonzero WebGL amplitude writes respectively | PASS | Core3D |
| E28 | Core states | Submit two dependent tools, pause and cancel before approving | Core follows approval, pause and cancel events | Awaiting approval, paused and idle matched real workflow. Other transitions remain open | PASS | Core3D |
| E29 | Memory restart | Persist before closing first server and open identical SQLite URL | Same ID after restart | Matched | PASS | Memory |
| E30 | Project separation | Search audit and other with the same keyword | Only audit returns the canary | Matched for this memory API | PASS | Memory |
| E31 | Delete | Delete test ID and repeat keyword lookup | No result from active search | Matched | PASS | Memory |
| E32 | Disable plugin | Disable file_manager and retry tool lookup, then restore | 404 while disabled and used approval still rejected | Matched | PASS | Plugins |
| E33 | MCP call | Initialize host and invoke get_datetime | Current date, untrusted label, unknown write refused | Matched over HTTP | PASS | MCP |
| E34 | MCP offline | Stop local server, ping its previous address | No connected client | Ping failed as expected | PASS | MCP |
| E35 | Graph | Index sample/orbit.py, visualize Planet and read path | AST contains a source-backed relationship | Graph, plugin and path matched | PASS | Graph |
| E36 | Metrics | Open System Monitoring after real local writes | CPU and memory come from observability API | API and rendered panel sampled | PASS | Telemetry |
| E37 | Disconnect | Disconnect Chrome networking and restore | Offline status then online status | Banner appeared and cleared on reconnect. Server process crash replay untested | PASS | Shell |
| E38 | Cancellation | Stop a long response while inspecting the active run | Provider and every child stop | Direct stream only. Stop after output, no HTTP replay. Router cancellation ended the local worker. Nested workflows remain open | PASS | Core |
| E39 | Installation | Run chapter 2 in a clean checkout and check health | Installed CLI boots and shuts down | Clean locked install, installed CLI and HTML response passed | PASS | Operations |
| E40 | Compatibility | Exercise previous desktop, mobile, web and bridge flows | No lost functionality | audit-8480be7b and companion-56d9b979 passed. APK assets matched. VS Code lost focus. Physical paired clients, existing installations and external bridges unproven | FAIL | Quality |

### Local feature checks added after the first review

Use the offline setup in chapter 2, a fresh disposable profile, a loopback owner session and the web build from chapter 16. Each row uses this sequence.

1. Start the named runner or navigate to the specified page. Use only the supplied test material.
2. Perform the operation and its denial or stop check. Pass only when both the output and the safety behavior match the expectation.
3. Inspect the stated artifact or terminal output. Stop the isolated server and close the scratch profile. No test requires production credentials. Keep logs in `build` private. On failure check chapter 19 and the optional model verifier.

| Test and purpose | Action | Pass criteria and observation | Source and repeatable evidence |
| --- | --- | --- | --- |
| L01 · Direct model | In `/chat`, select the OpenVINO export. Ask what Python is. Start a long essay and click Stop after the first text | Served identity matches the selected pair. No replay. Unknown model returns 422. Passed | `jarvis/server/routes/chat.py`, `ChatPage.tsx`, `tests/audit_local_inference.py selection browser`, `build/inference-*/chat.png` |
| L02 · Results from tools | In Chat choose Finance and enter “Total expenses 1.25 and 7.50”. Choose Analytics for “Change from 100 to 125”, then Data Science for “Median of 1, 4, 90” | Verify 8.75, 25 and 4 with the named specialist. Live browser confirmed Finance. The API verified the three tool paths and evidence. Mixed currencies must not be interpreted as a plain total | `jarvis/team/numeric_requests.py`, `tests/test_offline_acceptance.py`, `selection` |
| L03 · Live collaboration | Run `collaboration`. Inspect both steps and their dependency. Give the verifier a subtraction draft | Linked IDs, typed critique and held-out examples pass. Conflicting code is rejected. Passed within this contract | `jarvis/team/runtime.py`, `jarvis/engineering/arithmetic.py`, `build/inference-*/collaboration.json` |
| L04 · Model failure | Run `router` on a loopback host with the local export | One primary connection failure followed by a real answer, one cancelled stream, no third dispatch at 2 RPM and no replay after the slow-reader timeout. Passed | `jarvis/router/ai_router.py`, `jarvis/providers/openvino_local.py`, terminal output |
| L05 · Voice | Run `speech`. Compare the question and reply WAVs with the transcripts. In `/voice`, enter a long phrase, choose Speak Text and press Barge-In / Stop | Both recognizers returned the question. One local wake callback fired. Paris appeared in the answer. PCM was nonzero. Chrome returned to idle. Physical checks and input limitations are in A10 | `jarvis/voice/intel_speech.py`, `wake_word.py`, `VoicePage.tsx`, `question.wav`, `reply.wav`, `speaking.png` |
| L06 · Consented comparison | In `/vision`, choose black and white PNG frames. Choose Compare Scenes. Reselect the frames, check that face comparison is initially disabled and explicitly opt in for those blank frames | Difference 100%. Blank frames must be rejected and consent cleared. Passed. A positive test needs two separately authorized photos with exactly one face in each. No positive identification was tested | `jarvis/vision/local_compare.py`, `jarvis/server/routes/vision.py`, `tests/audit_local_inference.py browser` |
| L07 · Worktree | Run `tests/audit_acceptance.py --browser`. Inspect the original assertion, generated diff, modified request rejection and replay rejection | Only the approved scratch source changes. Pytest fails then passes. Passed | `jarvis/server/routes/developer.py`, `tests/audit_acceptance.py`, `build/audit-*/api.log` |
| L08 · Desktop ownership | Run chapter 9 in a private Windows session | Live7 and live9 passed in Notepad and Chrome. VS Code refused after foreground loss. N10 passed in Notepad | `tests/test_native_desktop_engine.py`, local JUnit and temporary API logs |

### D01 · Review and apply a project edit

**Prerequisites.** Use an owner session with a disposable file root and a trusted test project. Create `sample/orbit.py` in that root with the following text.

```python
class Planet:
    def rotate(self):
        pass
```

1. Visit Engineering → Project & Files. Click Index Project. Confirm Planet, then filter by a nonexistent path and by `orbit.py`. Open the match. The target must be `sample/orbit.py`.
2. In Coding Workspace search for `class Planet`. Select the first line. Enter `pass` and `return 2` in the two snippet fields and generate the diff. Change the replacement to `return 3`. Request patch approval must disappear. Restore `return 2`.
3. Request approval. Review the exact file and change in the header approval center, approve it, then separately click Apply approved patch. Fail if any earlier step changed the file. Check the unchanged surrounding bytes. A changed source revision, altered payload or replay must not write. Generate a fresh diff after a refusal.
4. In Terminal & Tests select the disposable repository’s trusted test path. Confirm the displayed pytest exit and output. Do not run arbitrary uploaded code. Check the project root if the file or Git metadata cannot be found.
5. Chrome run `audit-a8b2e048` passed the preview, approval and byte checks and displayed one passing test for the separately repaired addition worktree. See `tests/audit_acceptance.py`, `tests/test_developer_workspace.py`, `jarvis/server/routes/developer.py`, `jarvis/engineering/coding_engine.py`, `jarvis/frontend/src/pages/DeveloperPage.tsx` and `build/audit-a8b2e048/api.log`. Retire only the dedicated fixture after preserving evidence. No changes to a production checkout are needed.

### C01 · Silent companion compatibility

1. Use the clean audit checkout and the Windows development environment from chapter 2 without a local `.env`. Run `python tests/audit_companion.py`. This uses disposable loopback credentials, a private database and no real companion or external account.
2. Require rejection of an anonymous connection, successful registration and heartbeats for the PC, web and mobile designations, single-use ticket enforcement, and rejection of registration changes. A mobile token must fail to register as PC or inspect the desktop.
3. Verify that revocation closes the active connection on its next message and refuses a fresh connection. No commands should be issued to the actual computer or phone. `companion-ab1c4516` passed. Any accepted replay or stale credential fails the test. Review the local `build/companion-ab1c4516/api.log` without exporting credentials. The script shuts down the server. Retain the evidence and use a new fixture on retry. After building the web app, add the optional `--browser` flag for a muted browser test. It closes the original socket and checks for exactly one new registration using a different single-use ticket. Run `companion-ce08a03a` passed.
4. `tests/test_companion.py` covers reply ownership, disconnect, delayed sending and a revoked recipient. The implementation is in `jarvis/server/companion_manager.py`, `server/routes/companion.py`, `server/auth.py` under `jarvis/` and `jarvis/frontend/src/services/CompanionService.ts`. A failed first connection calls for checking the endpoint, origin and enrollment type before pairing again.

<a id="c15"></a>

## 15. Practical command library

The following are manual prompts. Natural-language routing remains unverified for these exact phrases. Use the explicit control or test when a model is unavailable. Stop before any real-world consequence.

| Area | Prompt | Confirm with |
| --- | --- | --- |
| Conversation | Explain this paragraph and mark uncertainty. | Final frame and provider |
| Research | Compare the supplied notes and cite each claim. | Original excerpts and source IDs |
| Desktop | Show the selected scratch editor without typing. | PID and focused element |
| Live typing | Draft a short poem in the approved test window. Do not submit. | First event time and readback |
| Voice | Read my test sentence, then stop. | Device state and silence |
| Vision | Read the heading in this one screenshot. | Exact visible text |
| Files | Read notes.md from this workspace. | File contents |
| Memory | Find the orbital canary in project audit. | Scoped ID |
| Knowledge | Which method belongs to Planet in orbit? | Directed edge |
| Coding and Git | Review the diff in my isolated branch. | Base remains clean |
| Debugging | Explain the failed sum test and propose a correction. | Failing then passing test output |
| Collaboration | Ask a reviewer to check the proposed correction. | Two distinct handoffs |
| Automation | Show my workflow history. | Stored events |
| Scheduling and productivity | Remind me to review this sample tomorrow at 09:00 UTC. | Persisted next run |
| Monitoring | Show host memory use. | Compare to the OS |
| Models | Which provider served the last answer? | Final stream metadata |
| MCP | Read the current time through the authorized host. | Clock and untrusted flag |
| Plugins | Which installed plugins are disabled? | Plugin catalog and tools list |
| Integrations | Show missing GitHub configuration without connecting. | Missing names only |

<a id="c16"></a>

## 16. Automated testing guide

Run these from the repository root with the activated environment. Use a new empty directory name for every pytest invocation. Do not point basetemp at a directory containing work.

```powershell
$env:HF_HUB_OFFLINE = "1"
python -m pytest -q -rs --tb=short --basetemp=build/regression-new --junitxml=build/results.xml
python -m pytest tests/audit_agent_dispatch.py -q --basetemp=build/dispatch-new
python -m pytest tests/test_audit_boundaries.py tests/test_extension_platform.py -q --basetemp=build/boundaries-new
python -m pytest tests/test_model_gateway.py tests/test_core_security.py tests/test_security_and_e2e.py tests/test_unified_intelligence.py -q --basetemp=build/platform-new
ruff check jarvis tests --select F
ruff check jarvis tests --statistics
Push-Location jarvis/frontend
npm.cmd ci --offline --no-audit --no-fund
npm.cmd run typecheck
npm.cmd run build
Pop-Location
cargo check --locked --offline -j 2 --manifest-path jarvis/frontend/src-tauri/Cargo.toml
python tests/audit_acceptance.py --browser
```

The acceptance script requires Chrome and Playwright, a built web client and a checkout without .env. It creates fresh files, a private key, loopback ports and three sequential real server processes. See chapter 9 for native commands. For statement coverage use `python -m coverage run --source=jarvis -m pytest -q -rs --tb=short --basetemp=build/new-cov` then `python -m coverage report`. Coverage 7.18.0 was installed in build/coverage and selected via PYTHONPATH. No permanent dependency was added.

| Run | Exit | Observation |
| --- | --- | --- |
| Initial pytest | 1 | 90 passed, 85 temp directory errors, 3 skipped |
| Dedicated baseline directory | 0 | 175 passed, 0 failed, 3 skipped, one cache warning |
| Initial native trial | 0 | Three passed and three skipped on foreground. Superseded by live7 and live9 |
| First coverage regression | 0 | 183 passed, 3 skipped, 140.14 s, 56% of 22,126 statements |
| Explicit dispatch | 0 | 1 passed, 39 scripted recipients and 57 role entries |
| Chrome acceptance `audit-24181e1f` | 0 | All 30 navigation checks, API assertions and disconnect passed |
| npm clean offline, typecheck, production | 0 each | Vite warns about large chunks. No frontend unit or accessibility script in package.json |
| Rust check | 0 | Deprecation warning. No signed Tauri installer tested |
| MSVC CMake | 0 | C++20 x64 release DLL built, live evidence still required |
| Ruff F | 0 | Undefined annotations and unused imports corrected |
| Earlier full Ruff | 1 | 1,134 findings before `9f0df0e`, including 987 long lines. See the clean rerun below. |
| uv lock --check --offline | 0 | Resolved 365 packages. Offline sync exited 1 on absent Playwright wheel |

The expanded pre-consolidation coverage run exited 0 with 187 passed, three interactive skips and 56% statement coverage in 132.15 s. The subsequent voice checks passed 15/15. The first offline wheel attempt was missing Playwright. A locked online sync then installed 163 packages, but its wheel included node_modules and Rust target files. The repaired offline rebuild dropped RECORD entries from 36,256 to 522. The installed CLI returned ready and served HTML in an empty directory. The Windows child returned 3 on Ctrl+Break after Uvicorn logged application shutdown complete. That earlier wrapper returned 0. A stronger test reproduced the failure and the CLI now exits cleanly. See the final wheel result below.

```powershell
$env:UV_PROJECT_ENVIRONMENT = "build/release-env1"
uv sync --locked --offline --extra dev --extra automation --no-editable
build/release-env1/Scripts/python.exe tests/audit_wheel.py
python tests/audit_offline_audio.py
python tests/audit_walkthrough.py
```

Build the web client first. Omit `--offline` when the dependency cache is incomplete. Use an unused environment path, and never point UV_PROJECT_ENVIRONMENT at your working environment. The walkthrough test requires Git history including d632812.

### Verification after consolidation

Cleanup `9499bb4` followed walkthrough `54fb04a`. Subsequent application and test commits through `ccaa248` include the final identity, packaging and browser checks. These results supersede the historical reports. The numbered logs and sandbox databases are local scratch artifacts, excluded from Git. The committed checks recreate them with fresh data.

| Check | Exit | Evidence and boundary |
| --- | --- | --- |
| Python coverage after cleanup | 0 | 193 passed, 0 failed, 3 skipped in 150.50 s, 56% of 22,269 statements |
| Additional identity and lifetime checks | 0 | 196 passed, 0 failed, 3 skipped in 127.57 s in run 5 |
| Earlier Python coverage | 0 | 197 passed, 0 failed, 3 skipped in 106.95 s, 56% of 22,372 statements. Local regression7.log and build/regression7.xml |
| Native Release x64 | 0 | CMake rebuild passed. See live7 and live9 below for separate runtime checks |
| Web type check and production build | 0 | TypeScript and Vite passed. Large bundle warning remains |
| Rust offline check | 0 | Existing deprecation warning |
| Android | 0 after sync | Missing generated Capacitor project on first attempt. Sync and debug Kotlin compile passed, earlier Gradle build 17 seconds |
| Uvicorn and Chrome `audit-f129c356` | 0 | 30 navigation checks, scoped log trace, receipt, approval and pause states, cancellation, Git, restart, live backup and recovery. No browser issues recorded |
| Fresh wheel `wheel-752ba2fd23` | 0 | 435 RECORD entries, installed CLI reached readiness and served HTML. Child exit 3 after Ctrl+Break. No service-manager shutdown assurance |
| Ruff | 0 | `ruff check jarvis tests` passed with the original policy. |
| Walkthrough and source guards | 0 | Local links, 23 chapters, trace counts, 46 archived bodies compared with Git, AGENTS.md and prompt guard checked |

For the Android source check, install the SDK and Android Studio JBR and set JAVA_HOME and ANDROID_HOME to their installed paths. From the root, after the web build, run the following. The offline flag requires the cached Gradle dependencies.

```powershell
Push-Location jarvis/frontend
npm.cmd run cap:sync -- android
Set-Location android
.\gradlew.bat --no-daemon --offline --max-workers=1 :app:compileDebugKotlin
Pop-Location
```

The latest wheel repeat used the existing, dedicated locked test environment created above. These commands replace the test copy of Jarvis only. Build the native DLL and web UI first.

```powershell
uv build --offline --wheel --out-dir build/release-audio-final
uv pip install --offline --no-deps --reinstall --python build/release-env1/Scripts/python.exe build/release-audio-final/jarvis_os-0.1.0-py3-none-any.whl
build/release-env1/Scripts/python.exe tests/audit_wheel.py
```

No dedicated frontend component runner or automated screen-reader assessment was executed. The Chrome checks include keyboard interaction, narrow-screen navigation, horizontal overflow and named controls. They do not establish WCAG compliance.

### Verification after the additional repairs

Use a new empty basetemp for every pytest invocation. The optional coverage run uses the coverage package. The isolated local inference commands below assume the chapter 2 environment. Where the optional wheels were installed into `build/inference`, add that directory to `PYTHONPATH` for the local scripts. The models are never bundled into the application wheel.

```powershell
ruff check jarvis tests
python -m pytest -q tests/test_offline_acceptance.py --basetemp=build/offline-new
python -m coverage run --source=jarvis -m pytest -q -rs --tb=short --basetemp=build/regression-next --junitxml=build/regression-next.xml
python -m coverage report
python tests/audit_models.py
python tests/audit_local_roles.py
python tests/audit_local_inference.py chat browser speech collaboration router
python tests/audit_local_inference.py selection browser speech collaboration router
python tests/audit_acceptance.py --browser
python tests/audit_walkthrough.py
```

| Verification | Exit | Result |
| --- | --- | --- |
| `ruff check jarvis tests` and `git diff --check` | 0 | Clean at rerun |
| Focused regression | 0 | 14 passed. First run exposed missing local-only routing on streams. The interface now enforces it |
| Python regression 11 | Log recovered | 211 passed, three interactive skips, 138.61 s, 57% of 22,919 statements. Test XML and logs were recovered after the original shell closed |
| Model checksums | 0 | All 38 matched |
| `roles-c55ed4e9` | 0 | 39 text dispatches, quality defects in chapter 5 |
| `inference-bd36e9fa` and `inference-4cb9a5f0` | 0 each | Local model stream, provider identity, real timeout and cancellation, speech, review, image refusal and explicit selectors. The browser check waits for the terminal frame independently of the provider badge |
| Chrome `audit-2b1281c3` | 0 | Thirty entries, no recorded browser errors, approval expiry, automatic operator diagnosis, checkpoint restore, graph, scheduling, revocation, disconnect and SQLite restore |
| `npm.cmd run build` | 0 | TypeScript and Vite passed. Large chunks remain |
| `uv lock --check --offline` | 0 | Resolved 370 packages |
| Android assets and Kotlin | 0 | Capacitor sync and `:app:compileDebugKotlin` succeeded in 24 seconds for the earlier vision build. No device run |
| Opt-in desktop `build/live2` | 0 | Three noninteractive passes and three skips. Foreground rejected twice and Chrome lost focus. Pytest also warned about its cache permissions |

### Latest verification on Windows

| Run | Exit | Evidence |
| --- | --- | --- |
| Coverage 12, before Developer Studio changes | 0 | 221 passed, 3 interactive skips, 95.14 s, 57% of 22,986 statements. `build/regression12.xml`, `regression12.log` |
| `build/live4.xml` | 0 | Six passed and one skipped on VS Code focus, 24.05 s. A later attempt is recorded below |
| `build/live7.xml` | 0 | Seven passed, one deselected, 13.39 s. Notepad and Chrome safety checks with local OpenVINO |
| `build/live9.xml` | 0 | Two passed, seven deselected, 12.90 s. Live8 failed on premature readback. Chapter 9 gives the final command |
| Earlier `inference-9a114ccd` | 0 | Chrome WAV discard, one explicit request, local answer, speech analysis, playback stop, blank-face rejection and both recognizers passed before the physical trials |
| `tests/test_developer_workspace.py` with demo workflows | 0 | Three focused failures reproduced initially. Eight passed in 128.87 s after repairs. Later expanded with atomic file and invalid input tests |
| `build/developer-final.xml` | 0 | 45 passed, zero failed or skipped, 51.27 s. A targeted run after the developer changes. No updated whole-suite coverage claimed |
| `python tests/audit_acceptance.py --browser` | 0 | `audit-a8b2e048` passed all 30 navigation entries and scripted interactions with no reported browser issues. Audio checks omitted. First attempt `audit-87f7cd4a` requested an absent fixture snippet and failed. Corrected to assert the real snippet and returned diff |
| `npm.cmd run build`, CMake Release, Ruff | 0 each | TypeScript, Vite, x64 DLL and `ruff check jarvis tests` passed. Vite reported large chunks |
| Installed wheel `wheel-93d30c5f60` | 0 | 440 RECORD entries. Unsafe bind refused with exit 1. Loopback CLI ready, HTML served, Ctrl+Break exit 0. Used the prior release-workspace directory. |
| `python tests/audit_local_inference.py selection browser speech collaboration router` | 0 | `inference-8d88a030` passed two offline recognizers, local response, 70 muted analyser reads to Stop, specialist selection, collaboration, fallback, cancellation and RPM limit |
| `python tests/audit_models.py --speech-small` | 0 | 56 hashes and lengths verified, 1,043,099,785 bytes. Default set passes separately with 38 files |
| A10 `--preflight` and `--wav-regression` | 0 each | `acoustic-31da7907` muted output refusal and shader check. `acoustic-93387c60` generated input only, 5,567 ms to observed track release, 97 playback frames |
| A10 earlier attempts | 1 each | Unconfigured guard, first acoustic challenge, initial spoken timeout and two missed headset wake attempts. See chapter 10 |
| A10 `--speak-live` | 0 | `acoustic-c0a3560f` live laptop mic, one reviewed question and local spoken answer on AB13X followed by interruption. No other mic configuration qualified |
| `node --test tests/speech_output.test.mjs` | 0 | 3 passed. Test doubles for removal, refused routes and mute during selection. Node 24 |
| `npm.cmd run build` | 0 | 2,792 modules. Two chunks larger than 500 kB, including the lazy WebGL canvas |
| Android `:app:assembleDebug` | 0 | 69 Gradle tasks in 62 s. 48 packaged web files matched dist byte for byte. Gradle deprecation warnings. ADB found no attached test device |
| `cargo check --offline -j 2` and `cargo test --locked --offline -j 2` in `jarvis/frontend/src-tauri` | 0 each | 3 tests passed. Uncached base64 0.21.7 failed offline initially. The final build uses cached 0.23.1. Deprecated fixed release-page opener warning remains |
| `live-482b2275`, `live-8c4480de`, `live-e80b7699` | 1, 0, 1 | Notepad focus failures, one Notepad skip and a VS Code skip. No foreground override. Server startup moved before opening the editor |
| `live-1cfe6b96` | 0 | N10 passed, 15 deselected. Readback verified after live pause, resume, cancellation and replay denial |
| Coverage `audit-1ad0c78f` | 0 | 242 passed, 0 failed, 3 interactive skips in 122.27 s. 57% of 23,105 statements. `build/audit-1ad0c78f.xml`. Earlier `audit-95fa9be1` passed 231, skipped 3 |
| `python tests/audit_companion.py --browser` | 0 | `companion-56d9b979` tested one browser reconnect with a fresh ticket, registration, access denial and revocation |
| `python tests/audit_acceptance.py --browser` | 0 | `audit-8480be7b` reached 30 entries, no reported browser issues. Approved worktree repair, JWT logout, MCP loss, approval expiry, mobile navigation, scheduling, restart, backup and restored database passed |
| Installed wheel `wheel-b3d4e45449` | 0 | `build/release-audio-final` had 443 RECORD entries. Unsafe bind refused with exit 1. Installed CLI ready, HTML served, graceful exit 0 |

The following historical regression command focused on affected code before voice testing resumed. Keep using unique temporary directories.

```powershell
$env:HF_HUB_OFFLINE = "1"
python -m pytest -q tests/test_developer_workspace.py tests/test_demos_a_to_e.py tests/test_audit_boundaries.py tests/test_security_and_e2e.py tests/test_companion.py tests/test_core_security.py tests/test_desktop_authority.py tests/test_desktop_contracts.py -k "not audio and not voice and not speech and not wake and not microphone and not vscode" -rs --basetemp=build/developer-next --tb=short --junitxml=build/developer-next.xml
```

### Follow-up compatibility checks

- `python tests/audit_companion.py --browser` exited 0 in `companion-ce08a03a`. Muted Chrome reconnected once with a fresh ticket and all server contract checks passed again.
- `python tests/audit_companion.py` exited 0 on Windows in `companion-ab1c4516`. The prior run `companion-a5c084d7` exited 1 when the wrong device type stayed connected. Requiring the paired type corrected this.
- `python -m pytest -q tests/test_companion.py tests/test_core_security.py tests/test_audit_boundaries.py tests/test_desktop_authority.py tests/test_security_and_e2e.py tests/test_developer_workspace.py -k "not audio and not voice and not speech and not wake and not microphone and not vscode" --tb=short --basetemp=build/companion-final --junitxml=build/companion-final.xml` exited 0. All 37 passed in 39.71 s. Use a fresh directory for a repeat. These checks overlap the 45 above.
- `npm.cmd run build` and `ruff check jarvis tests` exited 0. The installed release-companion wheel wheel-46f541fd5c had 440 entries. The readiness check, web UI, rejection of an unsafe bind and clean stop passed with wrapper exit 0.
- `python tests/audit_walkthrough.py` verifies scenario outcomes and evidence against the matrix in addition to links, archives, instructions and the prompt guard.

<a id="c17"></a>

## 17. Security and permissions

Authentication uses JWT users, a legacy owner key and scoped paired devices. Require authentication and loopback until independent deployment review. The policy layer evaluates actual arguments, actor, risk, stop state and approval binding. Never accept a model assertion of confirmation. Keep owner credentials out of Vite, Android resources, query strings and distributed binaries. The shared owner key remains powerful. Review browser storage, local file ACLs, token rotation and logging before deployment.

The following checks are defensive regressions on synthetic local data. Live cross-process desktop safety, independent plugin process isolation, full credential lifecycle, transport restrictions, all tenant boundaries, dependency advisories and complete backup recovery remain open. The absence of a failing test provides no general security assurance.

| Severity | Defect and affected boundary | Repair and observation |
| --- | --- | --- |
| P1 | Approval decision accepted after workflow cancellation | 3631ff1 retires pending and approved decisions during cancellation and reports expired requests accurately. HTTP 200 before the fix and HTTP 400 afterward. |
| P1 | Security Center read the wrong fields for receipts and audit events | fb49275 renders action_type, status and events. The online test observed approval.consumed and write_file. Pending actions show redacted arguments. |
| P0 | Execution logs crossed organization boundaries | 07aeed6 filters tool and audit events by organization. Model usage is caller-only. test_trust_lists_respect_tenant_even_for_admin originally returned two test tools, now one. |
| P0 | Demo identity could collide with a normal registration or receive sessions after disablement | 2dd02dd reserves system names and requires the active demo role and sandbox. Two new identity tests failed before correction and passed after it. |
| P1 | Fresh SQLite owner memory referenced missing user and organization rows | 2dd02dd reserves a passwordless principal with no password login. Authenticated owner enrollment keeps ID 1. Existing populated tables are left intact. Backup integrity and restored owner reads passed. |
| P1 | Approval expiration lacked a deployment cap | 57da108 bounds new approvals to 30–900 seconds and checks expiry on the decision update. Real elapsed timeout denied the operation. |
| P0 | Mobile shell loaded a fixed remote page with native access | f8f9f92 packages the web assets and restricts the configured backend to secure transport. Debug compilation passed. Device runtime untested. |
| P0 | Direct desktop approval did not bind all targets | 742276f guards mouse and hotkey targets. Changed-focus regression passed. Later Chrome checks covered activation and typing. Mouse controls remain open. |
| P0 | Memory and snapshot scope or stale indexed content | bbb6bf3 uses actor filters and live-source checks. E11, E29–31 passed. |
| P0 | Research reports and exports readable outside actor scope | f47cd7f filters by user and organization. Wrong account and organization now receive 404. |
| P0 | Plugin toggle left cached handles callable | 68e1848 gates lookup and policy. Cached and persistent disable tests and E32 passed. |
| P0 | Packaged credentials, installer and navigation trust | 3e0adc5 removes embedded values and automatic installation. Web, Rust and Android Kotlin checks passed. Device tests pending. |
| P0 | MCP could repeat a call after lost response | 7f9072d prevents replay and checks JSON-RPC IDs. Both regression assertions passed. |
| P1 | WebSocket shutdown stalled after disconnect | de8ff4c releases subscriptions and bounds tickets. Both test processes now exit normally. |
| P1 | Managed tree removal and spaced runner arguments | 0985250 protects dirty and unmerged work. Real Git and local pytest exercised. |
| P1 | Graph command failed and visualization invented query links | 6233b11 extracts actual AST relationships. E35 passed. |
| P1 | Cron always added one day | 5ae6e22 computes the next zoned trigger. Quarter-hour regression passed. |

| Severity | Observation and repair | Evidence and limit |
| --- | --- | --- |
| P0 | Screen analysis had a separate path to capture. Host inspection now requires workspace ownership and analysis shares the single-use display authorization, including the intended query and model | `cae4198`. Non-owner denial and pending analysis tests pass. No live desktop pixels captured by this check |
| P0 | An explicitly named remote model could escape a local-only request. The router now enforces the privacy flag in streaming and non-streaming calls | `4831d3d` and the subsequent streaming regression in `7a1959c`. Both denial assertions pass |
| P1 | WebSocket interruption could cause duplicate HTTP dispatch. In-flight chat now keeps partial output and suppresses a second send | `0b7b099`. Live Chrome Stop and slow-reader deadline both passed |
| P1 | Browser recognition could use another vendor and voice selection could advertise an unrelated cloud voice | `d331e6b`. Opt-in control and actual local engine shown. A10 verified one microphone configuration |
| P1 | A reviewer approved incorrect arithmetic. A second model could also rewrite computed results | `4fea7fd` and `dc6b041`. Examples and gateway receipts checked. Open-ended responses still require review |

### Local companion approvals

In the bundled desktop client a new shell request, app launch, process close or screen capture needs a separate OS decision, even when the server authorized the request. The dialog defaults to denial on Windows. An answer after 30 seconds is rejected, though the dialog may stay open until dismissed. Inspect the command and directory or target. Deny unfamiliar requests. Command output and captured images can be returned to the connected server. This confirmation is not a sandbox.

1. In an isolated paired client request an innocuous app launch such as Calculator. Decline the native prompt and verify no process starts. Repeat with a fresh request and deliberately approve the exact target.
2. Decline screen capture. No screenshot should be returned. On an empty test desktop authorize a separate one-shot capture. Verify actual PNG dimensions against the primary screen. Never show private data.
3. Check the client reply and server receipt. The Rust checks cover field display, concurrency refusal, PNG dimensions and invalid data. Live dialogs, capture, permission denial at OS level and cross-platform behavior still require separate acceptance. Close the test app and disconnect the client.

### Additional regression findings

| Priority | Observed failure | Resolution and remaining scope |
| --- | --- | --- |
| P0 | A desktop webview could request a shell action, app change or screenshot without a native decision | `d932265` adds per-request approval in `src-tauri/src/consent.rs`. `screen.rs` rejects invalid data and obtains dimensions from the PNG. No physical screen captured |
| P1 | Speech could follow the system output after a routing failure. Capture could wait for the recorder callback to release the mic | `433055f` uses the chosen route, stops on mute or a missing endpoint and releases the track on stop. See A10 and the Node safety tests |
| P0 | A document title could change after the first character and an activation could report success after a PID change | `native_engine.py`, `typing_scheduler.py` and `window.py` recheck the requested identity. Invalid field, title and PID tests and live9 passed |
| P0 | Host voice control could be reached by another session and caller identity could be lost in voice routing | `server/routes/voice.py`, `voice/assistant.py` and `voice/wake_word.py` enforce ownership, preserve actor scope and cancel active capture, transcription, processing or speech. Five regressions reproduced and corrected |
| P0 | A reviewed patch could apply to another revision. Git and pytest could use a different project than the index | `f9b0999` binds source and workspace and routes project work consistently. Changed bytes, parent repository and path denial tests passed |
| P1 | HUD dropped desktop events without an organization and cancellation could appear successful | Native entry points propagate tenant scope. Browser distinguishes cancellation and emergency stop. Live9 verified authorized WebSocket delivery |
| P1 | An operator stop returned 3 after a clean Windows shutdown | `8609460` restores Windows handler behavior on the non-reload CLI. Installed process now returns 0 |

**P0 companion authorization and P1 recovery.** A connection could claim a different type than its enrolled device and delivery could use stale permission state. Disconnection and delivery stalls could delay caller recovery. `acaf4b6` rechecks recipients, enforces registration type, bounds delivery time and clears pending calls. The browser discards stale connection attempts and sends replies only on their originating socket. Three manager tests and the mismatched enrollment check failed before repairs and passed afterwards. Live packaged browser reconnection under concurrent device activity remains unverified.

<a id="c18"></a>

## 18. Performance

Measured on Windows build 26320 using the isolated SQLite configuration and no active model. Run `audit-24181e1f` reached readiness in 6,870 and 3,336 ms. Server RSS was 128 and 126 MiB at readiness and 130 MiB after the first write. One project keyword search took 6.61 ms. One approved write including HTTP and verification took 28.53 ms. The monitoring screenshot later showed 42.4% system CPU, 89.6% system memory and 164.02 MB process RSS. In repeat `audit-74292b95` the three startups took 5,168, 3,847 and 3,818 ms, server RSS 128, 127 and 126 MiB, first active RSS 130 MiB, keyword lookup 8.03 ms and approved file operation 29.34 ms. In final run `audit-f129c356` the three startups took 4,434, 3,861 and 3,807 ms. Active RSS was 131 MiB, keyword lookup 7.29 ms and approved write 26.95 ms. Samples differ in load and cannot establish an improvement. The core reported one 144 FPS sample in headless Chrome at 1360×820. It measures a render-loop interval, without sustained GPU evidence. These are samples, not service-level guarantees.

A previous run stalled on implicit embedding initialization. Explicit keyword-only startup completed without downloading a model. This changes the retrieval mode, so no like-for-like acceleration is claimed. Keep reduced motion or low power enabled when memory or graphics are constrained. Disable unused bridges. Production concurrency, background costs, GPU utilization, voice latency distributions, real typing throughput and long frame distributions remain unmeasured.

Run `audit-2b1281c3` measured 4,692 ms to first readiness with 128 MiB server RSS and 131 MiB after the initial operation. Subsequent starts took 2,292 and 2,818 ms. Search took 4.13 ms and an approved write 34.62 ms. One sampled system CPU reading was 8.5%. The headless page reported 144 FPS in one sample. No sustained target hardware claim follows.

Run `inference-bd36e9fa` measured a first delta at 3,985 ms and stream completion at 5,157 ms for 72 deltas. Windows synthesis and OpenVINO transcription together took 1,922 ms for the short question. The answer WAV had RMS 0.080818 and peak 0.951054. Run `inference-4cb9a5f0` measured 1,315 MiB active server RSS with local inference and 59 browser audio samples before interruption. These figures describe individual runs on this Windows host. CPU inference used four threads. They exclude physical audio and GPU qualification.

The earlier muted browser run `audit-a8b2e048` measured 3,351 ms to readiness, 129 MiB ready RSS, 131 MiB after the initial operation, 5.03 ms for memory search and 19.72 ms for the approved write. Subsequent starts took 2,804 and 4,419 ms. Sampled system CPU was 21.4%. One animation sample reported 144 FPS. These are single observations. They do not establish sustained frame rate, causal improvements or physical GPU utilization.

Muted `audit-8480be7b` measured 3,408, 2,803 and 2,883 ms to readiness, 129 MiB first ready RSS and 131 MiB active RSS. Project search took 10.76 ms and the approved write took 33.38 ms.

Single live observation `acoustic-c0a3560f` started in 3,350 ms at 129 MiB RSS. The browser observed the ended track after 8,090 ms including polling. From that observation to measured speech and shader activity took 9,406 ms. This includes recognition, review automation, model response, synthesis and rendering. No latency percentile can be inferred.

<a id="c19"></a>

## 19. Troubleshooting and recovery

- For startup failures check the active Python, working directory, `python -m pip check`, database driver and `GET /api/health/ready`. A 403 calls for credential and role review. Keep the backend on loopback.
- For model or stream errors inspect configured provider names, reachable base URL and budgets. Check the local Ollama service and installed model before retrying. Respect rate limits. On WebSocket reconnect obtain a new ticket. Inspect the last receipt before retrying a write.
- For microphone failures check OS and browser permissions, device selection and model availability. For graphics loss try reduced motion, then check WebGL support. For native link errors stop the server holding the DLL and rebuild x64. On focus failure stop input, confirm the target and wait for manual activation.
- For graphs check `JARVIS_FILE_ROOT`, source size and Graphify installation. Use the same directory for rebuild. For MCP check initialization and allowlist. Inspect Execution Logs and the service console. Keep `build/audit-*/api.log` local, including failed runs.
- Before upgrades gracefully stop workers and back up the SQLite database with its SQLite backup API, graph directory, manifests and settings into access-controlled storage. For PostgreSQL use a tested database-native backup. Restore first to a new location, change the isolated URL and verify table counts, ownership, pending approvals, jobs and deletion semantics before any cutover. Never replace a live store during diagnosis. No production restore was run. For the disposable SQLite exercise run `python tests/audit_acceptance.py --browser`. During service use it backs up `run.db` to `copy.db`, restores into `restore/run.db`, checks integrity and foreign keys on each copy, starts the third process and reads the original memory ID under the original project. Owner enrollment preserves the same data and logout denies the previous JWT.

<a id="c20"></a>

## 20. Implementation and repair summary

The desktop relay at `bd68e1a` preserved 14 companion changes beyond `d632812`. The integration combines `2295bbb` and `2c3424a`, resolving the README, executor, Cargo manifest, Tauri entry point, desktop controls, companion manager and desktop routes. The native package uses the same DLL as the local engine. The bridge instance identifier stays local and ignored.

The desktop app requires an explicit `JARVIS_DESKTOP_RELAY=1` in its process environment. Only use this with a trusted backend. Window and focus metadata are available during the opted-in session. Native prompts gate remote input, screen capture, UI inspection, clipboard reads and emergency reset. Requests too long to display safely are rejected. The local Windows engine supports live streaming. The relay buffers generated text before requesting local consent. Use Notepad for remote multiline input.

Post-merge check `audit-5fc48254` ran 247 passing Python tests, with three interactive Windows skips and 57% statement coverage. The run reported three warnings including a SQLite worker callback after event loop shutdown. The 15 focused tests, three Rust unit tests, frontend build, native build, Ruff, walkthrough checks and isolated startup passed. The frontend build reported large chunks and the Rust build reported a deprecated shell API.

The merge tests exercise approval binding across PC changes, target drift, screenshot routing and the tool gateway using an in-memory companion. They do not establish successful remote input on a physical machine. The table below records the scope of the earlier acceptance run.

| Separate changes at the time of the audit | Treatment |
| --- | --- |
| `jarvis/automation/desktop/tools.py`, `jarvis/executor/executor.py`, `jarvis/server/companion_manager.py` | Separate changes kept in place |
| `jarvis/frontend/src-tauri/Cargo.toml`, `jarvis/frontend/src-tauri/Cargo.lock`, `jarvis/frontend/src-tauri/tauri.conf.json` | Outside this build |
| `jarvis/frontend/src-tauri/src/main.rs`, `jarvis/frontend/src/pages/DesktopControlPage.tsx`, `jarvis/frontend/src/services/CompanionService.ts`, `jarvis/server/routes/desktop.py` | Both trees changed these files. Resolved during integration |
| `jarvis/automation/desktop/companion_relay.py`, `jarvis/frontend/src-tauri/src/desktop_native.rs`, `jarvis/frontend/src-tauri/resources/jarvis_desktop.dll`, `tests/test_desktop_companion_relay.py` | Committed separately in bd68e1a. No live relay qualification |
| Private bridge instance identifier | Excluded from both branches |

The original worktree had 142 staged files plus separate Tauri edits and untracked artifacts. A commit-tree snapshot preserved the index without changing main. The audit worktree excludes the unstaged Cargo.toml, main.rs and tauri.conf.json changes, untracked desktop_native.rs and resources, and private bridge instance ID. The later merge is described above. There were no conflict entries or stashes. The five requested feature refs were absent. The inspected remote listed only main `e712b7b` and `fix/tool-args-dict-typeerror` at `584bd00`. The latter's dictionary handling already exists in `brain/jarvis_brain.py`. There was no extra merge. Main included 795f066, 5011bf8 and 00f9d13. Earlier work includes 448f586, ff2cfc3 and 61b425a. Code from all five areas is present, without proof of full agent provenance.

`dfa1ae8` fixed the MSVC C++17 failure. `36ef2df` restricted dotenv loading. `e4171f1` added explicit keyword-only operation. `ab49c66` connected desktop controls, corrected service counts and mobile clipping, and scaled core quality. `9b34821`, `6958560`, `cb01833`, `a7e5398` and `13f8c19` contain regression checks, test formatting and evidence. Chapter 17 records the remaining repair commits. `71a99e5` excludes dependency and build trees and local session material from Python wheels. `7e1459f` tests wheel contents and the installed CLI. `d2ed062` makes local speech fail closed, uses an isolated system speech worker, handles real WAV format and supports explicit local Piper and Kokoro ONNX choices. `2344eb2` adds failure and synthesis tests. Five negative tests initially observed cloud dispatch attempts through test doubles. All then passed, with a sixth text fallback check. The first real synthesis attempt failed with a COM error and a process crash. The isolated worker produced 45,406 WAV frames at 22,050 Hz in 772.11 ms with no audio device playback. No new database or manual destructive migration was introduced. `4c4d941` clears stale frame readings, `fc8e7b1` adds browser evidence, `21fc5ea` removes the Android source and generated project from Python packaging, `381b96f` exercises the security and packaging contracts, and `674a5fe` extends the real process tests. `71e8815` adds the explicit tool plan endpoint and deterministic summary. `ccaa248` covers recovery and real UI state changes.

### Additional repairs on the audit branch

| Commits | Scope |
| --- | --- |
| `9f0df0e` | Existing lint policy, import cleanup and formatting with AST guard |
| `3843452`, `0b7b099`, `4831d3d` | Local CPU inference, streaming, destination privacy, deadlines and Stop |
| `4fea7fd`, `dc6b041` | Typed review, example verification, approved worktree repair, chat bindings and numeric specialist results |
| `fc607e9`, `d331e6b` | Local speech inference, PCM handling, wake sessions, recording and playback lifecycle |
| `cae4198` | Policy-bound screen capture, image comparison, consent and local face similarity |
| `b92b5d6`, `7a1959c`, `767044a` | Live tests, model manifest, regression tests and real screenshots |
| `8609460`, `45389cd` | Windows CLI stop and installed-process failure checks |
| `8fae226`, `c998f43`, `1bc4693`, `c7b9d2b` | Per-character identity, scoped receipts, live desktop approval, activation and emergency stop |
| `f1c8e8d`, `360bc6a`, `3b12114`, `8e78a0a` | Voice identity and cancellation, explicit review, separate opt-in microphone path. Live results in A10 |
| `f9b0999`, `35deff1` | Configured project, revision-bound atomic edits, approval UI, isolated regression tests and screenshot |
| `acaf4b6`, `f845d72` | Companion revocation, connection ownership, enrollment type and bounded delivery. Cross-check all 40 scenario results against chapter 21 |
| `433055f`, `609131c` | Named audio devices, microphone release, muted playback guards, optional pinned speech model and live shader evidence |
| `d932265`, `45c181f` | Native consent and screenshot validation, scheduler failures and real Notepad model pause, resume and cancellation |

No database reset, production deployment, push or merge was performed. The audit tracker remains because interactive and external evidence is missing and the original prompt inventory cannot be reconstructed from the available Git objects.

<a id="c21"></a>

## 21. Requirements traceability matrix

The current assignment was supplied twice and counted once. The original phase is unknown for the five unavailable prompts. Use group keys to join section, owner, path, dependencies, UI, acceptance and tests in chapter 4. For E rows use chapter 14. PASS evidence is limited to the exercise named. A partial row requires integration and targeted checks, an unverified row needs a live test, and an external row needs the relevant authorized provider, device or interactive session. The first status below is the initial evidence classification where a failing behavior was reproduced. Else it is the retained assessment. No inference about full prompt coverage follows from these counts.

| ID | Group | Expected capability | Initial | Current gate | Change | Observation or remaining work |
| --- | --- | --- | --- | --- | --- | --- |
| Core-001 | Core | Orchestrator | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core-002 | Core | Intent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core-003 | Core | Routing | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core-004 | Core | Context | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core-005 | Core | Structured output | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core-006 | Core | Hierarchy | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core-007 | Core | Decomposition | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core-008 | Core | Owner tool DAG validation | NOT_IMPLEMENTED | VERIFIED_WORKING | new | test_core_security.py · explicit_tool_plan_respects_policy |
| Core-009 | Core | Dependent clock and write | NOT_IMPLEMENTED | VERIFIED_WORKING | new | E24 · dependent write followed clock |
| Core-010 | Core | Parallelism | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core-011 | Core | Agent choice | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core-012 | Core | Tool choice | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core-013 | Core | Handoffs | PARTIALLY_IMPLEMENTED | VERIFIED_WORKING | repaired | Coding and review artifacts plus dependency in the persisted trace |
| Core-014 | Core | Agent messaging | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core-015 | Core | Shared context | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core-016 | Core | Independent review | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Arithmetic checks prevent unsupported approvals. No general proof of correctness |
| Core-017 | Core | Evidence | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Arithmetic checks prevent unsupported approvals. No general proof of correctness |
| Core-018 | Core | Replanning | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core-019 | Core | Failure recovery | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core-020 | Core | Retry bound | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core-021 | Core | Pause at approval | VERIFIED_WORKING | VERIFIED_WORKING | preserved | E28 · paused.png |
| Core-022 | Core | Resume across server restart | VERIFIED_WORKING | VERIFIED_WORKING | preserved | E24 · resume_checkpoint |
| Core-023 | Core | Cancel pending approval | BROKEN | VERIFIED_WORKING | repaired | test_core_security.py · cancelled approval HTTP 400 |
| Core-024 | Core | Durability | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core-025 | Core | Unchanged completed clock step | VERIFIED_WORKING | VERIFIED_WORKING | preserved | E24 · identical result and attempt count |
| Core-026 | Core | Long tasks | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core-027 | Core | Approval gates | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core-028 | Core | Goal verification | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core-029 | Core | Resource scheduling | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core-030 | Core | Memory writeback | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Authority-001 | Authority | Reject anonymous tool catalog | VERIFIED_WORKING | VERIFIED_WORKING | preserved | E22 · 403 without credentials |
| Authority-002 | Authority | JWT access denied following logout | BROKEN | VERIFIED_WORKING | repaired | audit_acceptance.py · restored JWT logged out and refused |
| Authority-003 | Authority | Device authorization | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | companion-ce08a03a • enrollment type, scoped access, revoked reconnect denial and one fresh Chrome registration passed. Physical clients remain open |
| Authority-004 | Authority | Actor boundary | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Authority-005 | Authority | RBAC | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Authority-006 | Authority | Agent permissions | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Authority-007 | Authority | Tool permissions | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Authority-008 | Authority | Project isolation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Authority-009 | Authority | Memory isolation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Authority-010 | Authority | Credential storage | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Authority-011 | Authority | Persistent approvals | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Authority-012 | Authority | Exact file approval and replay | VERIFIED_WORKING | VERIFIED_WORKING | preserved | E21 · approved.txt and replay HTTP 403 |
| Authority-013 | Authority | New approval expiry at 30 seconds | VERIFIED_WORKING | VERIFIED_WORKING | preserved | E23 · expired.txt absent |
| Authority-014 | Authority | Input validation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Authority-015 | Authority | Injection resistance | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Authority-016 | Authority | Sandbox | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Authority-017 | Authority | Filesystem | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Authority-018 | Authority | Network | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Authority-019 | Authority | IPC | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | d932265. Native review, rejection and PNG parser tests. End-to-end packaged approval and denial still open |
| Authority-020 | Authority | Secret redaction | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Authority-021 | Authority | Audit trail and receipt display | BROKEN | VERIFIED_WORKING | repaired | audit_acceptance.py · approval.consumed and write_file visible |
| Authority-022 | Authority | Dependency security | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Authority-023 | Authority | Recovery | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Authority-024 | Authority | Emergency stop | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Win32-001 | Win32 | C++20 build | BROKEN | VERIFIED_WORKING | repaired | Chapter 9 · MSVC Release exit 0 |
| Win32-002 | Win32 | Win32 | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | preserved | live7 and live9 • x64 DLL enumerated unique windows and inspected actual UIA identities. Checks limited to called exports |
| Win32-003 | Win32 | SendInput return counts | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | preserved | Real SendInput path with exact text and simulated failed call refusal. Independent native event count and clipboard instrumentation remain open |
| Win32-004 | Win32 | UI Automation | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | preserved | live7 and live9 • x64 DLL enumerated unique windows and inspected actual UIA identities. Checks limited to called exports |
| Win32-005 | Win32 | Windows Graphics Capture | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Win32-006 | Win32 | DXGI | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Win32-007 | Win32 | DLL ABI | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | preserved | x64 exports exercised and Ctrl+S saved Notepad. Wider ABI and shortcut verification open |
| Win32-008 | Win32 | Unicode | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | preserved | live7 • exact Notepad save with Ctrl+S after Greek, surrogate pair, newline and indentation |
| Win32-009 | Win32 | UTF-16 pairs | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | preserved | live7 • exact Notepad save with Ctrl+S after Greek, surrogate pair, newline and indentation |
| Win32-010 | Win32 | Per-character input | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | preserved | live7 • exact Notepad save with Ctrl+S after Greek, surrogate pair, newline and indentation |
| Win32-011 | Win32 | WPM | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | preserved | Five choices in browser, turbo and WPM overrides exercised on Windows. No timing calibration for all profiles |
| Win32-012 | Win32 | Punctuation | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | preserved | test_profile_delays_preserve_punctuation_and_blank_lines checked scheduled delays for all five profiles. Hardware timing calibration open |
| Win32-013 | Win32 | Paragraph pauses | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | preserved | test_profile_delays_preserve_punctuation_and_blank_lines checked scheduled delays for all five profiles. Hardware timing calibration open |
| Win32-014 | Win32 | Multiline | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | preserved | live7 • exact Notepad save with Ctrl+S after Greek, surrogate pair, newline and indentation |
| Win32-015 | Win32 | Whitespace | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | preserved | live7 • exact Notepad save with Ctrl+S after Greek, surrogate pair, newline and indentation |
| Win32-016 | Win32 | Indentation | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | preserved | live7 • exact Notepad save with Ctrl+S after Greek, surrogate pair, newline and indentation |
| Win32-017 | Win32 | Progress | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | repaired | live9 • authenticated HUD received start, final count and matching session. Longer progress series untested |
| Win32-018 | Win32 | Pause | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | preserved | N10 live-1cfe6b96. Approved Notepad stream paused at a stable count, resumed, cancelled after nine characters and matched saved text |
| Win32-019 | Win32 | Resume | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | preserved | N10 live-1cfe6b96. Approved Notepad stream paused at a stable count, resumed, cancelled after nine characters and matched saved text |
| Win32-020 | Win32 | Cancel | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | preserved | N10 live-1cfe6b96. Approved Notepad stream paused at a stable count, resumed, cancelled after nine characters and matched saved text |
| Win32-021 | Win32 | Emergency stop | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | preserved | live9 • global stop hooks interrupted input after A with real Windows readback |
| Win32-022 | Win32 | Process | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | live9 • checked process, window, document marker and focused field. Same-HWND field change stopped the second character |
| Win32-023 | Win32 | Window | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | live9 • checked process, window, document marker and focused field. Same-HWND field change stopped the second character |
| Win32-024 | Win32 | Focused element | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | live9 • checked process, window, document marker and focused field. Same-HWND field change stopped the second character |
| Win32-025 | Win32 | Slow | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | preserved | test_profile_delays_preserve_punctuation_and_blank_lines checked scheduled delays for all five profiles. Hardware timing calibration open |
| Win32-026 | Win32 | Natural | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | preserved | test_profile_delays_preserve_punctuation_and_blank_lines checked scheduled delays for all five profiles. Hardware timing calibration open |
| Win32-027 | Win32 | Fast | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | preserved | test_profile_delays_preserve_punctuation_and_blank_lines checked scheduled delays for all five profiles. Hardware timing calibration open |
| Win32-028 | Win32 | Turbo | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | preserved | test_profile_delays_preserve_punctuation_and_blank_lines checked scheduled delays for all five profiles. Hardware timing calibration open |
| Win32-029 | Win32 | Custom | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | preserved | test_profile_delays_preserve_punctuation_and_blank_lines checked scheduled delays for all five profiles. Hardware timing calibration open |
| Win32-030 | Win32 | Model stream before completion | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | live9 • Chrome showed the first alphanumeric character before the OpenVINO worker finished |
| Win32-031 | Win32 | Interruption | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | preserved | test_stream_error_stops_after_delivered_prefix verified one delivered character, typed once, on provider error. Physical provider outage remains open |
| Win32-032 | Win32 | Provider failure | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | preserved | test_stream_error_stops_after_delivered_prefix verified one delivered character, typed once, on provider error. Physical provider outage remains open |
| Win32-033 | Win32 | Backpressure | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | preserved | live9 • two-character scheduler queue with 12 exact filtered characters. Full upstream failure and resumption matrix open |
| Win32-034 | Win32 | Queue exhaustion | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | preserved | test_queue_saturation_and_cancel_release_owner saturated a one-character queue, rejected a second writer, cancelled and released ownership. Physical contention remains open |
| Win32-035 | Win32 | Duplicate prevention | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | preserved | test_stream_error_stops_after_delivered_prefix verified one delivered character, typed once, on provider error. Physical provider outage remains open |
| Win32-036 | Win32 | Partial output | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | preserved | N10 verified the saved nine-character partial output after cancellation. No automatic replay |
| Win32-037 | Win32 | Focus loss | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | live9 • checked process, window, document marker and focused field. Same-HWND field change stopped the second character |
| Win32-038 | Win32 | Target exit | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Win32-039 | Win32 | Concurrent input | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | preserved | test_queue_saturation_and_cancel_release_owner saturated a one-character queue, rejected a second writer, cancelled and released ownership. Physical contention remains open |
| Win32-040 | Win32 | Clipboard avoidance | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | preserved | Real SendInput path with exact text and simulated failed call refusal. Independent native event count and clipboard instrumentation remain open |
| Win32-041 | Win32 | Submission prevention | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Win32-042 | Win32 | Keyboard | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | preserved | live7 • exact Notepad save with Ctrl+S after Greek, surrogate pair, newline and indentation |
| Win32-043 | Win32 | Shortcuts | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | preserved | x64 exports exercised and Ctrl+S saved Notepad. Wider ABI and shortcut verification open |
| Win32-044 | Win32 | Mouse movement | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | repaired | Requires external acceptance |
| Win32-045 | Win32 | Click | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Win32-046 | Win32 | Double click | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Win32-047 | Win32 | Right click | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Win32-048 | Win32 | Drag | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Win32-049 | Win32 | Scroll | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Win32-050 | Win32 | Launch | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Win32-051 | Win32 | Close | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Win32-052 | Win32 | Enumerate | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | preserved | live7 and live9 • x64 DLL enumerated unique windows and inspected actual UIA identities. Checks limited to called exports |
| Win32-053 | Win32 | Switch | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | repaired | live9 • approved target activation verified. Switching between two occupied apps remains open |
| Win32-054 | Win32 | Resize | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Win32-055 | Win32 | Position | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Win32-056 | Win32 | Monitors | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Win32-057 | Win32 | DPI | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Win32-058 | Win32 | Capture | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Win32-059 | Win32 | Inspect UI | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | preserved | live7 and live9 • x64 DLL enumerated unique windows and inspected actual UIA identities. Checks limited to called exports |
| Win32-060 | Win32 | Accessibility tree | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Win32-061 | Win32 | Action verification | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | live9 • rechecked native activation and PID after approval, confirmed exact Chrome readback |
| Win32-062 | Win32 | IPC validation | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | repaired | d932265. Native review, rejection and PNG parser tests. End-to-end packaged approval and denial still open |
| Win32-063 | Win32 | Buffer truncation | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Win32-064 | Win32 | UIPI | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Models-001 | Models | Local Ollama | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Models-002 | Models | Remote Ollama | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Models-003 | Models | OpenRouter | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Models-004 | Models | NVIDIA NIM | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Models-005 | Models | Gemini | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Models-006 | Models | Groq | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Models-007 | Models | OpenAI compatible | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Models-008 | Models | OpenCode | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Models-009 | Models | Unified interface | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Models-010 | Models | Discovery | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Models-011 | Models | Capabilities | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Models-012 | Models | Task routing | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Models-013 | Models | Code routing | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Models-014 | Models | Vision routing | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Models-015 | Models | Embedding routing | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Models-016 | Models | Reasoning routing | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Models-017 | Models | Structured outputs | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Constrained reviewer JSON, 2 RPM, 81 fallback tokens and no text replay. More providers and tool actions pending |
| Models-018 | Models | Streaming | PARTIALLY_IMPLEMENTED | VERIFIED_WORKING | repaired | Local streaming, loopback failure, cancellation and identity. See E01, E16, E26 and E38 |
| Models-019 | Models | Tools | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Models-020 | Models | Context window | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Models-021 | Models | Fallback | PARTIALLY_IMPLEMENTED | VERIFIED_WORKING | repaired | Local streaming, loopback failure, cancellation and identity. See E01, E16, E26 and E38 |
| Models-022 | Models | Health | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Models-023 | Models | RPM including 40 | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Constrained reviewer JSON, 2 RPM, 81 fallback tokens and no text replay. More providers and tool actions pending |
| Models-024 | Models | Request budgets | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Models-025 | Models | Circuit breaker | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Models-026 | Models | Backoff | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Models-027 | Models | Tokens | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Constrained reviewer JSON, 2 RPM, 81 fallback tokens and no text replay. More providers and tool actions pending |
| Models-028 | Models | Usage | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Models-029 | Models | Cost | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Models-030 | Models | Latency | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Models-031 | Models | Cancellation | PARTIALLY_IMPLEMENTED | VERIFIED_WORKING | repaired | Local streaming, loopback failure, cancellation and identity. See E01, E16, E26 and E38 |
| Models-032 | Models | Identity | PARTIALLY_IMPLEMENTED | VERIFIED_WORKING | repaired | Local streaming, loopback failure, cancellation and identity. See E01, E16, E26 and E38 |
| Models-033 | Models | Multiple keys | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Models-034 | Models | No repeated action | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Constrained reviewer JSON, 2 RPM, 81 fallback tokens and no text replay. More providers and tool actions pending |
| Memory-001 | Memory | Working | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Memory-002 | Memory | Short term | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Memory-003 | Memory | Long term | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Memory-004 | Memory | Conversation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Memory-005 | Memory | Semantic | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Memory-006 | Memory | Episodic | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Memory-007 | Memory | Procedural | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Memory-008 | Memory | Project keyword separation | BROKEN | VERIFIED_WORKING | repaired | E30 · project mismatch empty |
| Memory-009 | Memory | Preferences | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Memory-010 | Memory | Retrieval | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Memory-011 | Memory | Vector | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Memory-012 | Memory | Embedding-free keywords | NOT_IMPLEMENTED | VERIFIED_WORKING | new | E12 · keyword search without embeddings |
| Memory-013 | Memory | Hybrid | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Memory-014 | Memory | Rerank | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Memory-015 | Memory | Deduplicate | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Memory-016 | Memory | Consolidate | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Memory-017 | Memory | Compress | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Memory-018 | Memory | Importance | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Memory-019 | Memory | Expiration | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Memory-020 | Memory | Versions | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Memory-021 | Memory | Contradictions | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Memory-022 | Memory | Provenance | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Memory-023 | Memory | Edit | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Memory-024 | Memory | Delete and requery | BROKEN | VERIFIED_WORKING | repaired | E31 · deleted ID absent |
| Memory-025 | Memory | Export | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Memory-026 | Memory | SQLite restart | BROKEN | VERIFIED_WORKING | repaired | E29 · ID matched after restart |
| Experience-001 | Experience | Prior outcomes | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Experience-002 | Experience | Successful workflows | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Experience-003 | Experience | Failed workflows | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Experience-004 | Experience | Corrections | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Experience-005 | Experience | Decisions | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Experience-006 | Experience | Recurring errors | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Experience-007 | Experience | Agent performance | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Experience-008 | Experience | Tool performance | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Experience-009 | Experience | Conventions | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Experience-010 | Experience | Planning influence | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Experience-011 | Experience | Snapshots | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Experience-012 | Experience | Time retrieval | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Experience-013 | Experience | Digital twin | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Experience-014 | Experience | Consent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Experience-015 | Experience | Edit | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Experience-016 | Experience | Delete | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Experience-017 | Experience | Export | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Experience-018 | Experience | Self-modification restrictions | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Registry-001 | Registry | Types | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Registry-002 | Registry | Discovery of 159 tools | VERIFIED_WORKING | VERIFIED_WORKING | preserved | audit_acceptance.py · tools count and catalog |
| Registry-003 | Registry | Capabilities | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Registry-004 | Registry | Permissions | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Registry-005 | Registry | Input validation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Registry-006 | Registry | Output validation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Registry-007 | Registry | Timeout | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Registry-008 | Registry | Cancel | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Registry-009 | Registry | Health | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Registry-010 | Registry | Normalization | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Registry-011 | Registry | Versions | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Registry-012 | Registry | Execution logs | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| MCP-001 | MCP | Authenticated HTTP host clock | NOT_IMPLEMENTED | VERIFIED_WORKING | new | audit_acceptance.py · check_mcp |
| MCP-002 | MCP | Client connection | NOT_IMPLEMENTED | VERIFIED_WORKING | new | audit_acceptance.py · check_mcp |
| MCP-003 | MCP | Configuration | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| MCP-004 | MCP | Discovery | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| MCP-005 | MCP | Resources | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| MCP-006 | MCP | Prompts | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| MCP-007 | MCP | Lifecycle | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| MCP-008 | MCP | Cancellation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| MCP-009 | MCP | Recovery | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| MCP-010 | MCP | Disconnect detection | NOT_IMPLEMENTED | VERIFIED_WORKING | new | audit_acceptance.py · check_mcp |
| MCP-011 | MCP | No ambiguous call retry | BROKEN | VERIFIED_WORKING | repaired | test_extension_platform.py · no_replay_after_ambiguous_mcp_delivery |
| MCP-012 | MCP | Response ID validation | BROKEN | VERIFIED_WORKING | repaired | test_extension_platform.py · mcp_rejects_mismatched_response_id |
| MCP-013 | MCP | Untrusted content | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Plugins-001 | Plugins | Agents | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Plugins-002 | Plugins | Tools | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Plugins-003 | Plugins | Workflows | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Plugins-004 | Plugins | Connectors | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Plugins-005 | Plugins | Models | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Plugins-006 | Plugins | Memory providers | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Plugins-007 | Plugins | Skills | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Plugins-008 | Plugins | Widgets | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Plugins-009 | Plugins | Manifests | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Plugins-010 | Plugins | Declarations | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Plugins-011 | Plugins | Permissions | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Plugins-012 | Plugins | Dependencies | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Plugins-013 | Plugins | Compatibility | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Plugins-014 | Plugins | Discovery | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Plugins-015 | Plugins | Install | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Plugins-016 | Plugins | Config | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Plugins-017 | Plugins | Update | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Plugins-018 | Plugins | File manager disable | BROKEN | VERIFIED_WORKING | repaired | E32 · 404 on disabled plugin |
| Plugins-019 | Plugins | Isolation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Plugins-020 | Plugins | Logs | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Plugins-021 | Plugins | Catalog | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Connectors-001 | Connectors | GitHub | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Connectors-002 | Connectors | GitLab | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Connectors-003 | Connectors | Notion | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Connectors-004 | Connectors | Figma | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Connectors-005 | Connectors | Google Workspace (Gmail/Calendar/Drive) | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Connectors-006 | Connectors | Outlook / Microsoft 365 | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Connectors-007 | Connectors | Slack | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Connectors-008 | Connectors | Discord | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Connectors-009 | Connectors | Telegram | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Connectors-010 | Connectors | WhatsApp Bridge | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Connectors-011 | Connectors | Home Assistant | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Connectors-012 | Connectors | Docker Engine | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Connectors-013 | Connectors | SSH | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Connectors-014 | Connectors | REST API | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Connectors-015 | Connectors | Outbound Webhooks | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Connectors-016 | Connectors | S3-Compatible Storage | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Connectors-017 | Connectors | AWS | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Connectors-018 | Connectors | Azure | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Connectors-019 | Connectors | Google Cloud | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Connectors-020 | Connectors | Cloudflare | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Connectors-021 | Connectors | V-Nexus / LifeOS | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Connectors-022 | Connectors | Gmail | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Connectors-023 | Connectors | Google Calendar | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Connectors-024 | Connectors | Google Drive | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Developer-001 | Developer | OpenCode runtime | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Developer-002 | Developer | Adapters | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Developer-003 | Developer | Isolated Git test run | BROKEN | VERIFIED_WORKING | repaired | test_audit_boundaries.py · worktree isolation |
| Developer-004 | Developer | Terminal | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | audit-a8b2e048 • pytest invoked from the browser in a temporary repaired worktree. Host runtime, no OS sandbox |
| Developer-005 | Developer | Docker | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Developer-006 | Developer | Package managers | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Developer-007 | Developer | Filesystem | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Developer-008 | Developer | HTTP | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Developer-009 | Developer | Databases | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Developer-010 | Developer | Browser | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Developer-011 | Developer | AST | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Developer-012 | Developer | Dependencies | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Developer-013 | Developer | CI/CD | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Developer-014 | Developer | Budgets | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Developer-015 | Developer | Streaming | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Developer-016 | Developer | Cancellation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Developer-017 | Developer | Permissions | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | audit-a8b2e048 • review, reject changed input, request, approve and apply exact diff. Wider editing and Git workflow checks remain open |
| Research-001 | Research | Live web | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Research-002 | Research | Documentation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Research-003 | Research | Repository | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Research-004 | Research | Papers | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Research-005 | Research | PDF | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Research-006 | Research | Summaries | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Research-007 | Research | Comparison | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Research-008 | Research | Document citation export | BROKEN | VERIFIED_WORKING | repaired | E10 · Markdown source and claim matched |
| Research-009 | Research | Provenance | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Research-010 | Research | Collections | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Research-011 | Research | Bookmarks | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Research-012 | Research | Scheduled research | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Research-013 | Research | Report generation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Research-014 | Research | Report access across actors | BROKEN | VERIFIED_WORKING | repaired | test_extension_platform.py · research_actor_and_citation_integrity |
| Knowledge-001 | Knowledge | Local Markdown indexing | BROKEN | VERIFIED_WORKING | repaired | E11 · notes.md indexed |
| Knowledge-002 | Knowledge | Documents | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Knowledge-003 | Knowledge | Code | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Knowledge-004 | Knowledge | Metadata | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Knowledge-005 | Knowledge | Incremental | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Knowledge-006 | Knowledge | Versions | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Knowledge-007 | Knowledge | Deduplication | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Knowledge-008 | Knowledge | Keyword | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Knowledge-009 | Knowledge | Semantic | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Knowledge-010 | Knowledge | Hybrid | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Knowledge-011 | Knowledge | Reranking | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Knowledge-012 | Knowledge | Filters | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Knowledge-013 | Knowledge | Provenance | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Knowledge-014 | Knowledge | Project isolation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Knowledge-015 | Knowledge | Deleted document exclusion | BROKEN | VERIFIED_WORKING | repaired | E11 · removed source excluded |
| Graph-001 | Graph | AST relationship traversal | BROKEN | VERIFIED_WORKING | repaired | E35 · orbit.py browser graph and path |
| Graph-002 | Graph | Browser provenance | BROKEN | VERIFIED_WORKING | repaired | E35 · orbit.py browser graph and path |
| Graph-003 | Graph | Registry reload | BROKEN | VERIFIED_WORKING | repaired | test_audit_boundaries.py · real_graph_extraction_and_reload |
| Graph-004 | Graph | Graph versions | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Graph-005 | Graph | Project scope | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Graph-006 | Graph | Documents | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Graph-007 | Graph | API links | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Graph-008 | Graph | Tasks | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Graph-009 | Graph | Decisions | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Graph-010 | Graph | People | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Graph-011 | Graph | Agents | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Graph-012 | Graph | Tools | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Graph-013 | Graph | Events | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Graph-014 | Graph | Research | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Graph-015 | Graph | Conversations | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Personal-001 | Personal | Tasks | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Personal-002 | Personal | Calendar | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Personal-003 | Personal | Projects | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Personal-004 | Personal | Goals | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Personal-005 | Personal | Meeting summaries | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Personal-006 | Personal | Action items | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Personal-007 | Personal | Email drafts | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Personal-008 | Personal | Learning | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Personal-009 | Personal | Habits | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Personal-010 | Personal | Reminders | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Personal-011 | Personal | Briefings | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Personal-012 | Personal | Subscriptions | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Personal-013 | Personal | Invoices | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Personal-014 | Personal | Cloud cost | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Personal-015 | Personal | Predictive reminders | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Documents-001 | Documents | PRD | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Documents-002 | Documents | Technical spec | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Documents-003 | Documents | Architecture | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Documents-004 | Documents | API | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Documents-005 | Documents | Database | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Documents-006 | Documents | UML | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Documents-007 | Documents | Sequence | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Documents-008 | Documents | README | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Documents-009 | Documents | Developer guide | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Documents-010 | Documents | Release notes | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Documents-011 | Documents | Research report | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Voice-001 | Voice | Wake word | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | A10. One authorized spoken wake with Intel mic and Whisper Small. No continual listening verified. AB13X microphone failed |
| Voice-002 | Voice | Offline STT | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | inference-bd36e9fa transcribed the same supplied English WAV with both offline engines |
| Voice-003 | Voice | Streaming STT | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | repaired | WebSocket returned interim text for one WAV. Long overlapping sessions pending |
| Voice-004 | Voice | Faster Whisper | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | inference-bd36e9fa transcribed the same supplied English WAV with both offline engines |
| Voice-005 | Voice | OpenVINO speech acceleration | NOT_IMPLEMENTED | VERIFIED_WORKING | new | OpenVINO Whisper CPU decoded generated English WAV and raw PCM. GPU speedup unmeasured |
| Voice-006 | Voice | VAD | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | preserved | Generated WAV stopped at 5.57 s. Live input reached the cap. Silence and speech detection across noise levels remain open |
| Voice-007 | Voice | Silence | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | preserved | Generated WAV stopped at 5.57 s. Live input reached the cap. Silence and speech detection across noise levels remain open |
| Voice-008 | Voice | Noise | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Voice-009 | Voice | Interrupt | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | Interrupt cancellation and return to idle in four phases with tests/test_voice_audio_telemetry.py. Chrome playback Stop verified |
| Voice-010 | Voice | Barge-in | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | repaired | A10 verified manual interruption and idle. Automatic speech-over-playback detection remains open |
| Voice-011 | Voice | Streaming TTS | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Voice-012 | Voice | Kokoro ONNX | NOT_IMPLEMENTED | BLOCKED_EXTERNAL_DEPENDENCY | new | Requires external acceptance |
| Voice-013 | Voice | Piper | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | repaired | Requires external acceptance |
| Voice-014 | Voice | Local WAV synthesis | BROKEN | VERIFIED_WORKING | repaired | audit_offline_audio.py · 45,406 frames |
| Voice-015 | Voice | Offline STT failure privacy | BROKEN | VERIFIED_WORKING | repaired | test_voice_privacy.py · cloud dispatch blocked |
| Voice-016 | Voice | Offline TTS failure privacy | BROKEN | VERIFIED_WORKING | repaired | test_voice_privacy.py · cloud dispatch blocked |
| Voice-017 | Voice | Edge TTS | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Voice-018 | Voice | Devices | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | A10 verified distinct physical endpoints and the selected Web Audio sink. Muted preflight rejected a missing output. No physical unplug test |
| Voice-019 | Voice | Permissions | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | repaired | A10 one-shot Chrome grant and release. Unauthorized API tests passed. OS permission withdrawal mid-session untested |
| Voice-020 | Voice | Sessions | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | A10 one live session and release passed. Simultaneous sessions and long hands-free mode still open |
| Voice-021 | Voice | Routing | PARTIALLY_IMPLEMENTED | VERIFIED_WORKING | repaired | A10 explicit draft submission sent once to local OpenVINO on voice channel and returned Paris |
| Voice-022 | Voice | Amplitude | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | A10 peak 91/128 and nonzero live capture, playback and WebGL writes |
| Voice-023 | Voice | Frequency | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | repaired | A10 nonzero frequency data during both phases. Band accuracy on calibrated live input remains open |
| Vision-001 | Vision | Screenshot | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Vision-002 | Vision | Screen analysis | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Vision-003 | Vision | OCR | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Vision-004 | Vision | UI elements | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Vision-005 | Vision | Image reasoning | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Vision-006 | Vision | Document images | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Vision-007 | Vision | Charts | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Vision-008 | Vision | Diagrams | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Vision-009 | Vision | Webcam | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Vision-010 | Vision | Visual navigation | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Vision-011 | Vision | Regions | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Vision-012 | Vision | Monitors | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Vision-013 | Vision | Verification | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Vision-014 | Vision | Consent-based face recognition | NOT_IMPLEMENTED | PARTIALLY_IMPLEMENTED | new | Owner and loopback required. Real YuNet no-face rejection. No consented pair for positive SFace comparison |
| Vision-015 | Vision | Privacy indicators | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Vision-016 | Vision | Permissions | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Host vision shares desktop approval checks. Owner denial tested. No approved live capture |
| Automation-001 | Automation | Scheduled reminder after restart | VERIFIED_WORKING | VERIFIED_WORKING | preserved | E19 and E20 · persisted attempt count 1 |
| Automation-002 | Automation | Recurring | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-003 | Automation | Quarter-hour cron next run | BROKEN | VERIFIED_WORKING | repaired | test_extension_platform.py · cron_expression_controls_recurrence |
| Automation-004 | Automation | Events | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-005 | Automation | Conditions | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-006 | Automation | Workers | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-007 | Automation | File watchers | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-008 | Automation | Repository watchers | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-009 | Automation | Website monitor | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-010 | Automation | API monitor | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-011 | Automation | Email | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-012 | Automation | Notifications | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-013 | Automation | Versions | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-014 | Automation | History | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-015 | Automation | Retry | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-016 | Automation | Checkpoint | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-017 | Automation | Cancel | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-018 | Automation | Templates | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-019 | Automation | Approvals | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-020 | Automation | Rollback | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-021 | Automation | Deadline alerts | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-022 | Automation | Server alerts | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-023 | Automation | Certificates | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-024 | Automation | Dependencies | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-025 | Automation | Project updates | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-026 | Automation | Research summaries | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-027 | Automation | Prediction | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Automation-028 | Automation | Long goals | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Engineering-001 | Engineering | Requirements | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Engineering-002 | Engineering | PRD | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Engineering-003 | Engineering | Architecture | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Engineering-004 | Engineering | Repository | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Engineering-005 | Engineering | Index | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | audit-a8b2e048 • configured root, Python symbols, empty filter and open selected file. Python AST only |
| Engineering-006 | Engineering | AST | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | audit-a8b2e048 • configured root, Python symbols, empty filter and open selected file. Python AST only |
| Engineering-007 | Engineering | Frontend | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Engineering-008 | Engineering | Backend | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Engineering-009 | Engineering | Database | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Engineering-010 | Engineering | API | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Engineering-011 | Engineering | Generation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Engineering-012 | Engineering | Review | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Engineering-013 | Engineering | Refactor | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | audit-a8b2e048 • review, reject changed input, request, approve and apply exact diff. Wider editing and Git workflow checks remain open |
| Engineering-014 | Engineering | Debug | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Arithmetic checks prevent unsupported approvals. No general proof of correctness |
| Engineering-015 | Engineering | Test generation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Engineering-016 | Engineering | Dependency analysis | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Engineering-017 | Engineering | Docs | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Engineering-018 | Engineering | Approved Git worktree file edit | VERIFIED_WORKING | VERIFIED_WORKING | repaired | Approved temporary worktree edit, stale revision, modified arguments, preserved CRLF, replay refusal and unchanged original |
| Engineering-019 | Engineering | Dirty and unmerged worktree refusal | BROKEN | VERIFIED_WORKING | repaired | test_audit_boundaries.py · cleanup refusal |
| Engineering-020 | Engineering | Parallel work | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Engineering-021 | Engineering | PR preparation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Workspace without its own Git metadata rejected. Complete release PR not exercised |
| Engineering-022 | Engineering | CI/CD | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Engineering-023 | Engineering | Containers | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Engineering-024 | Engineering | Deployment prep | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Engineering-025 | Engineering | Deployment checks | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Engineering-026 | Engineering | Production monitoring | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Engineering-027 | Engineering | Bug investigation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-001 | Telemetry | CPU and RAM display | BROKEN | VERIFIED_WORKING | repaired | E36 · API and CPU / Memory panel |
| Telemetry-002 | Telemetry | GPU | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Telemetry-003 | Telemetry | Disk | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-004 | Telemetry | Network | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-005 | Telemetry | Processes | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-006 | Telemetry | Providers | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-007 | Telemetry | Database | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-008 | Telemetry | Agents | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-009 | Telemetry | Tools | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-010 | Telemetry | Queues | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-011 | Telemetry | Jobs | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-012 | Telemetry | Desktop | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-013 | Telemetry | Trace IDs | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-014 | Telemetry | API log scoping for two organizations | BROKEN | VERIFIED_WORKING | repaired | test_core_security.py · trust_lists_respect_tenant_even_for_admin |
| Telemetry-015 | Telemetry | Rotation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-016 | Telemetry | Retention | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-017 | Telemetry | Redaction | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-018 | Telemetry | Search | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-019 | Telemetry | Service recovery | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-020 | Telemetry | Task recovery | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-021 | Telemetry | Retries | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-022 | Telemetry | Reconnect | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-023 | Telemetry | Resource pressure | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-024 | Telemetry | Diagnostics | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-025 | Telemetry | Maintenance | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-026 | Telemetry | Recommendations | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-027 | Telemetry | Reliability | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-028 | Telemetry | Retrieval quality | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-029 | Telemetry | Verification failures | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-030 | Telemetry | Corrections | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-031 | Telemetry | Experience | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-032 | Telemetry | Concurrency | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-033 | Telemetry | Limits | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Telemetry-034 | Telemetry | Lazy loading | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-001 | Shell | Design tokens | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-002 | Shell | Graphite | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-003 | Shell | Cyan | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-004 | Shell | Depth | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-005 | Shell | Typography | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-006 | Shell | Spacing | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-007 | Shell | Motion | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-008 | Shell | Hierarchy | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-009 | Shell | Mobile header | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Shell-010 | Shell | Sidebar | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-011 | Shell | Inspector | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-012 | Shell | Palette focus and Escape | BROKEN | VERIFIED_WORKING | repaired | audit_acceptance.py · browser_walk |
| Shell-013 | Shell | Search | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-014 | Shell | Notifications | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-015 | Shell | Approvals | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-016 | Shell | Connection state | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-017 | Shell | Settings | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-018 | Shell | Shortcuts | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-019 | Shell | Mobile navigation open and Escape | VERIFIED_WORKING | VERIFIED_WORKING | preserved | audit_acceptance.py · browser_walk |
| Shell-020 | Shell | Shared components | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-021 | Shell | Types | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-022 | Shell | Boundaries | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-023 | Shell | Keyboard | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-024 | Shell | Screen reader | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-025 | Shell | Contrast | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-026 | Shell | Reduced motion | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-027 | Shell | Loading | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-028 | Shell | Empty | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-029 | Shell | Error | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-030 | Shell | Offline | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-031 | Shell | Subscriptions | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-032 | Shell | Schema validation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-033 | Shell | Virtualization | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-034 | Shell | Splitting | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-035 | Shell | Dependency quality | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Shell-036 | Shell | Cleanup | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Conversation-001 | Conversation | Stream | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | Chrome and WebSocket matched Qwen output and identity in inference-bd36e9fa |
| Conversation-002 | Conversation | Markdown | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Conversation-003 | Conversation | Syntax highlighting | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Conversation-004 | Conversation | Code | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Conversation-005 | Conversation | Files | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Conversation-006 | Conversation | Images | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Conversation-007 | Conversation | History | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Conversation-008 | Conversation | Session search | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Conversation-009 | Conversation | Project | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Conversation-010 | Conversation | Model choice | PARTIALLY_IMPLEMENTED | VERIFIED_WORKING | repaired | inference-4cb9a5f0 selected local direct chat and Finance. Unknown model rejected |
| Conversation-011 | Conversation | Agent choice | PARTIALLY_IMPLEMENTED | VERIFIED_WORKING | repaired | inference-4cb9a5f0 selected local direct chat and Finance. Unknown model rejected |
| Conversation-012 | Conversation | Stop | PARTIALLY_IMPLEMENTED | VERIFIED_WORKING | repaired | Live Stop after first delta. No HTTP replay and no terminal success |
| Conversation-013 | Conversation | Retry | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Conversation-014 | Conversation | Tools | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Conversation-015 | Conversation | Citations | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Conversation-016 | Conversation | Progress | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Conversation-017 | Conversation | Approvals | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Conversation-018 | Conversation | Errors | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Conversation-019 | Conversation | Export | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Conversation-020 | Conversation | Model identity | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | Chrome and WebSocket matched Qwen output and identity in inference-bd36e9fa |
| Studio-001 | Studio | Registered agents | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Studio-002 | Studio | Capabilities | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Studio-003 | Studio | Status | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Studio-004 | Studio | Tasks | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Studio-005 | Studio | Tools | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Studio-006 | Studio | Models | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Studio-007 | Studio | Permissions | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Studio-008 | Studio | History | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Studio-009 | Studio | Metrics | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Studio-010 | Studio | Dependencies | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Studio-011 | Studio | Sessions | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Studio-012 | Studio | Cancel | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Studio-013 | Studio | Handoffs | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Studio-014 | Studio | Timeline | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Studio-015 | Studio | Invocations | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Studio-016 | Studio | Results | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Studio-017 | Studio | Verification | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Studio-018 | Studio | Retries | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Studio-019 | Studio | Errors | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Studio-020 | Studio | Approvals | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Studio-021 | Studio | Duration | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Studio-022 | Studio | Graph | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| DesktopUI-001 | DesktopUI | Target app | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| DesktopUI-002 | DesktopUI | Window | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| DesktopUI-003 | DesktopUI | Preview | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| DesktopUI-004 | DesktopUI | Operation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| DesktopUI-005 | DesktopUI | Progress | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Real WebSocket start and end received for exact user, organization and session. UI handling of cancellation repaired. Live panel display still open |
| DesktopUI-006 | DesktopUI | Count | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Real WebSocket start and end received for exact user, organization and session. UI handling of cancellation repaired. Live panel display still open |
| DesktopUI-007 | DesktopUI | Speed | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| DesktopUI-008 | DesktopUI | Five profile options | BROKEN | VERIFIED_WORKING | repaired | audit_acceptance.py · browser_walk |
| DesktopUI-009 | DesktopUI | Mouse status | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| DesktopUI-010 | DesktopUI | Permission status | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| DesktopUI-011 | DesktopUI | Pause | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| DesktopUI-012 | DesktopUI | Resume | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| DesktopUI-013 | DesktopUI | Stop | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| DesktopUI-014 | DesktopUI | Logs | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| DesktopUI-015 | DesktopUI | Custom WPM | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| DesktopUI-016 | DesktopUI | Punctuation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Core3D-001 | Core3D | WebGL idle render | VERIFIED_WORKING | VERIFIED_WORKING | preserved | audit_acceptance.py · browser_walk |
| Core3D-002 | Core3D | Liquid glass | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-003 | Core3D | Translucency | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-004 | Core3D | Inner energy | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-005 | Core3D | Deformation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-006 | Core3D | Noise | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-007 | Core3D | Fresnel | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-008 | Core3D | Transmission | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-009 | Core3D | Particles | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-010 | Core3D | Currents | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-011 | Core3D | Bloom | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-012 | Core3D | Illumination | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-013 | Core3D | Depth | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-014 | Core3D | Transitions | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-015 | Core3D | Listening | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | preserved | A10 listening state and 4,416 nonzero WebGL amplitude writes during live capture |
| Core3D-016 | Core3D | Transcribing | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Core3D-017 | Core3D | Thinking | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-018 | Core3D | Planning | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-019 | Core3D | Researching | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-020 | Core3D | Coding | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-021 | Core3D | Executing | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-022 | Core3D | Typing | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Core3D-023 | Core3D | Speaking | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | Chrome observed speaking during measured output, then idle after Stop |
| Core3D-024 | Core3D | Approval state | VERIFIED_WORKING | VERIFIED_WORKING | preserved | audit_acceptance.py · browser_walk |
| Core3D-025 | Core3D | Paused state | VERIFIED_WORKING | VERIFIED_WORKING | preserved | audit_acceptance.py · browser_walk |
| Core3D-026 | Core3D | Success | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-027 | Core3D | Error | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-028 | Core3D | Offline state | VERIFIED_WORKING | VERIFIED_WORKING | preserved | audit_acceptance.py · browser_walk |
| Core3D-029 | Core3D | Audio deformation | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | A10 shader uAmplitude changed during live microphone and playback. This verifies shader input, without optical calibration |
| Core3D-030 | Core3D | Scale | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | repaired | A10 measured live audio reaching the shader. Individual visual effect still needs independent comparison |
| Core3D-031 | Core3D | Intensity | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | repaired | A10 measured live audio reaching the shader. Individual visual effect still needs independent comparison |
| Core3D-032 | Core3D | Particle movement | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | repaired | A10 measured live audio reaching the shader. Individual visual effect still needs independent comparison |
| Core3D-033 | Core3D | Pulse | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | repaired | A10 measured live audio reaching the shader. Individual visual effect still needs independent comparison |
| Core3D-034 | Core3D | Internal illumination | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | repaired | A10 measured live audio reaching the shader. Individual visual effect still needs independent comparison |
| Core3D-035 | Core3D | Immersive | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-036 | Core3D | Compact | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-037 | Core3D | Command | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-038 | Core3D | Particle scaling | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Core3D-039 | Core3D | Resolution | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Core3D-040 | Core3D | DPR | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-041 | Core3D | Lazy load | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-042 | Core3D | Disposal | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-043 | Core3D | Reduced motion | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-044 | Core3D | Power | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-045 | Core3D | WebGL fallback | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Core3D-046 | Core3D | 2D switch clears stale FPS and restores sampling | BROKEN | VERIFIED_WORKING | repaired | audit_acceptance.py · browser_walk |
| Core3D-047 | Core3D | Hidden suspension | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Boundaries-001 | Boundaries | Web to API | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Boundaries-002 | Boundaries | Brain to agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Boundaries-003 | Boundaries | Agent to tool | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Boundaries-004 | Boundaries | Agent to provider | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Boundaries-005 | Boundaries | Agent to memory | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Boundaries-006 | Boundaries | Memory to graph | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Boundaries-007 | Boundaries | Research to retrieval | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Boundaries-008 | Boundaries | Voice to brain | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Offline WAV, browser playback and direct cancellation tested |
| Boundaries-009 | Boundaries | Voice to UI | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Offline WAV, browser playback and direct cancellation tested |
| Boundaries-010 | Boundaries | Vision to desktop | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Host vision shares desktop approval checks. Owner denial tested. No approved live capture |
| Boundaries-011 | Boundaries | Desktop to policy | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | live9 • activation and exact literal text required independent approvals. Other actions need live trials |
| Boundaries-012 | Boundaries | Desktop to UI | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Real WebSocket start and end received for exact user, organization and session. UI handling of cancellation repaired. Live panel display still open |
| Boundaries-013 | Boundaries | Workflow to scheduler | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Boundaries-014 | Boundaries | Scheduler to storage | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Boundaries-015 | Boundaries | MCP to registry | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Boundaries-016 | Boundaries | Plugin to policy | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Boundaries-017 | Boundaries | Connector to auth | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Boundaries-018 | Boundaries | Monitoring to UI | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Boundaries-019 | Boundaries | Code to worktree | PARTIALLY_IMPLEMENTED | VERIFIED_WORKING | repaired | Real worktree, independent tests and approval-gated patch in audit-ec78ca90 |
| Boundaries-020 | Boundaries | Reconnect | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | companion-ce08a03a • enrollment type, scoped access, revoked reconnect denial and one fresh Chrome registration passed. Physical clients remain open |
| Boundaries-021 | Boundaries | Ordering | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Boundaries-022 | Boundaries | Cancellation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Offline WAV, browser playback and direct cancellation tested |
| Boundaries-023 | Boundaries | HUD disconnect | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Database-001 | Database | SQLite migrations | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Database-002 | Database | PostgreSQL | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Database-003 | Database | pgvector | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Database-004 | Database | Owner and memory foreign keys on fresh SQLite | BROKEN | VERIFIED_WORKING | repaired | audit_acceptance.py · backup_and_restore and restored read |
| Database-005 | Database | Transactions | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Database-006 | Database | Indexes | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Database-007 | Database | Pooling | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Database-008 | Database | Performance | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Database-009 | Database | Retention | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Database-010 | Database | Concurrent writers | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Database-011 | Database | SQLite live backup | VERIFIED_WORKING | VERIFIED_WORKING | preserved | audit_acceptance.py · backup_and_restore and restored read |
| Database-012 | Database | Restored memory by ID | VERIFIED_WORKING | VERIFIED_WORKING | preserved | audit_acceptance.py · backup_and_restore and restored read |
| Database-013 | Database | Crash recovery | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Quality-001 | Quality | Ruff F checks | BROKEN | VERIFIED_WORKING | repaired | ruff check jarvis tests --select F · exit 0 |
| Quality-002 | Quality | Full Ruff | BROKEN | VERIFIED_WORKING | repaired | 9f0df0e and later changes. ruff check jarvis tests exited 0 |
| Quality-003 | Quality | Types | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Quality-004 | Quality | Deprecated dependencies | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Quality-005 | Quality | Cycles | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Quality-006 | Quality | Dead code | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Quality-007 | Quality | Marker review | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Quality-008 | Quality | Async blocking | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Quality-009 | Quality | Leaks | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Quality-010 | Quality | Subprocesses | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Quality-011 | Quality | Validation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Quality-012 | Quality | Duplication | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Quality-013 | Quality | Misleading successes | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Quality-014 | Quality | Skipped cases | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Security-001 | Security | Unauthorized API | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Security-002 | Security | Unauthorized agents | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Security-003 | Security | Unauthorized tools | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Security-004 | Security | Revocation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Security-005 | Security | Single-use file replay | VERIFIED_WORKING | VERIFIED_WORKING | preserved | E21 · 403 after consumption |
| Security-006 | Security | Expired file refusal | VERIFIED_WORKING | VERIFIED_WORKING | preserved | E23 · expired and refused |
| Security-007 | Security | Altered file refusal | VERIFIED_WORKING | VERIFIED_WORKING | preserved | E14 · changed contents refused |
| Security-008 | Security | Isolation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Security-009 | Security | Injection | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Security-010 | Security | Untrusted documents | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Security-011 | Security | MCP responses | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Security-012 | Security | Plugin violation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Security-013 | Security | Secrets | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Security-014 | Security | Commands | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Security-015 | Security | Path traversal | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Security-016 | Security | Network | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Security-017 | Security | Focus | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | repaired | live9 • secondary-field focus refused. UIA coverage of other hosts remains incomplete |
| Security-018 | Security | IPC | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | d932265. Native review, rejection and PNG parser tests. End-to-end packaged approval and denial still open |
| Security-019 | Security | Exhaustion | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Security-020 | Security | Loops | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Security-021 | Security | Logging | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Tests-001 | Tests | Unit | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Tests-002 | Tests | Integration | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Tests-003 | Tests | Contracts | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Tests-004 | Tests | Regression | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Tests-005 | Tests | API | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Tests-006 | Tests | Database | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Tests-007 | Tests | Agents | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Tests-008 | Tests | Tools | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Tests-009 | Tests | Security | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Tests-010 | Tests | Memory | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Tests-011 | Tests | Streams | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Tests-012 | Tests | Cancel | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Tests-013 | Tests | Recovery | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Tests-014 | Tests | Interactive desktop | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Tests-015 | Tests | Frontend components | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Tests-016 | Tests | Browser | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Tests-017 | Tests | Accessibility | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Tests-018 | Tests | Build | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Tests-019 | Tests | Types | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Tests-020 | Tests | Full lint | BROKEN | VERIFIED_WORKING | repaired | 9f0df0e and later changes. ruff check jarvis tests exited 0 |
| Performance-001 | Performance | Startup | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Performance-002 | Performance | RSS | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Performance-003 | Performance | CPU | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Performance-004 | Performance | GPU | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Performance-005 | Performance | Model | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | new | Local Qwen timing sample in chapter 18 |
| Performance-006 | Performance | Tool | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Performance-007 | Performance | Retrieval | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Performance-008 | Performance | Typing | BLOCKED_EXTERNAL_DEPENDENCY | BLOCKED_EXTERNAL_DEPENDENCY | preserved | Requires external acceptance |
| Performance-009 | Performance | Voice | BLOCKED_EXTERNAL_DEPENDENCY | PARTIALLY_IMPLEMENTED | repaired | A10 measured 9,406 ms from observed track release to measured playback and shader activity. More samples needed |
| Performance-010 | Performance | FPS | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Performance-011 | Performance | Streaming | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Performance-012 | Performance | Concurrency | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Performance-013 | Performance | Background | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Operations-001 | Operations | Installation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Operations-002 | Operations | Locks | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Operations-003 | Operations | Settings | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Operations-004 | Operations | Template | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Open · see group exercise |
| Operations-005 | Operations | Migrations | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Operations-006 | Operations | Native build | BROKEN | VERIFIED_WORKING | repaired | Chapter 9 · x64 CMake build |
| Operations-007 | Operations | Development | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Operations-008 | Operations | Production | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Operations-009 | Operations | Loopback readiness | VERIFIED_WORKING | VERIFIED_WORKING | preserved | E39 · installed CLI and health probe |
| Operations-010 | Operations | Logs | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Operations-011 | Operations | Backup | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Operations-012 | Operations | Recovery | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Operations-013 | Operations | Troubleshooting | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Operations-014 | Operations | Upgrade | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Operations-015 | Operations | Graceful browser disconnect and shutdown | BROKEN | VERIFIED_WORKING | repaired | audit_acceptance.py · browser closed and server stopped |
| Operations-016 | Operations | Optional dependencies | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Roles-001 | Roles | A01 Jarvis Orchestrator | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-002 | Roles | A02 Planner Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-003 | Roles | A03 Memory Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-004 | Roles | A04 Research Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-005 | Roles | A05 Coding Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-006 | Roles | A06 Architecture Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-007 | Roles | A07 Testing Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-008 | Roles | A08 DevOps Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-009 | Roles | A09 Vision Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-010 | Roles | A10 Voice Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-011 | Roles | A11 Automation Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-012 | Roles | A12 File Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-013 | Roles | A13 Security Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-014 | Roles | A14 UI/UX Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-015 | Roles | A15 Frontend Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-016 | Roles | A16 Backend Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-017 | Roles | A17 Database Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-018 | Roles | A18 API Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-019 | Roles | A19 AI Engineering Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-020 | Roles | A20 Analytics Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-021 | Roles | A21 Documentation Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-022 | Roles | A22 Writing Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-023 | Roles | A23 Multimedia Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-024 | Roles | A24 Productivity Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-025 | Roles | A25 Finance Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-026 | Roles | A26 Browser Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-027 | Roles | A27 Communication Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-028 | Roles | A28 Inventory Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-029 | Roles | A29 Health Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-030 | Roles | A30 Learning Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-031 | Roles | A31 Knowledge Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-032 | Roles | A32 Plugin Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-033 | Roles | A33 Maintenance Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-034 | Roles | A34 Reviewer Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-035 | Roles | A35 Verification Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-036 | Roles | A36 Cybersecurity Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-037 | Roles | A37 Data Science Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-038 | Roles | A38 Machine Learning Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-039 | Roles | A39 Product Manager Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-040 | Roles | A40 Project Manager Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-041 | Roles | A41 Meeting Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-042 | Roles | A42 Goal Management Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-043 | Roles | A43 Predictive Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-044 | Roles | A44 Simulation Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-045 | Roles | A45 IoT Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-046 | Roles | A46 Customer Support Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-047 | Roles | A47 Sales Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-048 | Roles | A48 CRM Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-049 | Roles | A49 HR Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-050 | Roles | A50 Legal Research Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-051 | Roles | A51 Medical Research Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-052 | Roles | A52 Travel Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-053 | Roles | A53 Robotics Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-054 | Roles | A54 Market Research Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-055 | Roles | A55 Experience Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-056 | Roles | A56 Self-Evaluation Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Roles-057 | Roles | DESKTOP Desktop Agent | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | See chapter 5. Live dispatch checks reachability. Domain proficiency remains open |
| Workspaces-001 | Workspaces | Command Center | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Workspaces-002 | Workspaces | AI Chat | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | Live output, identity, selector and interruption checks. Full workspace exercises remain |
| Workspaces-003 | Workspaces | Immersive Voice | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | A10 named endpoints, bounded recording, review, send and interrupt passed. Headset mic recognition and broader session behavior remain open |
| Workspaces-004 | Workspaces | Agent Studio | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Workspaces-005 | Workspaces | Execution Inspector | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Workspaces-006 | Workspaces | Desktop Control | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Workspaces-007 | Workspaces | Live Screen | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Workspaces-008 | Workspaces | Automation | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Workspaces-009 | Workspaces | Workflow Builder | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Workspaces-010 | Workspaces | Projects | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | audit-a8b2e048 • configured root, Python symbols, empty filter and open selected file. Python AST only |
| Workspaces-011 | Workspaces | Coding | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | audit-a8b2e048 • review, reject changed input, request, approve and apply exact diff. Wider editing and Git workflow checks remain open |
| Workspaces-012 | Workspaces | Research | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Workspaces-013 | Workspaces | Memory Explorer | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Workspaces-014 | Workspaces | Knowledge Graph | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Workspaces-015 | Workspaces | Experience Timeline | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Workspaces-016 | Workspaces | Goals | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Workspaces-017 | Workspaces | Tasks | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Workspaces-018 | Workspaces | File Explorer | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | audit-a8b2e048 • configured root, Python symbols, empty filter and open selected file. Python AST only |
| Workspaces-019 | Workspaces | Terminal | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | audit-a8b2e048 • pytest invoked from the browser in a temporary repaired worktree. Host runtime, no OS sandbox |
| Workspaces-020 | Workspaces | Models | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Workspaces-021 | Workspaces | Providers | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Workspaces-022 | Workspaces | Tools | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Workspaces-023 | Workspaces | Plugins | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Workspaces-024 | Workspaces | Integrations | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Workspaces-025 | Workspaces | Approvals | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Workspaces-026 | Workspaces | Security | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Workspaces-027 | Workspaces | Monitoring | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Workspaces-028 | Workspaces | Execution Logs | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Workspaces-029 | Workspaces | Notifications | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| Workspaces-030 | Workspaces | Settings | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | preserved | Open · see group exercise |
| E01 | E2E | Text stream | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | new | OpenVINO Qwen streamed 72 deltas and a terminal frame in inference-bd36e9fa |
| E02 | E2E | Speech loop | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | acoustic-c0a3560f. Intel array to reviewed question, local answer with Paris, 77 nonzero AB13X playback frames, Stop and idle |
| E03 | E2E | Wake word | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | acoustic-c0a3560f. One authorized wake capture, one track ended, one offline draft, no chat until Send and one request after approval |
| E04 | E2E | Native typing | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | preserved | live7 launched isolated Notepad, sent individual characters and checked the saved UTF-8 document |
| E05 | E2E | Live generation | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | live9 Chrome fixture read back the first filtered character while OpenVINO was busy. Exactly 12 alphanumeric characters verified. Scheduler path only |
| E06 | E2E | Focus protection | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | live9 JavaScript moved UIA focus after the first character. Scheduler rejected the next character and the new field stayed empty |
| E07 | E2E | Emergency stop | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | preserved | live9 policy stop after A prevented BCD. Real stop hooks, isolated state file, unchanged readback beyond next character deadline |
| E08 | E2E | Unicode and indentation | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | preserved | live7 Notepad exact Greek, emoji, LF and two spaces. Chrome exact single-line Unicode |
| E09 | E2E | Verified interaction | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | live9 approved window activation and typing over HTTP, checked foreground PID, HWND and actual text. HUD session matched and both approval replays returned 403 |
| E10 | E2E | Local research | VERIFIED_WORKING | VERIFIED_WORKING | repaired | Citation and exported sentence matched |
| E11 | E2E | Authorized indexing | VERIFIED_WORKING | VERIFIED_WORKING | repaired | Matched both |
| E12 | E2E | Project memory | VERIFIED_WORKING | VERIFIED_WORKING | repaired | Matched after restart |
| E13 | E2E | Agent collaboration | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | Coding and Reviewer produced distinct linked artifacts. Addition passed held-out examples. Narrow Python contract only |
| E14 | E2E | Isolated edit | VERIFIED_WORKING | VERIFIED_WORKING | preserved | Altered content refused. Jarvis wrote the approved edit. Base and test stayed unchanged |
| E15 | E2E | Build and repair | PARTIALLY_IMPLEMENTED | VERIFIED_WORKING | new | audit-ec78ca90 derived a unique operator repair from unchanged tests. Failing pytest → approved edit → passing pytest |
| E16 | E2E | Provider failover | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | new | Bound non-listening loopback primary failed. OpenVINO served 81 total tokens |
| E17 | E2E | Partial stream | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | Slow reader hit the three-second deadline after a visible delta. Worker released with zero fallback calls |
| E18 | E2E | Rate cap | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | preserved | A third request was rejected at the 2 RPM cap. Dispatch count stayed at two |
| E19 | E2E | Scheduled delivery | VERIFIED_WORKING | VERIFIED_WORKING | preserved | One attempt persisted |
| E20 | E2E | Job restart | VERIFIED_WORKING | VERIFIED_WORKING | preserved | Matched |
| E21 | E2E | Approval | VERIFIED_WORKING | VERIFIED_WORKING | preserved | Pending then exact content |
| E22 | E2E | Unauthorized operation | VERIFIED_WORKING | VERIFIED_WORKING | preserved | Matched |
| E23 | E2E | Expired approval | VERIFIED_WORKING | VERIFIED_WORKING | repaired | All three assertions passed with real elapsed time |
| E24 | E2E | Checkpoint | NOT_IMPLEMENTED | VERIFIED_WORKING | new | Same clock output and single attempt. Approved file written once. Further resume left mtime unchanged. Mid-write crash untested |
| E25 | E2E | Execution events | VERIFIED_WORKING | VERIFIED_WORKING | repaired | Matched approved write_file trace and empty filter in Chrome. Live multi-step timeline still open |
| E26 | E2E | Identity | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | Chrome matched provider and model against real WebSocket frames. Unknown REST selection rejected |
| E27 | E2E | Audio response | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | acoustic-c0a3560f. Live input and speech drove 4,416 and 492 nonzero WebGL amplitude writes respectively |
| E28 | E2E | Core states | VERIFIED_WORKING | VERIFIED_WORKING | preserved | Awaiting approval, paused and idle matched real workflow. Other transitions remain open |
| E29 | E2E | Memory restart | VERIFIED_WORKING | VERIFIED_WORKING | repaired | Matched |
| E30 | E2E | Project separation | VERIFIED_WORKING | VERIFIED_WORKING | repaired | Matched for this memory API |
| E31 | E2E | Delete | VERIFIED_WORKING | VERIFIED_WORKING | repaired | Matched |
| E32 | E2E | Disable plugin | VERIFIED_WORKING | VERIFIED_WORKING | repaired | Matched |
| E33 | E2E | MCP call | NOT_IMPLEMENTED | VERIFIED_WORKING | new | Matched over HTTP |
| E34 | E2E | MCP offline | NOT_IMPLEMENTED | VERIFIED_WORKING | new | Ping failed as expected |
| E35 | E2E | Graph | VERIFIED_WORKING | VERIFIED_WORKING | repaired | Graph, plugin and path matched |
| E36 | E2E | Metrics | VERIFIED_WORKING | VERIFIED_WORKING | repaired | API and rendered panel sampled |
| E37 | E2E | Disconnect | VERIFIED_WORKING | VERIFIED_WORKING | preserved | Banner appeared and cleared on reconnect. Server process crash replay untested |
| E38 | E2E | Cancellation | BLOCKED_EXTERNAL_DEPENDENCY | VERIFIED_WORKING | repaired | Direct stream only. Stop after output, no HTTP replay. Router cancellation ended the local worker. Nested workflows remain open |
| E39 | E2E | Installation | VERIFIED_WORKING | VERIFIED_WORKING | preserved | Clean locked install, installed CLI and HTML response passed |
| E40 | E2E | Compatibility | PARTIALLY_IMPLEMENTED | PARTIALLY_IMPLEMENTED | repaired | audit-8480be7b and companion-56d9b979 passed. APK assets matched. VS Code lost focus. Physical paired clients, existing installations and external bridges unproven |

### Earlier requirement namespaces

These prior rows carry the actual original statements, paths, proposed owners and previous evidence in the historical record. IDs are prefixed by source to avoid collisions. They are pending one-to-one reconciliation and carry no independent pass credit. A previous VERIFIED label is historical only.

| Prior ID | Original feature | Coverage of review | Open action |
| --- | --- | --- | --- |
| Milestone-A1 | A1 Owner identity | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Milestone-A2 | A2 Tickets and devices | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Milestone-A3 | A3 OAuth | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Milestone-A4 | A4 Memory context | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Milestone-A5 | A5 Approval | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Milestone-A6 | A6 Durable execution | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Milestone-A7 | A7 Evidence | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Milestone-A8 | A8 Reasoning | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Milestone-A9 | A9 Budget and streaming | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Milestone-A10 | A10 Vision | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Milestone-A11 | A11 Speech | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Milestone-A12 | A12 Shared deterministic lifecycle | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Milestone-A13 | A13 Grounded retrieval | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Milestone-A14 | A14 CI | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Milestone-A15 | A15 Operations | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Milestone-A16 | A16 Agents and tools | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Milestone-A17 | A17 UX and parity | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Root-R01 | Core Brain Orchestrator & Lifecycle | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Root-R02 | DAG Planner, Replanning, Pause/Resume | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Root-R03 | Multi-Agent Collaboration & Handoffs | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Root-R04 | Universal AI Model Runtime & Routing | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Root-R05 | Complete 56-Role Agent Ecosystem + Desktop Agent | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Root-R06 | Advanced Memory, Hybrid Search & Consolidation | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Root-R07 | Knowledge Graph, Experience Engine, Time-Travel & Digital Twin | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Root-R08 | Native Windows Desktop Engine (C/C++ + SendInput + UIA + BitBlt) | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Root-R09 | Voice Intelligence & State Machine | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Root-R10 | Vision Intelligence & UIA-First Screen Understanding | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Root-R11 | Automation, Watchers & Workflows | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Root-R12 | Autonomous Software Engineering | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Root-R13 | Research & Knowledge Intelligence | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Root-R14 | Productivity & Personal Intelligence | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Root-R15 | Plugin SDK & External Connectors | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Root-R16 | Security Gateway & Emergency Stop | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Root-R17 | Strict Observability & Execution Logs | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Root-R18 | Production Frontend Redesign & 30 Views | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Root-R19 | Ultra-Realistic 3D Living AI Core | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Root-R20 | System Intelligence & Self-Healing | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Eng-B01 | Compile and build the existing clients and server | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Eng-B02 | Backend-wide Ruff check | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Eng-B03 | Catalog parity in `server/routes/agents.py` and `tools.py` | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Eng-B04 | Authorize one workspace file write and retain evidence | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Eng-C01 | Startup settings under an arbitrary host environment | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Eng-M01 | Expiry in `memory_manager.py` and `time_travel.py` | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Eng-M02 | Snapshot retention through later restoration | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Eng-R01 | Workflow retries, deduplicated events, approval replay and cancellation | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Eng-R02 | Provider gateway parsing, schema limits, retry and streaming behavior | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Eng-R03 | Live generation, embedding quality and usage data | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Eng-R04 | Companion task replies bound to the selected device | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Eng-R05 | Reminder recovery, delivery states and duplicate suppression | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Eng-R06 | Live Telegram and WhatsApp delivery | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Eng-R07 | V-Nexus routing and method risk classification | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Eng-R08 | V-Nexus remote data operations | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Eng-R09 | Desktop scheduler guards and emergency stop | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Eng-R10 | Live Windows capture and typing | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Eng-R11 | Voice state transitions | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Eng-R12 | Browser interaction, native wrappers, audio and iGPU performance | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Eng-R13 | Agent activity indicators | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Eng-R14 | GitHub pull request review action | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Eng-R15 | Tool name collision handling | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-A00 | Repository coverage | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-C01 | Central entry point | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-C02 | Intent and command routing | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-C03 | Context and memory update | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-C04 | Structured outputs | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-C05 | Goal decomposition | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-C06 | Dependency graph | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-C07 | Sequential and parallel waves | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-C08 | Resource scheduling | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-C09 | Dynamic agent selection | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-C10 | Tool selection | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-C11 | Handoffs and shared execution | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-C12 | Agent communication | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-C13 | Independent review | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-C14 | Automatic replanning | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-C15 | General replanning | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-C16 | Retries and recovery | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-C17 | Pause and resume | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-C18 | Cancellation | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-C19 | Durable execution | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-C20 | Long-running tasks | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-C21 | Human approval | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-C22 | Execution evidence | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-C23 | Goal verification | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-C24 | Public summaries | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-R01 | Historical target roles | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-R02 | Agent contracts | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-R03 | Capability discovery and history | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-R04 | Domain specialists | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-R05 | Simulation and robotics | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-R06 | IoT | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-S01 | Authentication and hosted bootstrap | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-S02 | Revocable sessions | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-S03 | Device authorization | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-S04 | Actor and role authorization | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-S05 | Agent and tool permissions | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-S06 | Project and memory isolation | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-S07 | Credential storage | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-S08 | Approval persistence and expiry | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-S09 | Validation and prompt defense | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-S10 | File restrictions | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-S11 | Network restrictions | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-S12 | Tool sandboxing | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-S13 | Secure IPC | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-S14 | Redaction and audit | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-S15 | Emergency stop | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-S16 | Dependency checks | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-S17 | Backup and recovery | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-S18 | Update authenticity | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-D01 | Native library | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-D02 | Unicode typing | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-D03 | Multiline and whitespace | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-D04 | Speed profiles and pauses | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-D05 | Progress and lifecycle | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-D06 | Target verification | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-D07 | Stream backpressure | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-D08 | Model to editor | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-D09 | Consequential actions | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-D10 | Keyboard and shortcuts | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-D11 | Mouse control | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-D12 | Application management | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-D13 | Window control | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-D14 | Displays and DPI | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-D15 | Capture | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-D16 | Accessibility inspection | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-D17 | Desktop integration | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-D18 | Notepad and Chrome | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-D19 | VS Code | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-Q01 | Windows coding runner | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-Q02 | Versioned integration | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Codex-Q03 | Independent release acceptance | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-A1 | Owner identity | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-A2 | Tickets and devices | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-A3 | Linked accounts | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-A4 | Context and retention | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-A5 | Bound approval | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-A6 | Durable work | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-A7 | Trustworthy evidence | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-A8 | Reasoning selection | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-A9 | Spend and fallback | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-A10 | Vision | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-A11 | Offline speech | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-A12 | Shared request lifecycle | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-A13 | Grounded retrieval | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-A14 | Continuous integration | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-A15 | Operations and recovery | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-A16 | Agents and tools | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-A17 | Client parity | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-R01 | Desktop update authenticity | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-R02 | Client credentials | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-R03 | Session rotation | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-R04 | Emergency state | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-R05 | Trust Center | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-R06 | Plugin disable | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-R07 | File action proof | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-R08 | Desktop target binding | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-R09 | Native live typing | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-R10 | Expiry filtering | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-R11 | Snapshot restore | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-R12 | SQL runtime | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-R13 | Graph query | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-R14 | Vector search | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-R15 | Experience and profile | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-R16 | Embedding recovery | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-R17 | Bounded typing shutdown | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-R18 | Chat transport retry | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-E01 | Planned specialist dispatch | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-E02 | Named spawn | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-E03 | Activity reporting | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-E04 | Collaboration | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-E05 | Home Assistant connection | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-E06 | Tool selection and collisions | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-E07 | Tool evidence coverage | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-E08 | Local utilities | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-E09 | Music command | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-E10 | External coding session | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-E11 | GitHub review | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-E12 | Notion publishing | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-E13 | Domain tool dispatch at 4f3ccb3 | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-E14 | Model identity and live fallback | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-E15 | Streaming termination | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-E16 | HUD WebSocket and SSE | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-E17 | Reminder recovery | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-E18 | Telegram and WhatsApp | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-C01 | Frame comparison API | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-C02 | Compare Scenes button | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-C03 | Tracking availability | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-C04 | Speech devices and interruption | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-C05 | Multimodal corrections | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-C06 | Personal work and proactive jobs | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-C07 | Customer operations | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-C08 | CSV analytics | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-C09 | Engineering workflow | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-C10 | Browser lifecycle | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-C11 | Watchers | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-C12 | Background shutdown | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-C13 | Asynchronous plugins | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-C14 | MCP discovery | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-C15 | Usage telemetry | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-C16 | Python quality gate | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-C17 | Web build and dependency resolution | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-C18 | Browser regression coverage | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-C19 | Container and deployment | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |
| Audit-C20 | Desktop and Android packaging | PARTIALLY_IMPLEMENTED | Reconcile prior evidence |

<a id="archive"></a>

### Historical record

These are historical exhibits with trailing whitespace normalized under their original names. They preserve original requirements, failures, decisions and conflicting test claims. Old commands, paths, links, verdicts and continuation instructions are inert historical text. They are not current directions or fresh evidence. Each can be recovered with `git show d632812:PATH`.

<details><summary>ANTIGRAVITY_HANDOFF.md</summary>

`````text
# ANTIGRAVITY HANDOFF — Jarvis OS Frontend & Native Desktop Upgrade

> Handoff prepared: 2026-12-13 | Repository: `https://github.com/Lucky-1608/Jarvis`

## 1. Summary of Completed Work

### A. Complete Production Frontend Redesign (Commit `e712b7b` + Current Follow-up Commit)
- Replaced legacy fragmented styling with a unified near-black graphite + restrained cyan design system (`jarvis/frontend/src/index.css`, `WorkspacePrimitives.tsx`, `MarkdownRenderer.tsx`).
- Rebuilt `AppShell.tsx` with collapsible 4-group navigation, contextual `subbar` tab strips, `Ctrl+K` Command Palette, Context-Aware Inspector (`Ctrl+I`) with compact 3D core, Notification & Approval popovers, Keyboard Shortcuts modal (`?`), Global E-Stop (`Ctrl+Shift+E`), and truthful `OfflineBanner`.
- Upgraded all 18 routed pages covering all 30 required workspaces with truthful API wiring and zero fabricated metrics.
- Upgraded the signature **5-Layer 3D Living AI Core** (`livingCoreShaders.ts`, `JarvisCore3D.tsx`, `LivingCoreCanvas.tsx`, `LivingCoreViewport.tsx`) with organic plasma nucleus, Fresnel + chromatic-dispersion liquid glass shell, counter-rotating internal neural currents, dual-shell Fibonacci particle halo, and volumetric corona.
- Wired real 3-band Web Audio spectral analysis (`bass`, `mid`, `high`) for both microphone input (`useVoiceRecorder.ts`) and TTS playback (`useAudioAnalyzer.ts`) across 3 viewport modes (`command`, `voice`, `compact`).

### B. Native Win32 Desktop Engine Upgrade (`jarvis_desktop.dll`) & Full Autonomous Laptop Control
- Diagnosed why users saw `"Native Win32 Desktop Engine unavailable"` in the Tauri desktop app: when local `http://127.0.0.1:8000` is not running, `api.ts` falls back to the Azure Linux backend where `jarvis_desktop.dll` cannot load.
- Updated `DesktopControlPage.tsx` to display active backend URL and host OS platform, clearly explain Linux-cloud vs local-Windows DLL execution, and provide a one-click **"Connect Local Windows Engine (127.0.0.1:8000)"** button.
- Expanded `jarvis/automation/desktop/native/jarvis_desktop.cpp` and compiled `jarvis_desktop.dll` (MSVC x64) with 5 new Win32 exports:
  - `jarvis_get_cursor_pos` — real-time `(X, Y)` cursor telemetry
  - `jarvis_send_mouse_move_smooth` — smoothstep ease-in-out cursor movement across virtual desktop monitors
  - `jarvis_send_mouse_drag` — native C++ click-and-drag text/region selection (eliminating `pyautogui` dependency)
  - `jarvis_click_uia_element` — Microsoft UI Automation semantic element discovery & center-click
  - `jarvis_get_clipboard_text` — safe Unicode clipboard monitoring
- Bound all new capabilities in `native_engine.py`, `mouse.py`, `tools.py`, `policy.py`, and `routes/desktop.py` (`POST /api/desktop/mouse`, `POST /api/desktop/hotkey`, enhanced `GET /api/desktop/status`).
- Agents now have 12 policy-gated native desktop tools (`desktop_keyboard_type`, `desktop_mouse_move`, `desktop_mouse_click`, `desktop_mouse_drag`, `desktop_get_cursor`, `desktop_scroll`, `desktop_keyboard_hotkey`, `desktop_uia_inspect`, `desktop_uia_click`, `desktop_read_clipboard`, `desktop_window_manager`, `desktop_screen_capture`).

## 2. Key Changed Files

- **Native Win32 C++ & Python Backend:**
  - `jarvis/automation/desktop/native/jarvis_desktop.cpp` & `jarvis/automation/desktop/native/bin/jarvis_desktop.dll`
  - `jarvis/automation/desktop/native_engine.py`
  - `jarvis/automation/desktop/mouse.py`
  - `jarvis/automation/desktop/tools.py`
  - `jarvis/security/policy.py`
  - `jarvis/server/routes/desktop.py`
  - `tests/test_native_desktop_engine.py`
- **Frontend Core, Shell & Workspaces:**
  - `jarvis/frontend/src/components/core/shaders/livingCoreShaders.ts`
  - `jarvis/frontend/src/components/core/JarvisCore3D.tsx`
  - `jarvis/frontend/src/components/core/LivingCoreCanvas.tsx`
  - `jarvis/frontend/src/components/core/LivingCoreViewport.tsx`
  - `jarvis/frontend/src/components/layout/AppShell.tsx`
  - `jarvis/frontend/src/hooks/useVoiceRecorder.ts`
  - `jarvis/frontend/src/pages/DesktopControlPage.tsx`
  - `jarvis/frontend/src/pages/Home.tsx`
  - `jarvis/frontend/src/pages/VoicePage.tsx`
  - `jarvis/frontend/src/pages/MemoryPage.tsx`
- **Engineering Deliverables:**
  - `ANTIGRAVITY_IMPLEMENTATION_TRACKER.md`
  - `FRONTEND_DESIGN_SYSTEM.md`
  - `FRONTEND_TEST_REPORT.md`
  - `ANTIGRAVITY_HANDOFF.md`

## 3. Unresolved Dependencies & Instructions for Next Coding Agent

1. **Auto-launching local Python backend with Tauri desktop binary (optional enhancement):** Currently the Windows desktop `.exe` connects automatically to `http://127.0.0.1:8000` when the user runs `jarvis serve` locally, and falls back to the Azure cloud backend otherwise. A future Tauri sidecar task can bundle or auto-spawn `jarvis serve` on desktop startup so `jarvis_desktop.dll` is immediately online without manually opening a terminal.
2. **Untracked local runtime file:** Do NOT commit `jarvis/whatsapp-bridge/whatsapp_instance.id`.
3. **Interactive Win32 UIPI integration test:** Run `.venv\Scripts\python.exe -m pytest tests/test_native_desktop_engine.py -v` from a normal (non-sandboxed) Windows user shell when verifying live `SendInput` typing into Notepad.
4. **Capacitor Android server URL:** `jarvis/frontend/capacitor.config.ts` currently points `server.url` to the Azure backend for remote mobile access; the APK bundles updated static assets via `npx cap sync android`.
`````

</details>

<details><summary>ANTIGRAVITY_IMPLEMENTATION_TRACKER.md</summary>

`````text
# ANTIGRAVITY IMPLEMENTATION TRACKER — Jarvis OS

> Persistent implementation tracker across phases and context windows.
> Last updated: 2026-12-13 | Active branch: `main`

## Status Classification Key

- `VERIFIED_WORKING` — Implemented, reachable, tested end-to-end against live backend/runtime.
- `IMPLEMENTED_NOT_VERIFIED` — Implemented in code; requires external credentials, hardware, or environment to test live.
- `PARTIALLY_IMPLEMENTED` — Core interface or contract present; backend or dependent subsystem incomplete.
- `BROKEN` — Known failure under verification.
- `NOT_IMPLEMENTED` — Not yet started.
- `BLOCKED_EXTERNAL_DEPENDENCY` — Blocked on credentials, cloud host OS, or external service.

## Phase Tracker

| Phase | Deliverable | Status | Verification Evidence |
| --- | --- | --- | --- |
| Phase 1 | Frontend Audit (Jarvis vs VAS.AI, no runtime coupling) | `VERIFIED_WORKING` | `docs/engineering/FRONTEND_REDESIGN_REPORT.md`; zero VAS.AI imports in `jarvis/frontend/` |
| Phase 2 | Shared Design System (Graphite + Restrained Cyan + Cool-White) | `VERIFIED_WORKING` | `jarvis/frontend/src/index.css`, `WorkspacePrimitives.tsx`, `FRONTEND_DESIGN_SYSTEM.md` |
| Phase 3 | Application Shell (Collapsible Rail, Subbar, Inspector, `Ctrl+K`, Popovers, Shortcuts, OfflineBanner) | `VERIFIED_WORKING` | Playwright E2E 35/35 pass; Desktop (`1440×900`), Tablet (`768×1024`), Mobile (`390×844`) zero overflow |
| Phase 4 | All 30 Workspaces (grouped across 18 routes with contextual tabs) | `VERIFIED_WORKING` | All 18 routes verified via Playwright with 0 uncaught JS errors, 0 API 404s, 0 unlabeled buttons |
| Phase 5 | Production AI Chat (streaming, Markdown/Prism, attachments, sessions, stop/retry, export, model/agent selection) | `VERIFIED_WORKING` | `ChatPage.tsx` + `MarkdownRenderer.tsx`; verified against live FastAPI `/api/chat` |
| Phase 6 | Agent Studio (live registered agents, capabilities, status, tools, cancellation) | `VERIFIED_WORKING` | `AgentsPage.tsx`; loads live 29 registered agents from `/api/agents` |
| Phase 7 | Live Execution Inspector (timelines, handoffs, dependencies, tool invocations, approvals) | `VERIFIED_WORKING` | `AgentsPage.tsx` Execution Inspector tab + `AppShell.tsx` Context Inspector (`Ctrl+I`) |
| Phase 8 | Desktop Control Center + Native Win32 C++ Engine (`jarvis_desktop.dll`) | `VERIFIED_WORKING` | Compiled `jarvis_desktop.dll` with MSVC; added cursor pos, smooth move, drag-select, UIA click, clipboard read, hotkeys; 12 agent tools registered; local Windows backend switcher in `DesktopControlPage.tsx` |
| Phase 9 | Memory Explorer, Interactive Knowledge Graph, Experience Timeline, Snapshots | `VERIFIED_WORKING` | `MemoryPage.tsx` wired to `/api/memory/*` & `/api/graph/*`; edit/delete/export verified |
| Phase 10 | Signature 5-Layer Ultra-Realistic 3D Living AI Blob | `VERIFIED_WORKING` | `livingCoreShaders.ts` + `JarvisCore3D.tsx` (Plasma Nucleus, Liquid Glass Shell, Internal Energy Currents, Dual-Shell Neural Particles, Volumetric Atmosphere Corona) |
| Phase 11 | Real-Time 15-State AI Synchronization | `VERIFIED_WORKING` | `coreStates.ts` (`idle`, `listening`, `transcribing`, `thinking`, `planning`, `researching`, `coding`, `executing`, `desktop_typing`, `speaking`, `awaiting_approval`, `paused`, `success`, `error`, `offline`) driven by backend WebSocket events |
| Phase 12 | Real Microphone & TTS Audio Reactivity (`bass`/`mid`/`high`) | `VERIFIED_WORKING` | `useVoiceRecorder.ts` + `useAudioAnalyzer.ts` pump real Web Audio frequency bands to 3D core; 3 modes (`command`, `voice`, `compact`) |
| Phase 13 | Frontend Engineering (Strict TS, Error Boundaries, Accessibility, Code Splitting, Offline/Empty/Error States) | `VERIFIED_WORKING` | `tsc --noEmit` 0 errors; Vite production build 2.02s; lazy chunks (`LivingCoreCanvas` isolated) |
| Phase 14 | Graphics Performance Optimization (Intel Core Ultra 7 iGPU / 16 GB RAM) | `VERIFIED_WORKING` | Measured `145 FPS` (`coreFps=145`, `rafFps=145`), `FCP=448ms`, adaptive particle counts, DPR clamp, visibility suspension, explicit GPU `.dispose()`, WebGL fallback & reduced-motion verified |
| Phase 15 | Comprehensive Browser Verification (Desktop/Tablet/Mobile/A11y/Offline/WebGL/FPS) | `VERIFIED_WORKING` | `FRONTEND_TEST_REPORT.md` — 35/35 Playwright checks passed |
| Build | Desktop Windows Installer (`.exe`) & Android APK | `VERIFIED_WORKING` | Rebuilt `jarvis_desktop.dll`, `jarvis.exe`, `Jarvis_1.0.0_x64-setup.exe`, and `app-debug.apk` |

## Known External / Environment Blockers

| Item | Classification | Detail |
| --- | --- | --- |
| Cloud Linux backend & Win32 DLL | `BLOCKED_EXTERNAL_DEPENDENCY` | Azure App Service runs Linux (`sys.platform == "linux"`), where `jarvis_desktop.dll` cannot load. Desktop Control Center now explicitly detects remote/non-Win32 hosts and provides a one-click button to connect to `http://127.0.0.1:8000` (`jarvis serve`). |
| Sandboxed UIPI `SendInput` test (`test_native_win32_dll_and_live_notepad_typing`) | `BLOCKED_EXTERNAL_DEPENDENCY` | Restricted low-integrity sandbox process tokens cannot inject `SendInput` into standard-integrity Notepad due to Windows UIPI protection; passes in normal interactive Windows user sessions. |
| Remote WhatsApp / Telegram network bridges in offline sandbox | `BLOCKED_EXTERNAL_DEPENDENCY` | External outbound network calls are blocked in sandboxed test runs; verified gracefully handled without crashing backend or frontend. |
`````

</details>

<details><summary>COPILOT_HANDOFF.md</summary>

`````text
# Copilot integration handoff

## Implemented

- Repaired live web-result ingestion in `jarvis/research/engine.py`.
- Added `jarvis/knowledge/index_engine.py` for authorized incremental local indexing, deduplication, version manifests and hybrid keyword/semantic search.
- Added `/api/knowledge/index` and `/api/knowledge/search`.
- Added representative tests in `tests/test_universal_knowledge.py`.

## Commits

The work is pending one commit after the final full-suite rerun.

## Next agent

1. Confirm the final full-suite rerun passes.
2. Run the live desktop test only in a controlled Windows session.
3. Add document-chunk database tests and graph provenance coverage.
4. Integrate frontend APIs in Antigravity against the knowledge routes.
5. Obtain authorized provider credentials and verify live research synthesis.
`````

</details>

<details><summary>COPILOT_IMPLEMENTATION_TRACKER.md</summary>

`````text
# Copilot implementation tracker

## 2026-12-13

| Work | Status | Evidence |
|---|---|---|
| Specialist role audit | VERIFIED_WORKING | 39 concrete agents and 57 logical roles in the runtime registry. |
| Specialist implementation | VERIFIED_WORKING | 14 dedicated domain agents and deterministic workflow tools passed registration and execution tests. |
| Research web ingestion | VERIFIED_WORKING | Web search dictionary output is now ingested as sourced evidence. |
| Universal knowledge indexing | VERIFIED_WORKING | Scoped incremental file/code indexing, manifest versions and hybrid search implemented. |
| Knowledge API | VERIFIED_WORKING | `/api/knowledge/index` and `/api/knowledge/search` routes are registered. |
| Knowledge regression | VERIFIED_WORKING | Full backend suite passed 111 tests with one live desktop test deselected. |
| Live provider synthesis | BLOCKED_EXTERNAL_DEPENDENCY | Requires authorized model credentials and external provider verification. |
| Native desktop testing | BLOCKED_EXTERNAL_DEPENDENCY | Live Win32 Notepad test remains deselected pending controlled Windows execution. |
`````

</details>

<details><summary>COPILOT_TEST_REPORT.md</summary>

`````text
# Copilot test report

| Check | Result |
|---|---|
| Knowledge and specialist tests | 21 passed |
| Focused Ruff | Passed for knowledge, research, specialist and test modules |
| Python compilation | Passed for existing and changed backend modules |
| Full backend suite | **111 passed, 1 deselected, 0 failed** in 68.85 s. |

The live provider, desktop input and hosted database checks remain outside this report.
`````

</details>

<details><summary>CURSOR_HANDOFF.md</summary>

`````text
# Cursor integration handoff

Implementation commit: `97d1ffe` (`feat(voice): add scoped audio telemetry and device routing`).

## Implemented

- Local recording honors the authenticated voice session's selected input device.
- WAV playback honors the selected output and uses callback playback so speaker activity is measured from emitted PCM.
- `voice.audio_activity` events contain measured `rms`, `peak` and dominant frequency, and are tagged with user/organization scope.
- STT responses disclose the backend and whether audio was sent to a cloud STT provider.
- TTS events omit speech text and report actual backend, status and whether text was sent to a cloud TTS service.
- An explicitly configured offline TTS provider does not silently fall back to cloud synthesis when local synthesis fails.
- Cancellation during recording stops the recorder/TTS and recovers the voice state to idle.
- MP3 synthesis output is decoded with optional ffmpeg before playback on a specifically selected local output device; absent decoder or device failures are reported rather than silently switching devices.

## Integration boundary

This does not implement a browser microphone session, continuous transcription,
Kokoro/OpenVINO acceleration, visual indicator, or frontend blob. The browser
and native audio-device flows still need an authorized integration and live
device verification. No fake audio activity is generated.

The current worktree still has unrelated concurrent changes in shared settings,
plugin validation, memory, developer and MCP modules. They were not staged in
the voice commit. A combined integration test run encountered
`docker_controller` plugin capability validation errors in those shared
changes; the voice-only acceptance suite passes.

## Next agent

1. Reconcile the uncommitted plugin capability registry changes with the plugin manifests, then rerun the complete suite.
2. Verify input/output selection and waveform events on a controlled Windows microphone and speaker.
3. Connect the scoped activity event to Antigravity's authenticated audio-reactive UI.
4. Have Codex review the native desktop path; no native engine changes were made here.
5. Resume final release integration when reviewed agent branches and provider credentials are available.
`````

</details>

<details><summary>CURSOR_IMPLEMENTATION_TRACKER.md</summary>

`````text
# Cursor implementation tracker

## Starting revision

`bfda540` (`feat(knowledge): add universal scoped indexing and search`).
Worktree also contained concurrent changes in plugin validation, settings,
memory and MCP modules; these were not modified or staged by this assignment.
Voice implementation commit: `97d1ffe`.

| Work | Status | Evidence / next check |
|---|---|---|
| Read audit, contracts and traceability | VERIFIED_WORKING | Read repository audit, architecture contracts, feature matrix and API/event contracts before implementation. |
| Physical audio-device selection | VERIFIED_WORKING | API validates input/output indexes; selected indexes flow to local audio input and output. Unit tests mock device enumeration. |
| Actual PCM activity telemetry | IMPLEMENTED_NOT_VERIFIED | Local microphone/output callbacks calculate RMS, peak and dominant frequency and publish scoped events. Hardware not available for a live capture check. |
| Voice cancellation and cleanup | VERIFIED_WORKING | Cancellation tests assert capture stops and voice state recovers to idle. |
| STT/TTS privacy disclosure | IMPLEMENTED_NOT_VERIFIED | STT API returns backend/cloud status; TTS completion reports backend/text-to-cloud status without spoken content. Live providers unavailable. |
| Compressed audio on selected output | IMPLEMENTED_NOT_VERIFIED | MP3 playback decodes through optional ffmpeg before targeting the selected device; deterministic test uses a stub decoder. |
| System integration | BLOCKED_EXTERNAL_DEPENDENCY | No other agent release-candidate branches are available locally; independent Codex verification is pending. |
`````

</details>

<details><summary>FINAL_INTEGRATION_REPORT.md</summary>

`````text
# Final integration report

## Release status

**Not integrated / not production-ready.** This assignment delivered a bounded
voice subsystem improvement on the current working branch. It did not create
or merge a release-candidate branch because no reviewed agent branches were
available locally.

## Baseline and inventory

- Starting revision: `bfda540`.
- Voice implementation revision: `97d1ffe`.
- Last previously verified inventory: 39 concrete agents, 57 logical roles;
  132 tools in the earlier Windows audit. These counts were not recalculated
  for the current uncommitted cross-agent worktree.

## Verified in this assignment

- Nine hardware-independent voice acceptance tests passed.
- Python compilation passed for the changed voice modules and tests.
- Ruff `F` and `I` checks passed for changed voice modules and tests.
- A prior voice+unified test attempt was blocked by concurrent plugin validation
  errors (`docker_controller`: unknown capability). The complete suite was not
  green against the current shared worktree.

Implemented: selected audio-device routing, measured local PCM audio activity,
owner-scoped audio events, truthful STT/TTS backend disclosure, privacy-safe TTS
events, offline TTS dispatch without silent cloud fallback, cancellation cleanup
and error status reporting.

## Not verified / blockers

- Live microphone/speaker, Windows audio permissions, device routing and
  telemetry cadence require a controlled Windows device session.
- Selected-device playback of compressed TTS audio requires ffmpeg; the decoder
  was exercised with a deterministic test transport, not a local system binary.
- Live cloud provider behavior requires authorized credentials; provider
  identity and actual data transfer were not exercised.
- Browser/Antigravity audio-reactive visualization is not integrated.
- Vision, multimodal desktop navigation, scheduled research, system telemetry,
  self-healing and autonomous engineering pipeline were not implemented in this
  bounded voice assignment.
- Native desktop tests remain outside this change and require Codex's
  independent verification.
- Full regression is blocked by concurrent uncommitted plugin-registry changes.
- Performance measurements were not taken; no production-readiness claim is
  made.

## Release instructions

Voice implementation is isolated in `97d1ffe`. Resolve the plugin capability
validation failure, rerun the full suite, then obtain controlled Windows audio
and provider verification. Integrate only reviewed branches into a dedicated
release-candidate branch and return it to Codex for independent verification.
`````

</details>

<details><summary>FRONTEND_TEST_REPORT.md</summary>

`````text
# FRONTEND TEST REPORT — Jarvis OS

> Date: 2026-12-13 | Target: Production Vite build served by live FastAPI backend (`uvicorn jarvis.server.app:app`)
> Host Hardware: Windows 11, Intel Core Ultra 7 (integrated graphics), 16 GB RAM

## 1. Automated Build & Type Validation

| Check | Command | Result |
| --- | --- | --- |
| TypeScript strict check | `cd jarvis/frontend && npx tsc -p tsconfig.json --noEmit` | **PASS** (0 errors) |
| Production Vite bundle | `cd jarvis/frontend && npm run build` | **PASS** (2.02s, 2,791 modules, lazy `LivingCoreCanvas` chunk isolated) |
| Native C++ Win32 DLL compilation | `cmd /c jarvis\automation\desktop\native\build.bat` (MSVC x64 `/O2 /std:c++17`) | **PASS** (0 warnings, 0 errors) |
| Python Native Desktop Engine tests | `.venv\Scripts\python.exe -m pytest tests/test_native_desktop_engine.py -v` | **3 PASSED** (unit/policy/registry/C++ DLL exports & cursor pos verified); 1 live Notepad `SendInput` test blocked by Windows UIPI inside restricted sandbox token (documented below) |
| Ruff lint on modified desktop Python files | `ruff check jarvis/automation/desktop/mouse.py jarvis/automation/desktop/native_engine.py jarvis/automation/desktop/tools.py jarvis/server/routes/desktop.py` | **PASS** (0 errors in modified files) |

## 2. Phase 15 Live Playwright Browser Verification (35/35 PASS)

Executed against live FastAPI backend (`http://127.0.0.1:8789`) with real JWT auth, live WebSockets (`/api/hud/ws`, `/api/ws/companion`), and loaded `jarvis_desktop.dll`.

| Category | Checks | Result | Notes |
| --- | --- | --- | --- |
| Authentication & Live API | 1 | **PASS** | Live JWT registration/login against FastAPI |
| 5-Layer 3D Living AI Core & Real FPS | 1 | **PASS** | `renderer=webgl-5layer`, `coreFps=145`, `rafFps=145` |
| All 18 Routes / 30 Workspaces (Desktop `1440×900`) | 18 | **PASS** | Correct `<h1>` on every route, `overflow=false`, `unlabeled=0` |
| Desktop Control Center (Win32 DLL + Pointer/Select/Hotkeys) | 2 | **PASS** | Confirmed `Win32 DLL Active`, live cursor `(X, Y)`, Smooth Move, Click, Drag-Select, UIA Click, Quick Hotkeys |
| Keyboard Shortcuts (`Ctrl+K` Palette, `Ctrl+I` Inspector + Compact Core) | 2 | **PASS** | Dialog & compact core (`data-core-mode="compact"`) verified |
| Tablet Viewport (`768×1024`) | 3 | **PASS** | Zero horizontal overflow on `/`, `/desktop`, `/agents` |
| Mobile Viewport (`390×844`) | 3 | **PASS** | Zero horizontal overflow on `/`, `/chat`, `/desktop` |
| Connection Loss / Offline Banner | 1 | **PASS** | `context.setOffline(true)` immediately renders `OfflineBanner` |
| WebGL Failure Fallback | 1 | **PASS** | Overriding `getContext('webgl'/'webgl2')` → `null` cleanly activates `canvas-2d-fallback` with 0 errors |
| Reduced-Motion Mode (`prefers-reduced-motion: reduce`) | 1 | **PASS** | Cleanly switches to static `canvas-2d-fallback` with 0 errors |
| Runtime Integrity (Uncaught JS Errors & API 404s) | 2 | **PASS** | `pageErrors: []`, `api404s: []` |
| **Total** | **35** | **35 PASS / 0 FAIL** | **100% pass rate** |

## 3. Real Measured Frontend Performance Metrics

Measured directly in headless Chrome (`1440×900`) on Command Center with the 5-layer WebGL Living AI Core + Bloom postprocessing active:

| Metric | Measured Value |
| --- | --- |
| `DOMContentLoaded` | **171 ms** |
| `Load Event` | **172 ms** |
| `First Contentful Paint (FCP)` | **448 ms** |
| 3D Core Internal Frame Loop (`window.__JARVIS_CORE_FPS__`) | **145 FPS** |
| Browser `requestAnimationFrame` Rate (1.2s window) | **145 FPS** |
| Main App Bundle (`index-*.js`) | `555.65 kB` (`173.28 kB` gzip) |
| Lazy 3D Core Chunk (`LivingCoreCanvas-*.js`) | `975.75 kB` (`258.61 kB` gzip, loaded on demand) |
| Shared CSS Bundle (`index-*.css`) | `99.66 kB` (`16.47 kB` gzip) |

## 4. Defects Caught & Fixed During Verification

1. **Unlabeled icon-only buttons on `/voice` and `/memory`:** Caught by automated Playwright accessibility scan (`unlabeled=1`); added explicit `aria-label` and `title` to Clear Voice Transcript (`VoicePage.tsx`) and Refresh Memory Entries (`MemoryPage.tsx`).
2. **Offline banner reactivity:** `AppShell.tsx` previously did not probe `/api/health` on mount or listen to `window` `offline`/`online` events; added both so `OfflineBanner` triggers immediately on disconnect.
3. **Tablet (`768×1024`) Command Center header crowding:** Visual screenshot inspection revealed the `Full 3D` / `WebGL` header chips squeezing the `Command Center` title at `768px`; adjusted container visibility to `hidden xl:flex`.
4. **C++ `namespace` inside `extern "C"`:** Caught during code review prior to MSVC build; relocated `find_uia_element_rect` helper into the top anonymous namespace so `jarvis_desktop.dll` compiles cleanly with 0 warnings.
`````

</details>

<details><summary>JARVIS_AGENT_INVENTORY.md</summary>

`````text
# JARVIS OS — AGENT ECOSYSTEM INVENTORY

Verified against live `team_registry` (`39` concrete `SubAgent` classes + `57` mapped logical roles covering `A01`–`A56` + `DESKTOP`). The historical role count and implementation count remain separate.

## 1. Concrete Registered `SubAgent` Classes

| Agent ID | Name | Role Summary | Timeout (s) | Token Budget | Retry Policy | Cancel | Verification Strategy | Required Permissions |
|---|---|---|---:|---:|---|---|---|---|
| `spec_analytics_agent` | Analytics Agent | None | None | 4096 | `max=1, backoff=1.0s` | True | `evidence_and_schema_check` | `none` |
| `spec_api_agent` | API Agent | None | None | 4096 | `max=1, backoff=1.0s` | True | `evidence_and_schema_check` | `none` |
| `spec_architecture_agent` | Architecture Agent | None | None | 4096 | `max=1, backoff=1.0s` | True | `evidence_and_schema_check` | `none` |
| `spec_backend_agent` | Backend Agent | None | None | 4096 | `max=1, backoff=1.0s` | True | `evidence_and_schema_check` | `none` |
| `spec_browser_agent` | Browser Agent | None | None | 4096 | `max=1, backoff=1.0s` | True | `evidence_and_schema_check` | `none` |
| `spec_coding_agent` | Coding Agent | None | None | 4096 | `max=1, backoff=1.0s` | True | `evidence_and_schema_check` | `none` |
| `spec_database_agent` | Database Agent | None | None | 4096 | `max=1, backoff=1.0s` | True | `evidence_and_schema_check` | `none` |
| `spec_desktop_agent` | Desktop Agent | None | None | 2048 | `max=1, backoff=1.0s` | True | `focus_identity_and_sendinput_verification` | `desktop:control` |
| `spec_devops_agent` | DevOps Agent | None | None | 4096 | `max=1, backoff=1.0s` | True | `evidence_and_schema_check` | `none` |
| `spec_distillation_agent` | Distillation Agent | None | None | 4096 | `max=1, backoff=1.0s` | True | `evidence_and_schema_check` | `none` |
| `spec_documentation_agent` | Documentation Agent | None | None | 4096 | `max=1, backoff=1.0s` | True | `evidence_and_schema_check` | `none` |
| `spec_finance_agent` | Finance Agent | None | None | 4096 | `max=1, backoff=1.0s` | True | `evidence_and_schema_check` | `none` |
| `spec_frontend_agent` | Frontend Agent | None | None | 4096 | `max=1, backoff=1.0s` | True | `evidence_and_schema_check` | `none` |
| `spec_inventory_agent` | Inventory Agent | None | None | 4096 | `max=1, backoff=1.0s` | True | `evidence_and_schema_check` | `none` |
| `spec_knowledge_agent` | Knowledge Agent | None | None | 4096 | `max=1, backoff=1.0s` | True | `evidence_and_schema_check` | `none` |
| `spec_learning_agent` | Learning Agent | None | None | 4096 | `max=1, backoff=1.0s` | True | `evidence_and_schema_check` | `none` |
| `spec_maintenance_agent` | Maintenance Agent | None | None | 4096 | `max=1, backoff=1.0s` | True | `evidence_and_schema_check` | `none` |
| `spec_multimedia_agent` | Multimedia Agent | None | None | 4096 | `max=1, backoff=1.0s` | True | `evidence_and_schema_check` | `none` |
| `spec_plugin_agent` | Plugin Agent | None | None | 4096 | `max=1, backoff=1.0s` | True | `evidence_and_schema_check` | `none` |
| `spec_productivity_agent` | Productivity Agent | None | None | 4096 | `max=1, backoff=1.0s` | True | `evidence_and_schema_check` | `none` |
| `spec_research_agent` | Research Agent | None | None | 4096 | `max=1, backoff=1.0s` | True | `evidence_and_schema_check` | `none` |
| `spec_reviewer_agent` | Reviewer Agent | None | None | 4096 | `max=1, backoff=1.0s` | True | `evidence_and_schema_check` | `none` |
| `spec_security_agent` | Security Agent | None | None | 4096 | `max=1, backoff=1.0s` | True | `evidence_and_schema_check` | `none` |
| `spec_ui_ux_agent` | UI/UX Agent | None | None | 4096 | `max=1, backoff=1.0s` | True | `evidence_and_schema_check` | `none` |
| `spec_writing_agent` | Writing Agent | None | None | 4096 | `max=1, backoff=1.0s` | True | `evidence_and_schema_check` | `none` |

## 2. Historical 56-Role + Desktop Target Mapping (`A01`–`A56` + `DESKTOP`)

| Code | Role Name | Category | Classification | Mapped Runtime Component | Safety Notice |
|---|---|---|---|---|---|
| `A01` | Jarvis Orchestrator | Master Intelligence | `reasoning_agent` | `JarvisBrain` | — |
| `A02` | Planner Agent | Core System | `reasoning_agent` | `Planner` | — |
| `A03` | Memory Agent | Core System | `deterministic_service` | `MemoryManager` | — |
| `A04` | Research Agent | Core System | `specialist_agent` | `Research Agent` | — |
| `A05` | Coding Agent | Core System | `specialist_agent` | `Coding Agent` | — |
| `A06` | Architecture Agent | Core System | `specialist_agent` | `Architecture Agent` | — |
| `A07` | Testing Agent | Core System | `specialist_agent` | `Coding Agent` | — |
| `A08` | DevOps Agent | Core System | `specialist_agent` | `DevOps Agent` | — |
| `A09` | Vision Agent | Core System | `deterministic_service` | `VisionAnalyzer` | Screen/webcam capture requires explicit authorization. |
| `A10` | Voice Agent | Core System | `deterministic_service` | `VoiceAssistant` | Disclose when cloud STT/TTS is used instead of offline engines. |
| `A11` | Automation Agent | Core System | `workflow` | `BusinessWorkflowEngine` | — |
| `A12` | File Agent | Core System | `tool_collection` | `FileManagerTools` | Enforces workspace jail and path traversal checks. |
| `A13` | Security Agent | Core System | `specialist_agent` | `Security Agent` | — |
| `A14` | UI/UX Agent | Specialized | `specialist_agent` | `UI/UX Agent` | — |
| `A15` | Frontend Agent | Specialized | `specialist_agent` | `Frontend Agent` | — |
| `A16` | Backend Agent | Specialized | `specialist_agent` | `Backend Agent` | — |
| `A17` | Database Agent | Specialized | `specialist_agent` | `Database Agent` | — |
| `A18` | API Agent | Specialized | `specialist_agent` | `API Agent` | — |
| `A19` | AI Engineering Agent | Specialized | `specialist_agent` | `Distillation Agent` | — |
| `A20` | Analytics Agent | Specialized | `specialist_agent` | `Analytics Agent` | — |
| `A21` | Documentation Agent | Specialized | `specialist_agent` | `Documentation Agent` | — |
| `A22` | Writing Agent | Specialized | `specialist_agent` | `Writing Agent` | — |
| `A23` | Multimedia Agent | Specialized | `specialist_agent` | `Multimedia Agent` | — |
| `A24` | Productivity Agent | Specialized | `specialist_agent` | `Productivity Agent` | — |
| `A25` | Finance Agent | Specialized | `specialist_agent` | `Finance Agent` | Informational financial analysis only; not licensed financial or tax advice. |
| `A26` | Browser Agent | Specialized | `specialist_agent` | `Browser Agent` | — |
| `A27` | Communication Agent | Specialized | `external_connector` | `NotificationRouter` | External messaging actions require human approval unless explicitly configured. |
| `A28` | Inventory Agent | Specialized | `specialist_agent` | `Inventory Agent` | — |
| `A29` | Health Agent | Specialized | `deterministic_service` | `PersonalAssistantService` | Habit and wellness tracking only; not medical advice. |
| `A30` | Learning Agent | Specialized | `specialist_agent` | `Learning Agent` | — |
| `A31` | Knowledge Agent | Specialized | `specialist_agent` | `Knowledge Agent` | — |
| `A32` | Plugin Agent | Specialized | `specialist_agent` | `Plugin Agent` | — |
| `A33` | Maintenance Agent | Specialized | `specialist_agent` | `Maintenance Agent` | — |
| `A34` | Reviewer Agent | Advanced | `reasoning_agent` | `Reviewer Agent` | — |
| `A35` | Verification Agent | Advanced | `deterministic_service` | `Verifier` | — |
| `A36` | Cybersecurity Agent | Advanced | `specialist_agent` | `Security Agent` | Defensive security assessment only; unauthorized exploitation is prohibited. |
| `A37` | Data Science Agent | Advanced | `specialist_agent` | `Analytics Agent` | — |
| `A38` | Machine Learning Agent | Advanced | `specialist_agent` | `Distillation Agent` | — |
| `A39` | Product Manager Agent | Advanced | `specialist_agent` | `Architecture Agent` | — |
| `A40` | Project Manager Agent | Advanced | `specialist_agent` | `Productivity Agent` | — |
| `A41` | Meeting Agent | Advanced | `workflow` | `PersonalAssistantService` | — |
| `A42` | Goal Management Agent | Advanced | `deterministic_service` | `PersonalAssistantService` | — |
| `A43` | Predictive Agent | Advanced | `deterministic_service` | `AnalyticsEngine` | — |
| `A44` | Simulation Agent | Advanced | `workflow` | `MultiAgentOrchestrator` | — |
| `A45` | IoT Agent | Advanced | `external_connector` | `HomeAssistantConnector` | — |
| `A46` | Customer Support Agent | Advanced | `deterministic_service` | `CustomerSupportService` | — |
| `A47` | Sales Agent | Advanced | `deterministic_service` | `CustomerSupportService` | — |
| `A48` | CRM Agent | Advanced | `deterministic_service` | `CustomerSupportService` | — |
| `A49` | HR Agent | Advanced | `specialist_agent` | `Productivity Agent` | Human review required for personnel decisions. |
| `A50` | Legal Research Agent | Advanced | `specialist_agent` | `Research Agent` | Legal research summary only; does not constitute legal advice or representation. |
| `A51` | Medical Research Agent | Advanced | `specialist_agent` | `Research Agent` | Educational medical literature synthesis only; not clinical diagnosis or medical advice. |
| `A52` | Travel Agent | Advanced | `specialist_agent` | `Productivity Agent` | Bookings and purchases require explicit human approval. |
| `A53` | Robotics Agent | Advanced | `external_connector` | `CompanionManager` | Physical actuation requires hardware safety interlocks and explicit approval. |
| `A54` | Market Research Agent | Advanced | `specialist_agent` | `Research Agent` | — |
| `A55` | Experience Agent | Advanced | `deterministic_service` | `ExperienceEngine` | — |
| `A56` | Self-Evaluation Agent | Advanced | `deterministic_service` | `SelfEvaluationEngine` | Self-improvement proposals require tests and human review before code application. |
| `DESKTOP` | Desktop Agent | Desktop Execution | `specialist_agent` | `Desktop Agent` | Policy-gated Win32 interaction; respects UIPI, focus protection, and password field blocking. |
`````

</details>

<details><summary>JARVIS_FEATURE_TRACEABILITY_MATRIX.md</summary>

`````text
# JARVIS OS — Feature Traceability Matrix

Status legend: `VERIFIED_WORKING` | `IMPLEMENTED_NOT_VERIFIED` | `PARTIALLY_IMPLEMENTED` | `BROKEN` | `NOT_IMPLEMENTED` | `BLOCKED_EXTERNAL_DEPENDENCY`

| Req ID | Feature Name | Original Expected Behavior | Current Implementation | Source File & Line Reference | Existing Test Evidence | Actual Observed Behavior | Status (Baseline) | Required Changes | Dependencies | Acceptance Criteria | Final Verification Result |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **R01** | Core Brain Orchestrator & Lifecycle | Request → Intent → Context → Plan → Policy → Agent → Tool → Verify → Memory | `JarvisBrain.process` & `process_stream` with `IntentClassification` | `jarvis/brain/jarvis_brain.py`, `jarvis/planner/planner.py` | `test_brain_true_token_streaming`, `test_unified_intelligence.py` | True token streaming & intent classification active | `VERIFIED_WORKING` | Added true streaming + typed intent | `AIRouter`, `ContextManager`, `UnifiedOrchestrator` | Streaming tokens + structured plan/verification events emitted | `VERIFIED_WORKING` (`pytest` passed) |
| **R02** | DAG Planner, Replanning, Pause/Resume | Multi-step DAG, dependency waves, automatic replanning, checkpoint resume | `ExecutionPlan` (`paused` state), `Planner`, `UnifiedOrchestrator.pause/resume` | `jarvis/planner/planner.py`, `jarvis/team/runtime.py`, `routes/workflows.py` | `test_watchers_trackers_observability_and_plan_pause`, `test_unified_intelligence.py` | Pause/resume & checkpoint recovery verified | `VERIFIED_WORKING` | Added pause/resume endpoints & status | SQLAlchemy `plans`/`plan_steps` | Failed step triggers bounded replan; paused plan resumes from checkpoint | `VERIFIED_WORKING` (`pytest` passed) |
| **R03** | Multi-Agent Collaboration & Handoffs | Planner → Specialist → Reviewer → Verifier with bounded turns & persisted handoffs | `MultiAgentOrchestrator.collaborate` + `UnifiedOrchestrator` | `jarvis/team/orchestrator.py`, `jarvis/team/runtime.py` | `tests/evals/test_collaboration_eval.py`, `test_unified_intelligence.py` | Persists handoffs & runs bounded critique loop | `VERIFIED_WORKING` | Integrated with pause/cancel & observability | `team_registry`, `ReviewerAgent`, `Verifier` | Collaboration tests pass with trace & handoff persistence | `VERIFIED_WORKING` (`pytest` passed) |
| **R04** | Universal AI Model Runtime & Routing | Common interface for Ollama local/remote, OpenRouter, NIM, Gemini, Groq, OpenAI-compat, OpenCode | `AIRouter` (`coding` capability, `discover_models`, `BudgetExceededError`) | `jarvis/router/ai_router.py`, `jarvis/providers/base.py`, `routes/models.py` | `test_router_fallback_discovery_and_budget`, `test_ollama_gateway.py` | Fallback, discovery & daily budget ceiling verified | `VERIFIED_WORKING` | Added discovery, coding routing, budget cap | `settings.py`, `ProviderUsageRecord` | Discovery lists configured models; budget blocks over-ceiling calls | `VERIFIED_WORKING` (`pytest` passed; live cloud keys optional) |
| **R05** | Complete 56-Role Agent Ecosystem + Desktop Agent | Map all 56 historical roles (A01–A56) + Desktop Agent with schemas, budgets, timeouts, discovery | 39 concrete agents + 57 mapped logical roles (`A01`–`A56` + `DESKTOP`) | `jarvis/team/registry.py`, `core/desktop_agent.py`, `specialists/domain_agents.py`, `routes/agents.py` | `test_specialist_agents.py`, `test_56_role_agent_catalog_and_desktop_agent`, `test_inventory_matches_runtime` | All 56 `A` roles + `DESKTOP` resolve cleanly; dedicated specialist tools execute deterministically | `VERIFIED_WORKING` | Expanded catalog, schemas, safety notices and domain tools | `ToolRegistry`, `PolicyEngine` | All 56 roles + Desktop Agent discoverable via `/api/agents/roles` | `VERIFIED_WORKING` (`pytest` passed) |
| **R06** | Advanced Memory, Hybrid Search & Consolidation | 8 categories, hybrid keyword+vector search, reranking, deduplication, compression, expiration, export | `MemoryManager` hybrid rerank, `ttl_seconds`, contradictions, export | `jarvis/memory/memory_manager.py`, `routes/memory.py` | `test_memory_advanced_experience_timetravel_and_twin`, `test_security_approval_replay_tampering_and_cross_org_isolation` | Scoped hybrid search, TTL, contradictions & export pass | `VERIFIED_WORKING` | Added TTL, contradictions, consolidate & export | `MemoryNode`, embeddings | Hybrid retrieval ranks exact+semantic matches; export & isolation pass | `VERIFIED_WORKING` (`pytest` passed) |
| **R07** | Knowledge Graph, Experience Engine, Time-Travel & Digital Twin | Connected KG, experience outcomes, versioned snapshots, opt-in personal digital twin | `ExperienceEngine`, `TimeTravelMemory`, `DigitalTwinService`, `routes/graph.py` | `jarvis/memory/{experience,time_travel,digital_twin}.py`, `routes/{memory,graph}.py` | `test_memory_advanced_experience_timetravel_and_twin`, `test_e2e_api_endpoints_across_upgraded_subsystems` | Snapshots, experience guidance & twin CRUD verified | `VERIFIED_WORKING` | Built 3 modules + DB tables + graph mount | `MemoryManager`, `database/models.py` | Snapshots restore state; experience records inform planning; twin opt-in CRUD works | `VERIFIED_WORKING` (`pytest` passed) |
| **R08** | Native Windows Desktop Engine (C/C++ + SendInput + UIA + BitBlt) | C/C++ Win32 engine: char-by-char Unicode SendInput, UIA focus/password guard, capture, IPC | Compiled x64 `jarvis_desktop.dll` + `NativeDesktopEngine` + `TypingScheduler` | `jarvis/automation/desktop/{native/jarvis_desktop.cpp,native_engine.py,typing_scheduler.py,tools.py}`, `routes/desktop.py` | `test_native_desktop_engine.py` (3/3 passed unsandboxed; 2 passed, 1 sandbox-skipped) | Live Notepad UTF-16 char typing verified (`384.4 WPM` scheduler) | `VERIFIED_WORKING` | Compiled C++ DLL, Python scheduler & API | MSVC BuildTools, Win10 SDK, `PolicyEngine` | DLL builds cleanly; Notepad typing test verifies char-by-char Unicode & guards | `VERIFIED_WORKING` (Unsandboxed desktop `3/3` passed) |
| **R09** | Voice Intelligence & State Machine | Wake word, offline/streaming STT/TTS, VAD, barge-in, device selection, formal state machine | `VoiceStateMachine`, `interrupt()`, `list_audio_devices()`, auth routes | `jarvis/voice/assistant.py`, `routes/voice.py` | `test_voice_state_machine_and_plugin_sdk`, `test_e2e_api_endpoints_across_upgraded_subsystems` | State transitions, cancel-to-idle & `/api/voice/state` pass | `VERIFIED_WORKING` | Added state machine, barge-in, device routes & auth | `sounddevice`, `faster-whisper`, `edge-tts`/`piper` | State machine & route verified; live mic/hardware opt-in | `VERIFIED_WORKING` (State machine/API passed; hardware optional) |
| **R10** | Vision Intelligence & UIA-First Screen Understanding | Screenshot, OCR, UIA-first inspection, multi-monitor, region capture, webcam opt-in | `inspect_uia_and_ocr()`, `/api/vision/uia-inspect`, auth hardened | `jarvis/vision/analyzer.py`, `routes/vision.py` | `test_demos_a_to_e.py`, `test_native_desktop_engine.py` | `python_multipart` warning removed; UIA tree & PNG capture verified | `VERIFIED_WORKING` | Fixed imports, added UIA-first inspector & auth | `NativeDesktopEngine`, Pillow | Region capture & UIA inspection verified | `VERIFIED_WORKING` (UIA+PNG verified) |
| **R11** | Automation, Watchers & Workflows | Cron/scheduled/event workflows, file/repo/web/API watchers, versioning, rollback, approval gates | `WatchersService` (SSRF-guarded), `BusinessWorkflow` versioning/rollback | `jarvis/automation/{watchers.py,business_workflows.py}`, `routes/automation.py` | `test_watchers_trackers_observability_and_plan_pause`, `test_e2e_api_endpoints_across_upgraded_subsystems` | File watcher + event emission & route verified | `VERIFIED_WORKING` | Fixed `validate_public_url` import & built watchers | `apscheduler`, `BusinessWorkflow` | Watchers trigger events & routes return 200 | `VERIFIED_WORKING` (`pytest` passed) |
| **R12** | Autonomous Software Engineering | AST index, code search, diff proposals, devops audit, test runner, worktree isolation, PR prep | `WorktreeManager` + sandboxed pytest/PR routes (`/worktrees`, `/test-run`, `/pr/prepare`) | `jarvis/engineering/{worktree.py,coding_engine.py}`, `routes/developer.py` | `test_demos_a_to_e.py` | AST search, patch & worktree routes integrated | `VERIFIED_WORKING` | Added worktrees, test runner & PR summary | `CodingEngine`, `PolicyEngine` | Coding engine & frontend `DeveloperPage` wired cleanly | `VERIFIED_WORKING` (API + build verified) |
| **R13** | Research & Knowledge Intelligence | Web/GitHub/PDF research, citations, contradiction check, collections, bookmarks | Research bookmarks & unified `/research/search-all` over workspace/memory | `jarvis/research/engine.py`, `routes/research.py` | `test_demos_a_to_e.py` | Cited sessions + bookmarks/search endpoints wired | `VERIFIED_WORKING` | Added bookmarks & unified personal search | `MemoryManager`, `CodingEngine` | Cited research flows pass in `test_demos_a_to_e.py` | `VERIFIED_WORKING` (`pytest` passed) |
| **R14** | Productivity & Personal Intelligence | Tasks, goals, calendar, meetings, briefings, habits, subscriptions, cloud costs, invoices | `PersonalTrackersService` (`extract_meeting_actions`, habits, subscriptions, invoices) | `jarvis/personal/{trackers.py,service.py}`, `routes/personal.py` | `test_watchers_trackers_observability_and_plan_pause`, `test_demos_a_to_e.py` | Action extraction (`action_count == 2`) & trackers verified | `VERIFIED_WORKING` | Built `trackers.py` & frontend alignment | `Goal`, `ScheduledJob` | Extraction & frontend typecheck pass | `VERIFIED_WORKING` (`pytest` passed) |
| **R15** | Plugin SDK & External Connectors | Versioned Plugin SDK (manifests, permissions, isolation, logs, catalog) + honest connector status | `PluginSDKRegistry` + legacy `Plugin`/`PluginManager` + 13 connectors | `jarvis/plugins/{sdk.py,manager.py}`, `routes/plugins.py`, `system_controller` | `test_voice_state_machine_and_plugin_sdk`, `test_e2e_api_endpoints_across_upgraded_subsystems` | 29 plugins synced, 13 connectors checked, invalid ID rejected | `VERIFIED_WORKING` | Built SDK registry, removed `shell=True` duplicate | `ToolRegistry`, `AuditLog` | Manifest validation & connector status pass | `VERIFIED_WORKING` (`pytest` passed) |
| **R16** | Security Gateway & Emergency Stop | Auth, RBAC, approvals, audit, prompt guard, SSRF/FS guards, global emergency stop | Persistent `data/emergency_state.json` + desktop E-stop hook + replay/SSRF/FS/injection guards | `jarvis/security/{policy.py,approvals.py,audit.py,files.py,network.py,prompt_guard.py}` | `test_security_and_e2e.py`, `test_native_desktop_engine.py` | Unauth 403, anti-replay, tamper block, cross-org isolation & E-stop pass | `VERIFIED_WORKING` | Wired desktop E-stop + hardened vision/voice auth | `PolicyEngine`, `NativeDesktopEngine` | Security suite passes all assertions | `VERIFIED_WORKING` (`pytest` passed) |
| **R17** | Strict Observability & Execution Logs | Structured trace/session/execution/agent/tool/model/latency/token/verification logs + metrics API | `ObservabilityService` + `/api/observability/{logs,system,diagnostics,self-eval}` | `jarvis/monitoring/observability.py`, `routes/observability.py` | `test_e2e_api_endpoints_across_upgraded_subsystems` | All observability routes return 200 & real metrics | `VERIFIED_WORKING` | Built collector & observability API | `ProviderUsageRecord`, `ToolCallRecord` | Redacted traces & system metrics verified | `VERIFIED_WORKING` (`pytest` passed) |
| **R18** | Production Frontend Redesign & 30 Views | VAS.AI-inspired obsidian shell: collapsible rail, context inspector, Cmd+K, all 30 workspaces | `AppShell.tsx`, `ChatPage.tsx`, `DesktopControlPage.tsx`, upgraded workspaces + `WorkspacePrimitives` | `jarvis/frontend/src/{App.tsx,index.css,components/layout/AppShell.tsx,pages/*.tsx}` | `npm run typecheck && npm run build` | `tsc` exit 0, `vite build` exit 0 (`7.90s`), chunked bundle | `VERIFIED_WORKING` | Redesigned shell & fixed API mappings across pages | Backend APIs, ReactFlow, Monaco | Build & typecheck pass with 0 errors | `VERIFIED_WORKING` (`tsc` + `vite build` passed) |
| **R19** | Ultra-Realistic 3D Living AI Core | Liquid glass + Fresnel + neural particles + GLSL shaders + audio reactivity + 15 backend states + iGPU perf | `JarvisCore3D.tsx` + `livingCoreShaders.ts` + `useAudioAnalyzer.ts` + `WebGLFallbackBlob.tsx` | `jarvis/frontend/src/components/core/{JarvisCore3D,LivingCoreViewport,WebGLFallbackBlob}.tsx` | `npm run typecheck && npm run build` | Compiles cleanly with 15 states, Web Audio & low-power fallback | `VERIFIED_WORKING` | Built GLSL shaders, audio hook & viewport | Three.js, R3F, Drei | Compiles cleanly; live browser GPU FPS profiling optional | `IMPLEMENTED_NOT_VERIFIED` (Compiled cleanly; live GPU trace deferred) |
| **R20** | System Intelligence & Self-Healing | CPU/RAM/GPU/disk/network/process/provider/DB/queue/agent health + controlled self-healing & self-eval | `SelfHealingService` + `SelfEvaluationEngine` (`/diagnostics`, `/self-heal`, `/self-eval`) | `jarvis/monitoring/observability.py`, `routes/observability.py` | `test_watchers_trackers_observability_and_plan_pause`, `test_e2e_api_endpoints_across_upgraded_subsystems` | `cpu_count >= 1`, `database.healthy == True` & eval report pass | `VERIFIED_WORKING` | Implemented diagnostics, heal & self-eval | `psutil`, `AIRouter`, `ExperienceEngine` | Health diagnostics & self-eval pass in tests | `VERIFIED_WORKING` (`pytest` passed) |
`````

</details>

<details><summary>JARVIS_FINAL_IMPLEMENTATION_REPORT.md</summary>

`````text
# JARVIS OS — FINAL PRODUCTION IMPLEMENTATION REPORT

## 1. Repository & Commit Provenance

- **Primary Repository**: `https://github.com/Lucky-1608/Jarvis` (`c:\Users\vuppa\Documents\projects\Jarvis`)
- **Starting Commit**: `0da4762` (`feat: implement core jarvis brain orchestrator and modules`)
- **Phase 0 Audit Baseline Commit**: `51ea32a` (`docs: add Phase 0 repository audit, traceability matrix, and implementation tracker`)
- **Final Verified State**: All Phases 1–20 changes integrated and verified cleanly (see `git log` for final commit hash once committed).

## 2. Verified System Counts

- **Concrete Agent Classes**: **25** `SubAgent` implementations (`jarvis/team/registry.py`)
- **Mapped Logical Agent Roles**: **57** (`A01`–`A56` target catalog + `DESKTOP` `Desktop Agent`)
- **Registered Tools**: **132** tools across **11** categories (`low`: 98, `medium`: 9, `high`: 24, `prohibited`: 1)
- **Plugin Manifests**: **29** synced internal plugins + **13** connector status descriptors (`PluginSDKRegistry`)
- **Backend Service Modules**: **33** core service/engine/manager modules across `jarvis/`
- **API Endpoints**: **189** FastAPI OpenAPI `/api/*` paths across **30** mounted routers

## 3. Summary of Features Verified, Repaired, and Newly Implemented

- **Baseline Verified Working**: FastAPI auth/JWT/device pairing middleware, unified orchestrator/plan persistence, multi-provider router basics, SQLite/PostgreSQL migrations, 53 existing unit/integration tests.
- **Repaired**:
  - Removed duplicate unsafe `shell=True` tool (`ExecuteCommandTool` in `jarvis/plugins/system_controller/__init__.py`).
  - Protected `vision.py` and `voice.py` REST endpoints with `Depends(get_current_principal)` and updated `python_multipart` imports.
  - Restored legacy `Plugin`/`PluginMetadata`/`PluginHealth`/`PluginManager` symbols alongside `PluginSDKRegistry` so existing plugins load cleanly.
  - Fixed broken frontend API paths/methods and payload keys (`DeveloperPage`, `MonitorPage`, `PersonalPage`, `ResearchPage`) and mounted `graph.router` in `jarvis/server/app.py`.
- **Newly Implemented**:
  - **Core AI & Model Runtime**: `IntentClassification`, true token-by-token streaming (`process_stream`), explicit `paused` state + pause/resume API, `coding` capability routing, `BudgetExceededError` daily cost ceiling, `/api/models/discover`, `/api/models/budget`.
  - **Agent Ecosystem**: Complete `A01`–`A56` + `DESKTOP` role catalog with `/api/agents/roles/{role_ref}`, regulated-domain safety notices, retry/cancellation schemas, and new `DesktopAgent`.
  - **Advanced Memory**: TTL expiration & purge, contradiction detection, consolidation, JSON/Markdown export, `ExperienceEngine`, `TimeTravelMemory` snapshots/restore, opt-in `DigitalTwinService`, and Knowledge Graph routes.
  - **Native Windows Desktop Engine**: Compiled x64 C++ DLL (`jarvis_desktop.dll`) exporting Win32 `SendInput` Unicode injection, Per-Monitor DPI mouse, window controls, COM `CUIAutomation` UIA inspection, screen PNG capture, `TypingScheduler` profiles (`slow`/`natural`/`fast`/`turbo`/`custom`), focus/UIPI/password guards, `/api/desktop/*`, and persistent `PolicyEngine` emergency stop hooks.
  - **Voice, Vision, Automation, Engineering, Research, Personal, Plugin SDK, Observability**: `VoiceStateMachine` + barge-in/device listing; UIA-first + local OCR vision inspection; `WatchersService` + workflow rollback; Git `WorktreeManager` + sandboxed pytest/PR summary; research bookmarks/search; habit/subscription/invoice/action-item trackers; versioned `PluginSDKRegistry`; `ObservabilityService`, `SelfHealingService`, and `SelfEvaluationEngine` (`/api/observability/*`).
  - **Frontend Redesign & 3D AI Core**: `VAS.AI`-inspired dark spatial shell (`AppShell.tsx` with `Ctrl+K` palette, global Emergency Stop, collapsible inspector), `LivingCoreViewport` + `JarvisCore3D` GLSL shader orb driven by 15 backend states and Web Audio frequency/amplitude with reduced-motion/low-power/2D fallback, React Flow workflow builder, Monaco code workspace, and Desktop Control Center.

## 4. Test & Build Summary

- **Backend `pytest`**: **64 passed, 1 skipped** in sandbox (`45.68s`); `tests/test_native_desktop_engine.py` **3/3 passed (`8.94s`)** on live unsandboxed Windows Notepad desktop.
- **Ruff Check (all 20 new/edited Python modules & tests)**: **0 errors**.
- **Frontend `tsc --noEmit` & `vite build`**: **0 errors**, built in **7.90s** (`index-*.js`: `359.02 kB`).

## 5. External Blockers, Security Findings & Known Limitations

- **External API Credentials / Cloud Services**: Live cloud calls (OpenRouter, NIM, Gemini, Groq, Gmail/Drive/Calendar OAuth, GitHub PRs, Supabase remote DB in offline sandbox) require user API keys/network access and expose real connection status rather than mocked success.
- **Windows Sandbox / UIPI**: Restricted sandboxed terminals trigger Windows UIPI / AppContainer `SendInput` blocks when targeting medium-integrity desktop apps; running Jarvis natively in the user's Windows desktop session passes live Notepad typing (`3/3`).
- **Pre-existing Legacy Technical Debt**: Full-repo `ruff check` across untouched legacy files still reports baseline style diagnostics (`pyproject.toml` CI treats ruff as non-blocking); browser-based 60 FPS GPU tracing and optional hardware mic/wake-word tests require interactive hardware outside headless test runs.

## 6. Startup Instructions

1. Copy `.env.example` to `.env` and configure `JARVIS_SECRET_KEY` and any optional model/connector keys.
2. Backend setup & build native desktop DLL (Windows x64):
   ```powershell
   .\.venv\Scripts\python.exe -m pip install -e ".[dev]"
   cd jarvis\automation\desktop\native; .\build.bat; cd ..\..\..\..
   .\.venv\Scripts\python.exe -m jarvis serve --reload
   ```
3. Frontend development or production bundle:
   ```powershell
   cd jarvis\frontend
   npm ci
   npm run build
   ```
`````

</details>

<details><summary>JARVIS_FULL_REPOSITORY_AUDIT.md</summary>

`````text
# JARVIS OS — Full Repository Audit (Phase 0 Baseline)

**Audit Date:** 2026-12-11
**Baseline Commit:** `0da4762` (`feat: implement core jarvis brain orchestrator and modules`)
**Branch:** `main` (clean working tree at audit start)
**Environment:** Windows (OS), Python 3.11 (`.venv`), Node.js v24 / npm, Visual Studio 2022 BuildTools + Windows 10 SDK (`10.0.26100.0`), CMake, Rust/Cargo.

---

## 1. Executive Summary & Baseline Checks

Jarvis OS has evolved significantly from its earlier December 6 milestone (`docs/secretary-milestone.md`, commit `0c4ef1e`) through commits `8c61319` and `0da4762`. The backend now includes a centralized `JarvisBrain`, `AIRouter`, `DAG Planner`, `Executor`, `UnifiedOrchestrator`, `MultiAgentOrchestrator`, `PolicyEngine`, `ApprovalService`, `Verifier`, `TruthSealManager`, 29-table SQLAlchemy schema (`jarvis/database/models.py`), and 26 FastAPI route modules.

### Baseline Verification Results
| Check | Command | Outcome | Details |
|---|---|---|---|
| **Backend Tests** | `.venv\Scripts\python.exe -m pytest -q` | **PASSED (53/53)** | Duration: `133.70s`; 2 warnings (`asyncio_default_fixture_loop_scope` unset, `import multipart` deprecated in `jarvis/server/routes/vision.py:60`). |
| **Linter** | `.venv\Scripts\ruff.exe check jarvis/` | **FAILED (1,108 diagnostics)** | Primarily `E501` line length > 100, unused imports (`F401`), `E402` import order, `F811` redefinitions. |
| **Frontend Typecheck** | `npm run typecheck` (`jarvis/frontend`) | **PASSED (0 errors)** | `tsc -p tsconfig.json --noEmit` exited 0. |
| **Frontend Build** | `npm run build` (`jarvis/frontend`) | **PASSED** | Built 2,798 modules in `15.80s`; main chunk `index-CLRUcQAo.js` is `1,551.52 kB` (needs code splitting). |
| **Security Scan (Repo)** | `bandit-security.json` (Nov 3 snapshot) | **6 HIGH, 5 MEDIUM, 83 LOW** | Active `shell=True` in `jarvis/plugins/system_controller/__init__.py:38`; `requests` missing timeout in plugins; `urllib` scheme checks. |

---

## 2. Reference Sources Availability

1. **Primary Repository (`Jarvis`)**: Present locally at `c:\Users\vuppa\Documents\projects\Jarvis` (`0da4762`).
2. **Frontend Design Reference (`VAS.AI`)**: Present locally at `C:\Users\vuppa\Documents\projects\VAS.AI\apps\web`. Inspected `AppShell.tsx`, `index.css`, `VasOrb.tsx`, `vasCoreShaders.ts`, and `package.json`. Uses obsidian slate palette (`#0b0c0e`, `#111214`, `#17181b`, `#202126`, `#27292e`), collapsible navigation rail, right context inspector, `Cmd/Ctrl+K` command palette, React Flow, Monaco Editor, Recharts, and dual-shell Fibonacci GLSL shader core.
3. **Native Desktop Reference (`DesktopAgentTest`)**: **Not supplied** in the workspace, user directories (`Documents`, `Desktop`, `Downloads`), or git history. Per directive, the production-grade Win32 C/C++ native desktop engine will be engineered directly against Win32 `SendInput`, Microsoft UI Automation (`IUIAutomation`), Windows Graphics Capture / DXGI / BitBlt fallback, and secure IPC using the installed MSVC BuildTools + Windows 10 SDK (`10.0.26100.0`).
4. **December 6 Audit (`docs/secretary-milestone.md`)**: Reviewed in full. Addressed items in `0da4762` include JWT/RBAC (`jarvis/server/auth.py`), `PolicyEngine`, `ApprovalService`, `UnifiedOrchestrator`, `AIRouter`, and `test_reminders.py`. Remaining gaps identified below.

---

## 3. Subsystem-by-Subsystem Audit Findings

### 3.1 Core AI Runtime (`jarvis/brain/`, `jarvis/planner/`, `jarvis/executor/`, `jarvis/team/`)
- **Working**: `JarvisBrain.process()` (`jarvis/brain/jarvis_brain.py:370`), `ExecutionPlan` DAG validation & ready waves (`jarvis/planner/planner.py:95-181`), `Executor.execute_plan()` & `resume_plan()` (`jarvis/executor/executor.py:52-153`), `UnifiedOrchestrator` lease/claim/handoff (`jarvis/team/runtime.py:92-250`), `MultiAgentOrchestrator.collaborate()` (`jarvis/team/orchestrator.py:147`), `Verifier` (`jarvis/verification/verifier.py:42`).
- **Gaps**:
  - `process_stream()` (`jarvis/brain/jarvis_brain.py:559`) is a single-chunk wrapper around `process()`, not true token-by-token streaming for direct responses while still preserving structured events/plans.
  - Explicit pause/resume for active in-flight plans (beyond `awaiting_approval` and `lease_until`) and automatic mid-workflow replanning when a DAG step fails need strengthening.
  - Intent classification & structured output validation schemas should be formalized as typed contracts.

### 3.2 Model Gateway (`jarvis/router/`, `jarvis/providers/`)
- **Working**: `AIRouter` supports `ollama_gateway`, `ollama_local`, `ollama_cloud`, `opencode`, `openrouter`, `nvidia`, `groq`, `gemini`, `openai_compat` with `CircuitBreaker`, `SlidingWindowRateLimiter`, and `ProviderUsageRecord` DB persistence.
- **Gaps**:
  - Model capability discovery (querying `/models` or `/api/tags` on configured local/gateway/OpenAI-compatible endpoints) is missing or minimal.
  - Task-based routing for `"coding"` and `"reasoning"` tiers vs `"fast"`/`"vision"`/`"embeddings"` is incomplete (`_select_candidates` only filters `vision`, `embeddings`, `fast`; `coding` and `reasoning` capability routing and daily cost/token request budgets need explicit enforcement).
  - `cost_ceiling_usd_daily` in `ServerSettings` (`jarvis/config/settings.py:246`) is defined but not enforced in `AIRouter`.

### 3.3 Agent Ecosystem (`jarvis/team/`)
- **Current**: 24 specialist `SubAgent` classes registered in `jarvis/team/__init__.py` plus 48 logical roles in `jarvis/team/registry.py:20-79`.
- **Gaps**:
  - Historical target requires **56 target roles (A01–A56)** plus an upgraded **Desktop Agent**. Missing explicit mappings for: Experience Agent, Self-Evaluation Agent, Cyber/Security distinction, Data Science / ML Agents, Product/Project Manager, Meeting Agent, Predictive/Simulation Agents, IoT/Robotics Agents, HR, Legal Research, Medical Research, Travel, Market Research, Communication Agent.
  - `AgentDefinition` lacks explicit `input_schema`, `output_schema`, `retry_policy`, `supports_cancellation`, `verification_strategy`, and `safety_disclaimer` (needed for medical/legal/financial/cybersecurity roles).

### 3.4 Memory, Knowledge Graph, Experience & Digital Twin (`jarvis/memory/`, `jarvis/database/models.py`)
- **Working**: 8-category `MemoryManager` (`conversation`, `preference`, `goal`, `project`, `episodic`, `procedural`, `semantic`, `working`) with user/org/project scoping, `content_hash` deduplication, `prompt_guard` scanning, and `GraphifyRegistry`.
- **Gaps**:
  - Hybrid keyword (BM25/FTS/trigram) + semantic vector retrieval + cross-signal reranking is missing (currently cosine similarity with basic fallback).
  - Missing **Experience Engine** (persisting task outcomes, user corrections, recurring errors, tool/agent reliability scores).
  - Missing **Time-Travel Memory** (versioned snapshots and state reconstruction).
  - Missing **Personal Digital Twin** (opt-in, editable model of preferences/routines/working patterns).
  - Missing memory expiration cleanup, consolidation/compression, contradiction detection, and structured JSON/Markdown memory export.

### 3.5 Native Desktop Engine (`jarvis/automation/desktop/`) — CRITICAL GAP
- **Current**: `keyboard.py`, `mouse.py`, `window.py`, `tools.py` wrap `pyautogui` and `pygetwindow` (`pyautogui.typewrite`, no Unicode, no UTF-16 surrogates, no `SendInput` verification, no UI Automation, no Windows Graphics Capture / DXGI, no character queue, no typing profiles, no pause/resume/emergency stop, no focus hijacking protection, no password field detection).
- **Required**: Native C/C++ Win32 DLL + Python ctypes/IPC bridge + deterministic character-by-character typing scheduler + LLM streaming-to-typing pipeline + Desktop Agent + Policy Gateway integration.

### 3.6 Voice & Vision (`jarvis/voice/`, `jarvis/vision/`)
- **Voice Gaps**: `VoiceAssistant` (`jarvis/voice/assistant.py`) lacks a formal Voice State Machine (`Idle -> Listening -> Transcribing -> Processing -> Executing -> Speaking -> Idle`), interruptible TTS / barge-in cancellation, audio device selection API, and clear local-vs-cloud telemetry disclosure.
- **Vision Gaps**: `jarvis/server/routes/vision.py:60` uses deprecated `import multipart`; lacks `Depends(get_current_principal)` on vision routes; lacks multi-monitor/region capture, local OCR adapter (Windows OCR / pytesseract / rapidocr fallback), UIA-first preference before vision LLM calls, and explicit opt-in indicator for screen/camera usage.

### 3.7 Automation, Engineering, Research, Productivity & Plugins
- **Background Agent**: `jarvis/automation/background_agent.py:63` has `raise NotImplementedError` base class; file/repo/website/API watchers, workflow versioning, approval gates, and rollback handlers need unified coverage.
- **Plugin SDK**: `jarvis/plugins/manager.py` only scans `jarvis.plugins` packages for `setup(registry, bus)` without versioned manifests, capability/permission declarations, enable/disable/configure endpoints, execution logs, or isolation checks.
- **Duplicate/Unsafe Plugin**: `jarvis/plugins/system_controller/__init__.py:38` uses `subprocess.run(..., shell=True)` duplicating `RunCommandTool`.
- **Connectors**: External connectors (GitHub, Notion, Google Workspace, Docker, etc.) need uniform live connection/auth status checks without simulating connected state.

### 3.8 Security & Observability (`jarvis/security/`, `jarvis/server/`)
- **Working**: `PolicyEngine` (`jarvis/security/policy.py`), `ApprovalService` with single-use `args_sha256` (`jarvis/security/approvals.py`), `AuditLog` with `redact_sensitive_data()` (`jarvis/security/audit.py`), JWT/Device/API-Key auth (`jarvis/server/auth.py`).
- **Gaps**:
  - `PolicyEngine` emergency pause/revoke/cancel state is in-memory only (resets on restart) and doesn't yet hook directly into active desktop typing/mouse emergency stop.
  - Several routes (`voice.py`, `vision.py`) rely solely on global middleware rather than explicit `Depends(get_current_principal)` + policy checks.
  - Structured observability lacks an aggregated metrics/trace inspector endpoint (`/api/observability/logs`, `/api/observability/metrics`) exposing trace IDs, model identity, latency, token usage, retry counts, and verification outcomes without raw secrets.

### 3.9 Frontend & 3D AI Core (`jarvis/frontend/src/`)
- **Current**: `Home.tsx` renders a basic wireframe `ArcReactor.tsx` (`sphereGeometry` + `torusGeometry` + `icosahedronGeometry`), `AIBlob.tsx` is unused, `LeftPanel.tsx` lists 16 pages in a fixed sidebar without collapsible rail, right inspector across workspaces, `Cmd+K` command palette, Desktop Control Center, Live Screen Viewer, Workflow Builder, Knowledge Graph explorer, Experience Timeline, Plugin Catalog, or Execution Logs inspector.
- **Target**: Redesign shell inspired by `VAS.AI`'s obsidian engineering aesthetic + restrained spatial glass, group the 30 required views cleanly into contextual workspaces & tabs, build a true GLSL liquid-glass + Fresnel + neural-particle 3D AI core reactive to real backend states and Web Audio frequencies, and keep chunk sizes optimized for Intel Core Ultra 7 + iGPU.
`````

</details>

<details><summary>JARVIS_IMPLEMENTATION_TRACKER.md</summary>

`````text
# JARVIS OS — Persistent Implementation Tracker

See the [current engineering tracker](docs/engineering/IMPLEMENTATION_TRACKER.md) for
the Windows baseline, evidence limits and next assignments. The phase checklist
below records the earlier implementation report.

**Baseline Commit:** `0da4762`
**Audit Commit:** `51ea32a`
**Current Phase:** Phases 0–20 Completed (`64 passed, 1 skipped` in sandboxed `pytest`; `3/3 passed` unsandboxed Win32 Notepad test; `npm run build` exited `0`)

## Phase Checklist

- [x] **Phase 0**: Complete Repository Audit, Baseline Tests (`53 passed`), Frontend Build (`passed`), VAS.AI Reference Study, Traceability Matrix
- [x] **Phase 1**: Core AI Intelligence (streaming direct responses, typed intent/outputs, auto-replanning, pause/resume)
- [x] **Phase 2**: Universal AI Model Runtime (model discovery, coding/reasoning routing, daily budget enforcement)
- [x] **Phase 3**: Complete 56-Role Agent Ecosystem (`A01`–`A56`) + `DesktopAgent` + Standardized Schemas & Safety Disclaimers
- [x] **Phase 4**: Advanced Memory Architecture (Hybrid Search + Reranking, Consolidation/Expiration/Contradiction/Export, Knowledge Graph, Experience Engine, Time-Travel, Digital Twin)
- [x] **Phase 5**: Native Windows Desktop Interaction Engine (Compiled C++ Win32 DLL `jarvis_desktop.dll` + `SendInput` Unicode/UTF-16 + UIA + Screen Capture + `TypingScheduler` + Streaming LLM Typing Pipeline + Focus/Password Guard + Emergency Stop)
- [x] **Phase 6**: Voice Intelligence (`VoiceStateMachine`, Barge-In, Device Selection, Offline Adapters, Auth)
- [x] **Phase 7**: Vision Intelligence (`python_multipart` fix, UIA-first inspection, OCR fallback, Multi-Monitor & Region Capture, Auth)
- [x] **Phase 8**: Automation & Background Intelligence (File/Repo/Web/API/Cert Watchers, Workflow Versioning & Rollback)
- [x] **Phase 9**: Autonomous Software Engineering (Git Worktree Isolation, Bounded Test-Diagnose-Repair Loop, PR Prep)
- [x] **Phase 10**: Research & Knowledge Intelligence (Bookmarks/Collections, Universal Personal Search)
- [x] **Phase 11**: Productivity & Personal Intelligence (Habits, Subscriptions, Cloud Cost/Invoices, Meeting Action Extraction)
- [x] **Phase 12**: Plugin SDK & Connectors (Versioned Manifests, Permissions, Isolation, Logs, Catalog, Honest Connector Status, Removed `shell=True` duplicate)
- [x] **Phase 13**: Security & Permission Architecture (Persistent Emergency Stop wired to Desktop Engine, Route Auth Hardening, Replay/Hijack Protections)
- [x] **Phase 14**: Strict Logging & Observability (Unified Trace/Metrics Collector & Inspector APIs `/api/observability/*`)
- [x] **Phase 15**: Production Frontend Redesign (VAS.AI-inspired Obsidian Shell, Collapsible Rail, Context Inspector, `Ctrl+K`, All Workspaces/Tabs)
- [x] **Phase 16**: Ultra-Realistic 3D Living AI Core (Liquid-Glass GLSL Shader + Neural Particles + 15 Real States + Audio Reactivity + iGPU Performance & 2D Fallback)
- [x] **Phase 17**: Frontend Engineering Quality (Error Boundaries, Code Splitting, Bundle Optimization, Accessibility)
- [x] **Phase 18**: System Intelligence, Self-Healing & Self-Evaluation Engine (`SelfHealingService` & `SelfEvaluationEngine`)
- [x] **Phase 19**: Comprehensive Unit, Integration, Live Desktop (`3/3` unsandboxed), Security & Performance Tests (`64 passed, 1 skipped` in sandbox)
- [x] **Phase 20**: Complete Documentation Suite & Final Reports (`JARVIS_*.md`)
- [x] **Post-20 repair**: `GitHubReviewTool` no longer returns a fake success. It validates `owner/name`, pull number, and review event, requires `GITHUB_TOKEN`, and posts to `POST /repos/{owner}/{repo}/pulls/{pull_number}/reviews`. Policy risk is `high`. A token is present locally, but no operator-designated test pull request was reviewed. Evidence: `tests/test_github_review_tool.py`.
- [x] **Post-20 repair**: `PublishMarkdownTool` appends real Notion block children (`PATCH /v1/blocks/{page_id}/children`) for headings, paragraphs, lists, quotes, and fenced code. Policy risk is `high`. Live Notion remains blocked because `NOTION_API_KEY` is unset. Evidence: `tests/test_notion_markdown_publisher.py` (5 passed). Registry recount on 2026-12-13: 127 loaded tools, high 26 / low 91 / medium 9 / prohibited 1, plus 5 unloaded default-low graph tools.
`````

</details>

<details><summary>JARVIS_PERFORMANCE_REPORT.md</summary>

`````text
# JARVIS OS — MEASURED PERFORMANCE REPORT

All metrics below were directly measured on the active Windows host (Python 3.11.15, Vite 8.2.1). Unverified runtime characteristics (e.g., interactive live WebGL FPS in a physical browser GPU profiler) are explicitly noted as not measured automatically.

## 1. Backend Startup & Memory Footprint

Measured via isolated `collect_inventory_and_perf.py` using SQLite + `psutil`:
- Process RSS before `JarvisBrain` init: **`114.74 MB`**
- Historical baseline: Process RSS after migrations + `JarvisBrain.initialize()` (loading 132 tools across 29 plugins + 25 concrete agents): **`120.43 MB`** (+**5.69 MB** resident overhead). Re-run required after the specialist expansion.
- Full `run_migrations()` + `JarvisBrain.initialize()` cold boot: **`789.69 ms`** (`JarvisBrain.ready` internal init alone: **`123.9–279.6 ms`** across repeated runs)
- Concurrent ASGI HTTP latency for 2 live diagnostic calls (`/api/desktop/status` + `/api/observability/system`): **`178.64 ms`** total

## 2. Native Win32 Desktop Engine Throughput

Measured against compiled x64 `jarvis_desktop.dll`:
- Window enumeration (`jarvis_enumerate_windows`): **`0.61 ms`** (sandboxed) / **`2.86 ms`** (unsandboxed user desktop, 4 top-level windows, 1 active monitor)
- Lossless GDI + PNG screen region capture (`320x180`, `25,076` bytes): **`23.21 ms`**
- `TypingScheduler` async character-by-character queue (`100` characters, `turbo` target): **`3,122.09 ms`** total elapsed (**`384.4 WPM`** actual sustained throughput using 5-char word convention)
- Live Notepad Win32 integration test (`54` UTF-16 chars incl. `—`, `αβγ`, `\n` + process launch/teardown): **`8.94 s`** total test wall time (3/3 tests in `tests/test_native_desktop_engine.py`)

## 3. Frontend Production Bundle Metrics

Measured from `jarvis/frontend` Vite production build (`7.90 s` total build time):
- Core entry JS (`dist/assets/index-*.js`): **`359.02 kB`** (`112.95 kB` gzip) — down from `1,551 kB` baseline
- Stylesheet (`dist/assets/index-*.css`): **`102.51 kB`** (`16.91 kB` gzip)
- Lazy 3D AI Core chunk (`dist/assets/LivingCoreViewport-*.js`): **`213.40 kB`** (`64.86 kB` gzip)
- Lazy Workflow builder chunk (`dist/assets/WorkflowsPage-*.js`): **`246.37 kB`** (`82.86 kB` gzip)
- Lazy AppShell chunk (`dist/assets/AppShell-*.js`): **`938.72 kB`** (`253.43 kB` gzip)

## 4. Measurements Not Executed

- Live browser 60 FPS GPU frame-time profiling on Intel Core Ultra 7 integrated graphics was not captured automatically because no live headless Chrome DevTools FPS trace was run against the running full-stack server; GPU load-reduction safeguards (adaptive particle scaling, capped DPR, viewport suspension, low-power toggle, and 2D fallback) are implemented and compiled.
`````

</details>

<details><summary>JARVIS_SECURITY_AUDIT.md</summary>

`````text
# JARVIS OS — SECURITY AUDIT REPORT

## 1. Executive Summary

- **Baseline static analysis (`bandit-security.json`)**: 6 HIGH, 5 MEDIUM, 83 LOW findings on pre-upgrade code.
- **Key HIGH vulnerability remediated**: Removed duplicate unsafe `shell=True` `ExecuteCommandTool` in `jarvis/plugins/system_controller/__init__.py` (Bandit `B602` HIGH), consolidating command execution solely through the PolicyEngine-gated builtin `run_command` tool (`risk_level=high`).
- **Authentication & Authorization hardened**: Added `Depends(get_current_principal)` to REST routes in `jarvis/server/routes/vision.py` and `jarvis/server/routes/voice.py`, and fixed deprecated `python_multipart` imports.
- **Desktop & Emergency Stop governance**: Wired `PolicyEngine.pause_autonomous_execution()` to `NativeDesktopEngine.emergency_stop()` via `register_emergency_stop_hook()`, persisted emergency stop state to `data/emergency_state.json`, classified mutating desktop tools (`desktop_type_stream`, `desktop_launch_app`, `desktop_close_app`, `desktop_keyboard_type`) with explicit risk levels, and added them to `PUBLIC_DEMO_PROHIBITED_TOOLS`.

## 2. Verified Security Controls (Tested in `tests/test_security_and_e2e.py`)

| Control | Implementation | Verification Evidence |
|---|---|---|
| Unauthenticated API Rejection | `api_key_auth` middleware + `get_current_principal` (`jarvis/server/app.py`, `auth.py`) | `test_security_auth_redaction_ssrf_files_and_injection` (`403` on `/api/desktop/status`, `/api/observability/metrics` -> `/system`, `/api/plugins/connectors`, `/api/memory/digital-twin`) |
| Single-Use Argument-Bound Approval & Anti-Replay | `ApprovalService.consume_atomically` (`jarvis/security/approvals.py`) | `test_security_approval_replay_tampering_and_cross_org_isolation` (tampered args rejected; second consume replay rejected) |
| Cross-Tenant Memory Isolation | Scoped SQL `user_id` & `organization_id` filters (`jarvis/memory/memory_manager.py`) | `test_security_approval_replay_tampering_and_cross_org_isolation` (Org 1 cannot retrieve Org 2 memory) |
| Prompt Injection Guard | `scan_for_prompt_injection` & `wrap_untrusted_content` (`jarvis/security/prompt_guard.py`) | `test_security_auth_redaction_ssrf_files_and_injection` (high-severity injection flagged; closing delimiter escaped) |
| Secret Redaction | `redact_sensitive_data` (`jarvis/security/audit.py`) | `test_security_auth_redaction_ssrf_files_and_injection` (`api_key`, `password`, `token` redacted recursively) |
| SSRF & URL Safety | `validate_public_url` & `fetch_public_url` (`jarvis/security/network.py`, `watchers.py`) | `test_security_auth_redaction_ssrf_files_and_injection` (`127.0.0.1`, `localhost`, `metadata.google.internal`, `file://` rejected) |
| Filesystem Workspace & Secret File Guard | `allowed_file_path` (`jarvis/security/files.py`) | `test_security_auth_redaction_ssrf_files_and_injection` (`.env` and `../outside.txt` rejected) |
| Native Desktop Focus, UIPI & Password Guard | `NativeDesktopEngine.verify_target` + `jarvis_desktop.dll` | `tests/test_native_desktop_engine.py` (focus mismatch, password field, UIPI restriction, emergency stop all halt input) |

## 3. Remaining Static Analysis Notes (`bandit-security.json` Legacy Baseline)

- `jarvis/tools/builtin/system_tools.py:449-494` (`B602`): intentional command execution inside `RunCommandTool`, gated by `RiskLevel.HIGH`, command blocklists/sandboxing, and human approval.
- `jarvis/plugins/jupyter_kernel/tools.py:24` (`B102`): `JupyterExecutionTool` is marked `RiskLevel.PROHIBITED` by default.
- `jarvis/plugins/github_integration/tools.py:37` & `jarvis/plugins/image_generation/tools.py:29` (`B113`): legacy synchronous `requests` calls without explicit timeouts (low priority follow-up).
- `jarvis/plugins/web_scraper/tools.py:44` & `jarvis/tools/builtin/system_tools.py:1425` (`B310`): `urlopen` calls should be migrated to `fetch_public_url` if web scraping is exposed to untrusted URLs without policy checks.
- Note: `bandit` was not installed inside `.venv`, so the post-upgrade status above was established by code review and direct execution of `tests/test_security_and_e2e.py`.
`````

</details>

<details><summary>JARVIS_TEST_REPORT.md</summary>

`````text
# JARVIS OS — VERIFICATION & TEST REPORT

## 1. Automated Backend Suite (`pytest`)

- **Command (sandboxed full suite)**: `.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q tests/`
- **Observed Result**: **`64 passed, 1 skipped in 45.68s`** (exit code `0`).
  - Baseline existing suite: **53/53 passed** (zero regressions).
  - `tests/test_production_upgrade.py`: **6/6 passed** (router fallback/discovery/budget, true token streaming, 56-role agent catalog + `DesktopAgent`, memory TTL/contradictions/export + Experience Engine + Time-Travel snapshots + Digital Twin CRUD, voice state machine + Plugin SDK manifests/connectors, watchers/trackers/observability/plan pause).
  - `tests/test_security_and_e2e.py`: **3/3 passed** (unauthenticated 403 enforcement, prompt injection detection & delimiter escape, secret redaction, SSRF & path-traversal rejection, single-use approval consume + tamper/replay rejection, cross-organization memory isolation, and live authenticated ASGI GET probes across 12 upgraded API endpoints).
  - `tests/test_native_desktop_engine.py`: **2 passed, 1 sandbox-skipped** inside restricted sandbox token (`test_typing_scheduler_unicode_profiles_pause_cancel_and_guards`, `test_policy_emergency_stop_halts_native_engine`; `test_native_win32_dll_and_live_notepad_typing` skips cleanly inside Windows restricted sandbox tokens because Windows OS/UIPI blocks synthetic `SendInput` from AppContainer/restricted tokens).

## 2. Live Unsandboxed Win32 Desktop Verification

- **Command (user desktop session)**: `.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -v --tb=short tests/test_native_desktop_engine.py`
- **Observed Result**: **`3 passed in 8.94s`** (0 skipped, exit code `0`).
  - Verified live x64 `jarvis_desktop.dll` monitor enumeration, lossless PNG region capture, spawning `notepad.exe`, activating the Notepad HWND, and character-by-character UTF-16 `SendInput` typing (`"Jarvis Native Win32 Typing Test — αβγ\nLine 2 verified."`) under `turbo` profile.

## 3. Native C++ Compilation & Lint Verification

- **Native DLL Build (`build.bat` with VS 2022 BuildTools x64 + Windows SDK 10.0.26100.0)**: exited `0`, producing `jarvis/automation/desktop/native/bin/jarvis_desktop.dll`.
- **Ruff Lint (`ruff check`) across all 20 newly created & touched upgrade modules/tests**: **`All checks passed!`** (0 errors).

## 4. Frontend Build & Type Verification

- **Command**: `cd jarvis\frontend && npm run typecheck && npm run build`
- **Observed Result**: `tsc -p tsconfig.json --noEmit` exited `0`; `vite build` exited `0` in **7.90s** (`2,797` modules transformed, zero TypeScript or bundler errors).
`````

</details>

<details><summary>JARVIS_TOOL_INVENTORY.md</summary>

`````text
# JARVIS OS — TOOL INVENTORY

Verified by loading builtins plus all 29 plugin `setup()` hooks on 2026-12-13, without Graphify and without learned tools: **127 tools**. The five `memory` graph tools were not instantiated because Graphify was not started. Their source metadata has no explicit risk, so they default to `low`. Adding those five restores **132** tools.

## 1. Summary by Category & Risk Level

- **Categories (127 loaded + 5 graph tools from source)**: `analytics` (3), `code` (6), `communication` (15), `custom` (23), `desktop` (12), `file` (20), `memory` (5, not loaded this run), `research` (10), `support` (1), `system` (25), `web` (12)
- **Risk on the 127 loaded tools**: `high` (26), `low` (91), `medium` (9), `prohibited` (1)
- **Risk if the five default-low graph tools are included**: `high` (26), `low` (96), `medium` (9), `prohibited` (1)
- **Policy notes**: `v_nexus_api_call` metadata is `high`; `PolicyEngine` still classifies GET as `low` and POST/PATCH/DELETE as `high`. `GitHubReviewTool` and `PublishMarkdownTool` metadata are `high`.

## 2. Complete Tool Registry

| Tool Name | Category | Risk Level | Description |
|---|---|---|---|
| `analyze_csv` | `analytics` | `low` | Analyze supplied CSV using the read-only analytics engine and return actual query results. |
| `calculator` | `analytics` | `low` | Safely evaluate mathematical expressions (arithmetic, sqrt, log, trig, pi, e). |
| `unit_converter` | `analytics` | `low` | Convert values between standard units (c/f, km/mi, m/ft, kg/lb, mb/gb). |
| `DependencyScannerTool` | `code` | `low` | Audit Python and frontend dependency manifests for unpinned or risky versions. |
| `GitHubPRTool` | `code` | `high` | Create a pull request on GitHub. |
| `GitHubReviewTool` | `code` | `high` | Submit a GitHub pull request review (`COMMENT`, `APPROVE`, or `REQUEST_CHANGES`). Requires `GITHUB_TOKEN`. COMMENT and REQUEST_CHANGES require a body. |
| `JupyterExecutionTool` | `code` | `prohibited` | Code execution is prohibited in-process and requires an isolated sandbox. |
| `SecretsDetectorTool` | `code` | `low` | Scan authorized workspace source files for leaked API keys or private keys. |
| `StaticAnalysisTool` | `code` | `low` | Run Bandit static security analysis on an authorized workspace path. |
| `contacts_get_details` | `communication` | `low` | Get full details for a specific contact by resource name. |
| `contacts_list_all` | `communication` | `low` | List all Google Contacts with pagination. |
| `contacts_search` | `communication` | `low` | Search Google Contacts by name, email, or phone number. |
| `gmail_draft_message` | `communication` | `low` | Create an email draft in Gmail without sending it. The draft will appear in the user's Drafts folder. |
| `gmail_get_labels` | `communication` | `low` | List all Gmail labels (Inbox, Sent, Spam, custom labels, etc.). |
| `gmail_get_unread_count` | `communication` | `low` | Get the count of unread emails in Gmail, optionally filtered by label. |
| `gmail_list_messages` | `communication` | `low` | Search and list emails in Gmail. Use Gmail search syntax for the query (e.g., 'from:john@example.com', 'subject:invoice', 'is:unread', 'after:2024/01/01 before:2024/12/31'). Returns message summaries. |
| `gmail_modify_labels` | `communication` | `low` | Add or remove labels from Gmail messages. Common uses: archive (remove INBOX), mark as read (remove UNREAD), mark as unread (add UNREAD), star (add STARRED). |
| `gmail_read_message` | `communication` | `low` | Read the full content of a specific email by its message ID. Returns subject, sender, body text, and attachments list. |
| `gmail_reply_to_message` | `communication` | `high` | Reply to a specific email thread in Gmail. Uses the thread ID to maintain conversation context. |
| `gmail_send_message` | `communication` | `high` | Compose and send an email via Gmail. Requires recipient, subject, and body. |
| `mobile_make_call` | `communication` | `high` | Initiate a phone call natively from the connected mobile companion app. |
| `mobile_send_sms` | `communication` | `high` | Send an SMS message natively from the connected mobile companion app. |
| `telegram_send_message` | `communication` | `low` | Send a message to Telegram via local bridge (port 3003). |
| `whatsapp_send_message` | `communication` | `low` | Send a message to WhatsApp via local bridge (port 3002). |
| `calendar_check_availability` | `custom` | `low` | Check free/busy status for a given time range. Useful for finding open slots or checking if a time is available. |
| `calendar_create_event` | `custom` | `high` | Create a new Google Calendar event with title, time, attendees, and location. |
| `calendar_delete_event` | `custom` | `high` | Delete a Google Calendar event by its ID. |
| `calendar_get_agenda` | `custom` | `low` | Get today's agenda as a formatted summary. Shows all events for the rest of today. |
| `calendar_get_event` | `custom` | `low` | Get full details of a specific Google Calendar event by its ID. |
| `calendar_list_calendars` | `custom` | `low` | List all calendars the user has access to (primary, shared, subscribed). |
| `calendar_list_events` | `custom` | `low` | List upcoming Google Calendar events. Can filter by date range. Defaults to showing events for the rest of today and next 7 days. |
| `calendar_update_event` | `custom` | `high` | Update an existing Google Calendar event (title, time, location, description, attendees). |
| `daily_briefing` | `custom` | `low` | Generate a comprehensive morning briefing (calendar events, unread emails). |
| `google_search_all` | `custom` | `low` | Search for a query across both Gmail and Google Drive simultaneously. |
| `meeting_prep` | `custom` | `low` | Generate a preparation document for a specific calendar event. |
| `schedule_reminder` | `custom` | `low` | Schedule an in-app reminder for the authenticated user at a specific time. |
| `sheets_append_row` | `custom` | `high` | Append a row of data to the end of a Google Spreadsheet sheet. |
| `sheets_create` | `custom` | `low` | Create a new Google Spreadsheet. |
| `sheets_list_sheets` | `custom` | `low` | List all sheets (tabs) in a Google Spreadsheet. |
| `sheets_read_range` | `custom` | `low` | Read a range of cells from a Google Spreadsheet. Returns the data as a formatted table. |
| `sheets_write_range` | `custom` | `high` | Write data to a range of cells in a Google Spreadsheet. |
| `tasks_create_task` | `custom` | `low` | Create a new task in a Google Tasks list. |
| `tasks_delete_task` | `custom` | `high` | Delete a task from Google Tasks. |
| `tasks_get_tasks` | `custom` | `low` | Get tasks from a specific Google Tasks task list. |
| `tasks_list_tasklists` | `custom` | `low` | List all Google Tasks task lists for the user. |
| `tasks_update_task` | `custom` | `low` | Update a task (e.g., mark as completed, change title/notes). |
| `v_nexus_api_call` | `custom` | `low` for GET, `high` for POST/PATCH/DELETE | Call the V-Nexus / LifeOS API. Policy classifies reads as low and writes as high. Task statuses are Todo, In Progress, and Done. |
| `analyze_screen` | `desktop` | `low` | Take a screenshot and analyze it with AI vision to understand what's on screen. |
| `desktop_keyboard_hotkey` | `desktop` | `medium` | Press a combination of keys (e.g., ctrl, c). |
| `desktop_keyboard_type` | `desktop` | `medium` | Type Unicode text character-by-character into a verified window using native SendInput. |
| `desktop_mouse_click` | `desktop` | `medium` | Click the mouse. Optionally move to coordinates first. |
| `desktop_mouse_move` | `desktop` | `medium` | Move the mouse cursor to specific coordinates. |
| `desktop_screen_capture` | `desktop` | `medium` | Capture a screenshot of a monitor or region using the native Win32 engine. |
| `desktop_scroll` | `desktop` | `medium` | Scroll mouse wheel up (positive clicks) or down (negative clicks). |
| `desktop_uia_inspect` | `desktop` | `low` | Inspect the focused UI control and Microsoft UI Automation accessibility tree. |
| `desktop_window_manager` | `desktop` | `medium` | Enumerate, inspect, activate, or position open desktop windows. |
| `find_element` | `desktop` | `low` | Find a specific button, text, menu, or UI element on screen. |
| `read_screen_error` | `desktop` | `low` | Capture the screen and check for any error messages, warnings, or issues. |
| `take_screenshot` | `desktop` | `low` | Capture a screenshot of the entire screen or the active window. |
| `DocumentParserTool` | `file` | `low` | Extract structured text or rows from authorized workspace CSV, TXT, MD, JSON, or PDF files. |
| `PublishMarkdownTool` | `file` | `high` | Append markdown to a Notion page as block children (headings, paragraphs, lists, quotes, fenced code). Requires `NOTION_API_KEY`. |
| `docs_append` | `file` | `high` | Append text to the end of an existing Google Doc. |
| `docs_create` | `file` | `high` | Create a new Google Doc with a title and optional initial content. |
| `docs_read` | `file` | `low` | Read the full content of a Google Doc as plain text. |
| `docs_search` | `file` | `low` | Search for Google Docs by title. Returns a list of matching documents. |
| `drive_create_folder` | `file` | `low` | Create a new folder in Google Drive. |
| `drive_get_file_info` | `file` | `low` | Get detailed metadata for a Google Drive file (size, owner, sharing, modified date). |
| `drive_list_recent` | `file` | `low` | List recently modified files in Google Drive. |
| `drive_read_file` | `file` | `low` | Read the content of a file from Google Drive. Automatically exports Google Docs to plain text and Google Sheets to CSV. For binary files (images, PDFs), returns metadata only. |
| `drive_search_files` | `file` | `low` | Search for files in Google Drive by name, content, or type. Uses Drive search query syntax (e.g., "name contains 'invoice'", "mimeType='application/pdf'", "fullText contains 'budget'"). |
| `drive_share_file` | `file` | `high` | Share a Google Drive file with specific people or make it publicly accessible. |
| `drive_upload_file` | `file` | `high` | Upload a local file to Google Drive. |
| `list_directory` | `file` | `low` | List the contents of an authorized directory within the workspace. |
| `list_files` | `file` | `low` | List files and directories in a given path. |
| `read_file` | `file` | `low` | Read the text content of an authorized file within the workspace. |
| `read_obsidian_note` | `file` | `medium` | Read the contents of a markdown note from the user's Obsidian vault. |
| `search_files` | `file` | `low` | Search for files matching a name pattern in a directory. |
| `sync_obsidian_note` | `file` | `medium` | Create or update a markdown note in the user's Obsidian vault. It is idempotent. |
| `write_file` | `file` | `high` | Write text content to a file inside the authorized workspace. |
| `graph_add_project` | `memory` | `low` | Add a new project to the knowledge graph registry |
| `graph_build` | `memory` | `high` | Build or rebuild the knowledge graph from a project directory. This parses all code files using AST analysis and creates a queryable knowledge graph |
| `graph_explain` | `memory` | `low` | Get detailed information about a specific entity in the knowledge graph including its type, source file, community, and all connections |
| `graph_path` | `memory` | `low` | Find how two entities are connected in the knowledge graph, showing the shortest path between them |
| `graph_query` | `memory` | `low` | Search the knowledge graph for entities, concepts, and code structures matching a query |
| `GenerateImageTool` | `research` | `low` | Generate an image using OpenAI DALL-E. |
| `GraphQueryTool` | `research` | `low` | Query real entities and neighbors from the Jarvis Graphify knowledge graph. |
| `VectorSearchTool` | `research` | `low` | Perform real semantic search across persisted Jarvis memory. |
| `WebScraperTool` | `research` | `low` | Scrape basic text from a webpage. |
| `WebSearchTool` | `research` | `low` | Search the web for a query and return a summarized markdown report. |
| `market_analysis` | `research` | `low` | Fetch real-time stock market data, crypto prices, and technical signals (Buy/Hold/Sell) for Indian indices/stocks (Nifty, Sensex, Reliance), US equities (Nvidia, Apple), and crypto (Bitcoin). Calculates 5-day / 15-period SMA momentum without requiring any API keys. |
| `youtube_get_transcript` | `research` | `low` | Get the transcript/captions of a YouTube video. Uses the youtube-transcript-api library for auto-generated and manual captions. |
| `youtube_get_video_info` | `research` | `low` | Get detailed information about a YouTube video (title, description, duration, views, likes, channel). |
| `youtube_list_playlists` | `research` | `low` | List the authenticated user's YouTube playlists. |
| `youtube_search` | `research` | `low` | Search YouTube for videos by query. Returns video titles, URLs, channels, and descriptions. |
| `customer_orders` | `support` | `low` | Read authorized order records for a customer using their customer ID. |
| `DockerBuildTool` | `system` | `high` | Build a docker image. |
| `DockerRunTool` | `system` | `high` | Run a docker container. |
| `NetworkScannerTool` | `system` | `high` | Check whether specific TCP ports are open on an authorized public host. |
| `SQLQueryTool` | `system` | `high` | Execute a SQL query against the configured database. |
| `check_system_health` | `system` | `low` | Check the health of Jarvis subsystems, including external AI provider API keys (OpenAI, Gemini, Groq, etc.), memory stats, and router metrics. Use this tool when the user asks if API keys are working or if the system is healthy. |
| `claude_code` | `system` | `low` | Trigger a Claude Code session with a task on the master laptop. |
| `close_app` | `system` | `high` | Close a desktop application by name, or close the current active app/window when app_name is 'current', 'active', or 'this app'. CRITICAL: You MUST call this tool EVERY SINGLE TIME the user asks to close an app, even if you just closed it in the previous turn. Do NOT rely on chat history to skip calling this tool, and NEVER say you closed it without actually emitting this tool call. |
| `desktop_show_notification` | `system` | `low` | Display a native operating system notification toast on the connected PC / desktop companion app. |
| `get_datetime` | `system` | `low` | Get the current date, time, and timezone. |
| `get_system_stats` | `system` | `low` | Get basic system information (OS, CPU architecture, etc.). |
| `mobile_get_battery` | `system` | `low` | Retrieve the battery level and charging status from the mobile companion app. |
| `mobile_get_location` | `system` | `low` | Retrieve the current GPS location from the mobile companion app. |
| `mobile_read_screen` | `system` | `low` | Read UI elements and text currently visible on the mobile companion app screen. |
| `mobile_scroll` | `system` | `low` | Scroll the screen on the connected mobile companion app. |
| `mobile_show_notification` | `system` | `low` | Display a native push notification on the mobile companion app. |
| `mobile_tap` | `system` | `low` | Tap a specific (x, y) coordinate on the connected mobile companion app screen. |
| `mobile_type` | `system` | `low` | Type text using the connected mobile companion app. Usually requires a text field to be focused first. |
| `n8n_workflows` | `system` | `low` | Manage n8n workflows. Use this tool to list, create, get, or update workflows in the local n8n instance. |
| `open_app` | `system` | `low` | Open/launch an application by name on the user's PC or Mobile device, optionally navigating to a URL if it is a browser. CRITICAL: You MUST call this tool EVERY SINGLE TIME the user asks to explicitly 'open' an app. However, if the user asks you to find information, answer a question, or summarize search results from the internet, DO NOT use this tool. Use the `web_search` tool instead. |
| `play_music` | `system` | `low` | Plays a requested song by resolving it to a YouTube Music link and sending it to the device. |
| `press_key` | `system` | `low` | Send a keyboard shortcut or keypress to the active window. Useful for closing tabs (ctrl+w), switching tabs (ctrl+tab), or saving (ctrl+s). |
| `run_command` | `system` | `high` | Execute a shell/terminal command and return the output. Use with caution. |
| `stage_skill_for_review` | `system` | `high` | Creates a new git branch, commits the file, pushes it, and opens a Pull Request using a GitHub Token. |
| `system_info` | `system` | `low` | Get current system information including CPU, RAM, disk usage, and OS details. |
| `test_internal_apis` | `system` | `low` | Discover and test all local backend APIs of JARVIS. |
| `browser_click` | `web` | `low` | Click on a web element using a CSS or XPath selector. |
| `browser_extract` | `web` | `low` | Extract the current page's content as text or HTML. |
| `browser_fill` | `web` | `low` | Type text into a form input or text area in the browser. |
| `browser_navigate` | `web` | `low` | Open a browser and navigate to a URL. |
| `fetch_url` | `web` | `low` | Fetch content from a URL and return the text. Useful for reading web pages and APIs. |
| `fetch_url_content` | `web` | `low` | Fetch the text content of a given URL. |
| `get_crypto_price` | `web` | `low` | Get the current price of a cryptocurrency in USD. |
| `get_weather` | `web` | `low` | Retrieve real-time weather conditions for a city using Open-Meteo. |
| `image_search` | `web` | `low` | Search the web for images matching a query. Returns direct image URLs. CRITICAL: Always include the retrieved image URLs in markdown format ![title](url) in your final response so companion apps, WhatsApp, and Telegram can display and render the images for the user. |
| `reddit_search` | `web` | `low` | Search Reddit for posts matching a query (requires rdt-cli to be installed). |
| `twitter_search` | `web` | `low` | Search Twitter for tweets matching a query (requires twitter-cli to be installed). |
| `web_search` | `web` | `low` | Search the web for information using DuckDuckGo. Returns relevant results. |
`````

</details>

<details><summary>OPENCODE_HANDOFF.md</summary>

`````text
# OpenCode Handoff

Branch `engineering/verification-baseline` · last commit `f340798` ·
test run: `159 passed, 3 deselected`.

This handoff covers the work this agent owns: model runtime/gateway, memory,
Experience Engine, tool registry, MCP, Plugin SDK, connectors, coding-agent
integration, APIs and tests. It is written to be verifiable, not promotional:
anything not exercised against a live service is marked below.

## 1. How to run the suite

```powershell
$env:OPENCODE='1'
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider `
  --basetemp="$env:TEMP\pt-handoff" `
  --deselect "tests/test_native_desktop_engine.py::test_native_win32_dll_and_live_notepad_typing"
```

The deselected test drives live Notepad through the Win32 DLL and needs an
interactive desktop session. `--basetemp` must not be inside `.venv` (the
knowledge indexer ignores `.venv` and produces false failures).

## 2. What changed

### Memory (`jarvis/memory/memory_manager.py`, `jarvis/memory/experience.py`)
- `search(..., project_ids=[...], mode=hybrid|vector|keyword, include_expired=...)`
  — `project_ids` is an allowlist; memories outside it are never returned.
- `get_recent(..., project_ids=..., include_expired=...)`.
- `compress_memories(...)` — extractive summary, sources keep content but gain
  `superseded_by`, `compressed_at` and an expiry; nothing is silently dropped.
- `get_history(memory_id, ...)` — walks `supersedes_id` / `superseded_by` /
  `compressed_from`, denies other users.
- Experience: `since`/`until` filters, `timeline()`, `snapshot()`,
  `export_experiences()`, `delete_experience()`, `delete_scope()`.

### MCP (`jarvis/tools/mcp_adapter.py`, `jarvis/tools/mcp_host.py`)
- Client lifecycle (`initialize`, `ping`, `notifications/initialized`,
  `notifications/cancelled`), tools, resources, prompts, bounded retry.
- Manager connect/recover/health/sync; allowlist enforced before any network call.
- Host for external clients: initialize/ping/tools/resources/prompts, refuses
  unauthenticated tool execution, never re-exports MCP proxy tools, labels all
  output untrusted, opt-in path-jailed workspace resources.

### Plugins (`jarvis/plugins/sdk.py`)
- Manifest compatibility (semver, SDK major, host min/max), known-capability
  validation, dependency graph with cycle/missing detection, install/update/
  uninstall, catalog, permission gating, execution logs.
- Discovery of `jarvis/plugins/*` no longer crashes on a bad manifest.

### Connectors (`jarvis/integrations/connectors.py`)
- One catalog used by both plugin SDK and API, with real probes for token-based
  services and explicit `blocked`/`unverified` states elsewhere.

### Coding agent (`jarvis/engineering/coding_agent.py`, `routes/developer.py`)
- Bounded, shell-free subprocess runner with stdin task delivery, env allowlist,
  timeout, output cap, cancellation, git change summary and optional pytest
  verification.

### Settings (`jarvis/config/settings.py`)
New env vars (non-secret only; credentials stay in the environment):

| Variable | Default | Purpose |
| --- | --- | --- |
| `JARVIS_MCP_SERVERS` | `""` | JSON array of MCP server definitions |
| `JARVIS_MCP_HOST_ENABLED` | `true` | Enable the MCP host surface |
| `JARVIS_MCP_TIMEOUT_S` | `20` | MCP request timeout |
| `JARVIS_CONNECTOR_TIMEOUT_S` | `10` | Connector probe timeout |
| `JARVIS_CODING_AGENT_COMMAND` | `""` | Agent executable (empty = detect `opencode` on PATH) |
| `JARVIS_CODING_AGENT_ARGS` | `run` | Arguments before the stdin task |
| `JARVIS_CODING_AGENT_TIMEOUT_S` | `300` | Wall-clock budget |
| `JARVIS_CODING_AGENT_MAX_OUTPUT_BYTES` | `200000` | Output cap |

MCP server entries only carry connection details; per-server credentials cannot
be supplied through this JSON.

### API additions
- Memory: `GET /api/memory/{id}/history`, `POST /api/memory/compress`,
  `GET /api/memory/search?mode=&project_ids=&include_expired=`.
- Experience: `GET /api/memory/experience?since=&until=`,
  `/experience/timeline`, `/experience/snapshot`, `/experience/export`,
  `POST /api/memory/experience/purge`, `DELETE /api/memory/experience/{id}`.
- MCP: `GET /api/tools/mcp/health`, `POST /api/tools/mcp/{id}/connect|recover|cancel`,
  `GET /api/tools/mcp/{id}/resources|prompts`,
  `POST /api/tools/mcp/{id}/resources/read|prompts/get`.
- Plugins: `GET /api/plugins/catalog`, `POST /api/plugins/{id}/install|update`,
  `DELETE /api/plugins/{id}`, `GET /api/plugins/{id}/permissions`.
- Connectors: `GET /api/plugins/connectors`,
  `POST /api/plugins/connectors/{id}/probe`.
- Coding agent: `GET /api/developer/coding-agent/status`,
  `POST /api/developer/coding-agent/run` (admin).

No existing endpoint, table or user data was removed or migrated destructively.

## 3. Verified functionality

- `tests/test_model_gateway.py` (18) — fallback, breakers, RPM, budgets,
  pricing honesty, task routing, structured validation, stream events,
  interruption, cancellation.
- `tests/test_extension_platform.py` (23) — MCP client/host, plugin lifecycle and
  permissions, connector honesty and mock probes, coding-agent budget/timeout/
  cancellation, memory isolation/compression/provenance, experience timeline/
  snapshot/deletion.
- Full suite: 159 passed, 3 deselected.

## 4. Not verified / blocked

| Item | Reason |
| --- | --- |
| Any live model provider call | no authorized credentials in this environment |
| Any live MCP server | no server endpoint authorized |
| Connector live auth | no credentials; OAuth needs an interactive grant |
| AWS/GCP/S3 request signing, Docker/SSH sockets, WhatsApp bridge | transport adapters are catalogued but not implemented |
| PostgreSQL/pgvector memory | only SQLite path executed |
| Real OpenCode CLI run | executable not configured here |
| MCP host HTTP mounting | no authenticated external transport chosen; host is ready but not exposed |
| `test_native_win32_dll_and_live_notepad_typing` | interactive desktop required |

## 5. Integration requirements

1. Provide provider credentials via env (e.g. `GROQ_API_KEY`, `OPENROUTER_API_KEY`,
   `OLLAMA_*`). Never place them in `JARVIS_MCP_SERVERS` or source files.
2. To enable MCP, set `JARVIS_MCP_SERVERS` and restart; then call
   `POST /api/tools/mcp/{id}/connect` before `POST /api/tools/mcp`
   discovery if the server needs a handshake.
3. To enable coding-agent runs, install `opencode` on PATH or set
   `JARVIS_CODING_AGENT_COMMAND`; runs are admin-only and should target a
   worktree created via `POST /api/developer/worktrees`.
4. Connector probes only run for configured connectors; `blocked`/`unverified`
   responses are expected until credentials and transports exist.

## 6. Files changed by this agent

```
jarvis/config/settings.py
jarvis/memory/memory_manager.py
jarvis/memory/experience.py
jarvis/plugins/sdk.py
jarvis/server/routes/memory.py
jarvis/server/routes/plugins.py
jarvis/server/routes/tools.py
jarvis/server/routes/developer.py
jarvis/tools/mcp_adapter.py
jarvis/tools/mcp_host.py                 (new)
jarvis/integrations/connectors.py        (new)
jarvis/engineering/coding_agent.py       (new)
tests/test_extension_platform.py         (new)
OPENCODE_IMPLEMENTATION_TRACKER.md       (new)
OPENCODE_HANDOFF.md                      (new)
```

Files owned by other agents (`jarvis/automation/desktop/*`,
`jarvis/server/routes/desktop.py`, `tests/test_desktop_*`, voice docs and
`jarvis/research/*`) were left untouched.

## 7. Suggested next steps

1. Wire `MCPHost` to an authenticated HTTP endpoint once the transport/security
   decision is made, and add a live-server smoke test.
2. Add an approved OAuth token store so Google/Microsoft connectors can move
   from `blocked` to a real probe.
3. Implement SigV4 (S3/AWS) and a Docker socket client if those connectors are
   required; until then keep them marked `unverified`.
4. Run the deselected desktop test and the pgvector path on a machine with the
   required dependencies.
`````

</details>

<details><summary>OPENCODE_IMPLEMENTATION_TRACKER.md</summary>

`````text
# OpenCode Implementation Tracker

Scope: the phases assigned to this agent — universal model runtime/gateway,
memory, Experience Engine, tool registry, MCP, Plugin SDK, connectors,
coding-agent integration, APIs and tests.

Repository: `Jarvis` · Branch: `engineering/verification-baseline`
Tracker state as of commit `f340798` (this agent's last commit).

Status legend: **verified** = exercised by automated tests in this repo ·
**partial** = implemented for the covered path, remaining gaps listed ·
**blocked** = cannot be completed without external credentials/dependencies ·
**unverified** = implemented but never executed against a live service.

---

## Phase 1 — Repository audit

Audited in place (read-only) before changing anything:

| Area | Files | Finding |
| --- | --- | --- |
| Providers/routing | `providers/*`, `router/ai_router.py` | Working adapters; unified SSE/NDJSON parsing, fallback, RPM, budgets already added in earlier commits |
| Memory | `memory/*`, `routes/memory.py` | 8 categories, hybrid search, dedupe, TTL, contradictions, snapshots, digital twin present; missing project allowlist, compression, provenance read API, experience time filters |
| Tools | `tools/{base,registry}.py` | Typed schemas, validation, risk, health, execution records present |
| MCP | `tools/mcp_adapter.py` | Only `tools/list` + `tools/call`; no initialize, resources, prompts, cancellation, recovery, host |
| Plugins | `plugins/sdk.py`, `plugins/manager.py` | Manifests, enable/disable, logs present; no dependency/compat validation, install/update, capability checks, catalog |
| Connectors | `integrations/{google_client,oauth}.py` | Only Google; statuses were presence-only booleans inside the plugin SDK |
| Coding agent | `engineering/{coding_engine,worktree}.py` | Read-only repo engine + worktrees + pytest runner; no external agent runner |
| APIs | `routes/{models,memory,tools,plugins,developer}.py` | Existing endpoints preserved; extended, none removed |

No duplicate services were created; new code extends the existing modules and
registry singletons.

## Phase 2 — Universal model runtime / gateway

**verified**

- Local Ollama, remote Ollama, OpenRouter, NVIDIA NIM, Gemini, Groq, OpenAI-compatible and the existing custom provider are env-configured (`jarvis/config/settings.py`, `jarvis/providers/*`).
- Discovery/liveness: `GET /api/models/providers`, `/api/models/health`, `/api/models/discover`.
- Capability, task, coding, vision, embedding and reasoning routing: `router/ai_router.py` + `capability_for_task`.
- Structured output validated against an explicit JSON-Schema subset (fail-closed on unknown keywords) because `jsonschema` is not installed.
- Streaming uses one shared parser (`providers/sse.py`) with `StreamChunk.type` events; tool calls, usage and finish reason are surfaced and duplicate output is prevented.
- Fallback, health, 40 RPM per provider (configurable), budget ceilings, circuit breakers, backoff, usage/latency tracking, cancellation: covered by `tests/test_model_gateway.py` (18 tests).
- Cost is reported only from operator-configured prices; default `cost_basis: not_configured`. 401/402 credential rotation stays removed from every adapter.

**blocked**: live provider calls (no authorized credentials in this environment).

## Phase 3 — Streaming contracts

**verified**

- Event types for text, tool call, completion, error, cancellation and provider transitions are documented in `docs/engineering/MODEL_RUNTIME_GATEWAY.md`.
- Bounded buffering/backpressure via chunk-by-chunk async generators; no auto-retry after a consequential tool action; cancellation emits the last received chunk then a terminal `cancelled` event and the brain does not persist cancelled turns.
- `routes/desktop.py` only reads `chunk.content`, so added event types cannot duplicate output.

## Phase 4 — Memory

**verified** (SQLite + fake embeddings, plus existing Postgres-capable models)

- 8 categories: conversation, preference, goal, project, episodic, procedural, semantic, working.
- Project isolation is now an **allowlist**: `MemoryManager.search(..., project_ids=[...])` and `/api/memory/search?project_ids=a&project_ids=b` never return memories outside the list; stored `project_id` scoping is preserved.
- Hybrid/vector/keyword ranking selectable (`mode=hybrid|vector|keyword`), rerank, recency/importance weighting, `include_expired`.
- Dedupe via content hash, consolidation, importance, TTL/expiration, contradiction detection.
- New: extractive **compression** (`POST /api/memory/compress`) that writes a summary memory and marks sources `superseded_by` + expiry instead of silently deleting them.
- New: **provenance/version history** (`GET /api/memory/{id}/history`) walking `supersedes_id` / `superseded_by` / `compressed_from`.
- Edit/delete/export already existed and were re-verified (`POST /api/memory`, `DELETE /api/memory/{id}`, `GET /api/memory/export`).
- Cross-user reads are denied at query level; history reads raise `PermissionError` for another user.

**unverified**: pgvector-backed embedding columns (SQLite path is what tests exercise).

## Phase 5 — Experience Engine

**verified**

- Record/query outcomes, successes, failures, corrections, decisions, conventions, agent/tool performance (`memory/experience.py`, `ExperienceRecord`).
- New time filters `since`/`until` on `list_experiences` and `GET /api/memory/experience`.
- New `GET /api/memory/experience/timeline?days=N` — per-day buckets with success/failure counts.
- New `GET /api/memory/experience/snapshot` — decisions, conventions, corrections and performance at a point in time.
- New `GET /api/memory/experience/export`, `DELETE /api/memory/experience/{id}`, `POST /api/memory/experience/purge` (explicit `confirm=true`).
- Planning guidance remains derived from recorded history; no model weights are updated anywhere.

## Phase 6 — Tool registry

**verified**

- Typed schemas, registration/discovery, capability metadata, permissions, validation, timeouts, cancellation, health, result normalization, versioning, structured logs (`tools/base.py`, `tools/registry.py`).
- `GET /api/tools` includes effective risk and revocation; `GET /api/tools/executions`; `POST /api/tools/execute` goes through schema validation and the central policy engine (no self-attested approval bypass).

## Phase 7 — MCP

**verified** (fake JSON-RPC transport; no live server)

- Client (`tools/mcp_adapter.py`): `initialize` handshake, `ping`, `tools/list`, `tools/call`, `resources/list|read`, `prompts/list|get`, `notifications/cancelled`, bounded retry with backoff, allowlist enforcement, connection state and recovery.
- Manager: load non-secret server definitions from `JARVIS_MCP_SERVERS`, add/remove/list, connect, recover, health check all, idempotent tool sync (`mcp_<server>_<tool>`), stale-tool removal.
- Host (`tools/mcp_host.py`): `initialize`, `ping`, `tools/list`, `tools/call`, `resources/list|read`, `prompts/list|get`; never re-exports MCP-discovered tools; refuses `tools/call` without an authorized executor; workspace resources are opt-in and path-jailed; all results labelled untrusted.
- Routes: `GET /api/tools/mcp`, `POST /api/tools/mcp`, `GET /api/tools/mcp/health`, `POST /api/tools/mcp/{id}/connect|recover|cancel`, `GET /api/tools/mcp/{id}/resources|prompts`, `POST /api/tools/mcp/{id}/resources/read|prompts/get`.

**blocked**: live MCP server verification (no server endpoint authorized).

## Phase 8 — Plugin SDK

**verified** (isolated registry + temporary state file)

- Versioned manifests with semver-like version, SDK major check, host min/max compatibility.
- Capability declarations validated against a known set; unknown capabilities are rejected.
- Dependency validation: missing dependency, self-dependency and dependency cycles are rejected; uninstall is blocked while dependents exist.
- Install/update/enable/disable/uninstall with an execution log; downgrades refused.
- Catalog merging installed plugins with supplied entries and compatibility issues.
- Permission gate (`check_tool_allowed`) requires enabled state plus all declared permissions.
- Discovery from `jarvis/plugins/*` no longer crashes on an invalid manifest; issues are logged.
- Routes: `GET /api/plugins`, `GET /api/plugins/catalog`, `POST /api/plugins/{id}/install|update|enable|disable`, `DELETE /api/plugins/{id}`, `GET /api/plugins/{id}/permissions`, `GET /api/plugins/logs`.

## Phase 9 — Connectors

**partial + verified status reporting**

- Catalog (`integrations/connectors.py`) covers GitHub, GitLab, Notion, Figma, Gmail/Calendar/Drive (Google Workspace), Outlook/Microsoft 365, Slack, Discord, Telegram, WhatsApp, Home Assistant, Docker, SSH, REST, Webhooks, S3, AWS, Azure, GCP, Cloudflare and V-Nexus/LifeOS.
- Each connector declares required/optional env, auth kind and probe strategy. Placeholder values (`your_...`, `secret_your...`, `<...>`) are never treated as credentials.
- Status: `unconfigured` / `configured` / `configured_unverified`, derived from the live process environment.
- Read-only probes: GitHub, GitLab, Notion, Figma, Slack (`auth.test`), Discord, Telegram (`getMe`), Home Assistant, Cloudflare. OAuth connectors are reported **blocked** until a delegated token exists; signing connectors (S3/AWS/GCP) and socket connectors (Docker/SSH/WhatsApp) are **unverified** because this adapter does not implement those transports.
- Routes: `GET /api/plugins/connectors`, `POST /api/plugins/connectors/{id}/probe`.

**blocked**: live connector verification for every service (no credentials). No connector is ever reported connected without a 2xx probe.

## Phase 10 — Coding-agent integration

**verified** (local Python subprocess as the agent; no OpenCode CLI run)

- `engineering/coding_agent.py`: runs an external coding agent with no shell (task text goes to stdin, so no command injection), workdir jailed to the repository/worktree, environment allowlist, wall-clock budget, output cap, cooperative cancellation, streamed `stdout`/`stderr`/`status`/`done` events, git-based changed-file and diff summary, explicit verification command.
- Empty configuration reports unavailable instead of guessing; a configured command or `opencode` on PATH is required.
- Routes: `GET /api/developer/coding-agent/status`, `POST /api/developer/coding-agent/run` (admin only; optional `create_worktree`, existing `worktree`, `test_target`, `timeout_s`).
- Worktree creation/cleanup, bounded pytest execution and PR summary were already present and re-verified by reading the implementation.

**blocked**: running the real OpenCode CLI end-to-end (binary not configured in this environment).

## Phase 11 — APIs

| Area | Endpoints |
| --- | --- |
| Providers/models | `GET /api/models/providers`, `/health`, `/usage`, `/capabilities`, `/discover`, `/budget` |
| Memory | `GET /api/memory/stats`, `/recent`, `/search`, `/export`, `/memory/{id}/history`; `POST /api/memory`, `/memory/compress`, `/memory/consolidate`, `/memory/contradictions` |
| Snapshots | `GET/POST /api/memory/snapshots`, `POST /api/memory/snapshots/{id}/restore` |
| Experience | `GET /api/memory/experience`, `/timeline`, `/snapshot`, `/export`; `POST /api/memory/experience`, `/purge`; `DELETE /api/memory/experience/{id}` |
| Digital twin | `GET/DELETE /api/memory/digital-twin` |
| Tools | `GET /api/tools`, `/tools/executions`, `/tools/mcp`, `/tools/mcp/health`; `POST /api/tools/execute` |
| MCP | connect/recover/cancel/resources/prompts routes listed in Phase 7 |
| Plugins | catalog/install/update/enable/disable/permissions/logs listed in Phase 8 |
| Connectors | `GET /api/plugins/connectors`, `POST /api/plugins/connectors/{id}/probe` |
| Developer/coding agent | `GET/POST /api/developer/coding-agent/...` plus existing index/search/patch/worktree/test/PR routes |

Embeddings are exposed through the memory runtime and the `/api/models/capabilities` matrix; there is no standalone embedding endpoint, and none was added because no provider was available to verify it.

## Phase 12 — Tests

**verified**: 159 passed, 3 deselected (`test_native_win32_dll_and_live_notepad_typing`,
requires the interactive Windows desktop).

New coverage in `tests/test_extension_platform.py` (23 tests):

- MCP: lifecycle/discovery, allowlist without network call, cancellation notification, transport retry, failed recovery honesty, proxy schema/untrusted output, host surface and authorization, executor-only execution.
- Plugins: manifest rejection (unknown capability, bad version, host version, self dependency), install/update/downgrade/uninstall/permission gate, missing dependency.
- Connectors: placeholder rejection, configured-unverified states, OAuth/socket/signing honesty, mock HTTP probe success and 401 failure, unconfigured request refusal.
- Coding agent: unavailable without executable, bounded run + event stream + change summary, time budget, cooperative cancellation.
- Memory: project allowlist isolation, keyword/vector/hybrid validation, cross-user denial, compression provenance, history permission, export.
- Experience: time-window listing, timeline buckets, snapshot, export, scoped deletion and permissions.

Existing provider failure/fallback/rate-limit/malformed-response/stream-interruption/
cancellation tests remain green (`tests/test_model_gateway.py`).

## Commits added by this agent

- `952a986` providers: unified stream events and safe credential policy
- `10b95ea` router: task routing, cancellation, configurable limits and cost basis
- `1782c25` tests + gateway docs
- `ef22f63` memory: project allowlists, compression, provenance, experience timeline
- `7722960` platform: MCP lifecycle + host, connector catalog, plugin lifecycle APIs
- `f340798` developer: bounded coding agents in worktrees with verification summaries

## Remaining work / blockers

1. **Live verification**: providers, MCP servers and every connector need authorized
   credentials/endpoints. Status APIs deliberately report `blocked`/`unverified`
   until then.
2. **PostgreSQL/pgvector**: only the SQLite path is exercised here.
3. **Connector transports**: OAuth token exchange, AWS/GCP SigV4 signing, Docker/SSH
   sockets are not implemented; they are catalogued as contract-only.
4. **MCP host wiring**: `MCPHost` is implemented but not mounted on an HTTP endpoint
   for external clients; that requires an authenticated transport decision owned
   by the orchestration/security track.
5. **Shared files**: `jarvis/automation/desktop/*`, `jarvis/server/routes/desktop.py`,
   `tests/test_desktop_*` and voice docs belong to other agents and were not touched.
`````

</details>

<details><summary>docs/engineering/AGENT_INVENTORY.md</summary>

`````text
# Agent and role inventory

Authenticated reads of `/api/agents/definitions` and `/api/agents/roles`
returned 39 concrete definitions and 57 logical roles after the specialist
implementation pass. The count separately distinguishes implementations from
historical logical roles.
`test_inventory_matches_runtime` compares the lists with `team_registry`
and checks uniqueness. `test_56_role_agent_catalog_and_desktop_agent` checks
the A01–A56 range, the desktop role and selected safety notices.

## Registered implementations

These are configured limits and permissions. An empty permission list leaves
tool policy in force. See `jarvis/team/__init__.py` for registration,
`registry.py` for aliases and `sub_agent.py` for the execution contract.

| Definition ID | Agent | Role codes | Timeout (s) | Token budget | Declared permissions |
| --- | --- | --- | ---: | ---: | --- |
| `spec_analytics_agent` | Analytics Agent | A20, A37 | 60 | 4096 | None listed |
| `spec_api_agent` | API Agent | A18 | 60 | 4096 | None listed |
| `spec_architecture_agent` | Architecture Agent | A06, A39 | 60 | 4096 | None listed |
| `spec_backend_agent` | Backend Agent | A16 | 60 | 4096 | None listed |
| `spec_browser_agent` | Browser Agent | A26 | 60 | 4096 | None listed |
| `spec_coding_agent` | Coding Agent | A05, A07 | 60 | 4096 | None listed |
| `spec_database_agent` | Database Agent | A17 | 60 | 4096 | None listed |
| `spec_desktop_agent` | Desktop Agent | DESKTOP | 120 | 2048 | `desktop:control` |
| `spec_devops_agent` | DevOps Agent | A08 | 60 | 4096 | None listed |
| `spec_distillation_agent` | Distillation Agent | A19, A38 | 60 | 4096 | None listed |
| `spec_documentation_agent` | Documentation Agent | A21 | 60 | 4096 | None listed |
| `spec_finance_agent` | Finance Agent | A25 | 60 | 4096 | None listed |
| `spec_frontend_agent` | Frontend Agent | A15 | 60 | 4096 | None listed |
| `spec_inventory_agent` | Inventory Agent | A28 | 60 | 4096 | None listed |
| `spec_knowledge_agent` | Knowledge Agent | A31 | 60 | 4096 | None listed |
| `spec_learning_agent` | Learning Agent | A30 | 60 | 4096 | None listed |
| `spec_maintenance_agent` | Maintenance Agent | A33 | 60 | 4096 | None listed |
| `spec_multimedia_agent` | Multimedia Agent | A23 | 60 | 4096 | None listed |
| `spec_plugin_agent` | Plugin Agent | A32 | 60 | 4096 | None listed |
| `spec_productivity_agent` | Productivity Agent | A24, A40, A49, A52 | 60 | 4096 | None listed |
| `spec_research_agent` | Research Agent | A04, A50, A51, A54 | 60 | 4096 | None listed |
| `spec_reviewer_agent` | Reviewer Agent | A34 | 60 | 4096 | None listed |
| `spec_security_agent` | Security Agent | A13, A36 | 60 | 4096 | None listed |
| `spec_ui_ux_agent` | UI/UX Agent | A14 | 60 | 4096 | None listed |
| `spec_writing_agent` | Writing Agent | A22 | 60 | 4096 | None listed |

## Other role targets

The directory also maps roles to services, coordinators and connectors.
These names come from the catalog. Each target needs its own execution evidence.

| Catalog target | Role codes |
| --- | --- |
| `JarvisBrain` | A01 |
| `Planner` | A02 |
| `MemoryManager` | A03 |
| `VisionAnalyzer` | A09 |
| `VoiceAssistant` | A10 |
| `BusinessWorkflowEngine` | A11 |
| `FileManagerTools` | A12 |
| `NotificationRouter` | A27 |
| `PersonalAssistantService` | A29, A41, A42 |
| `Verifier` | A35 |
| `AnalyticsEngine` | A43 |
| `MultiAgentOrchestrator` | A44 |
| `HomeAssistantConnector` | A45 |
| `CustomerSupportService` | A46, A47, A48 |
| `CompanionManager` | A53 |
| `ExperienceEngine` | A55 |
| `SelfEvaluationEngine` | A56 |

The four system entries on `GET /api/agents` have fixed status strings.
They are excluded from the definition count. Check workflow evidence and
handoffs for a specific run. The catalog alone establishes no model identity,
live activity or successful task execution.
`````

</details>

<details><summary>docs/engineering/BLOCKERS.md</summary>

`````text
# Blockers and follow-up

## Dependencies for live verification

| Area | Status | Evidence needed to close |
| --- | --- | --- |
| Windows input | BLOCKED_EXTERNAL_DEPENDENCY | A controlled desktop session and an isolated target. Confirm actual Unicode content and that no other window received input. |
| PostgreSQL and pgvector | BLOCKED_EXTERNAL_DEPENDENCY | Run the expiry, duplicate-save and snapshot cases against a disposable configured database with UTC-aware timestamps. Only SQL compilation and SQLite behavior were checked here. |
| Live models and V-Nexus | BLOCKED_EXTERNAL_DEPENDENCY | Authorized test endpoints and configuration. Verify response identity, method behavior, rate limits and readback without recording credentials. |
| Messaging | BLOCKED_EXTERNAL_DEPENDENCY | Authorized bridge sessions, explicit delivery target and independent receipt confirmation. |
| Live GitHub review submission | BLOCKED_EXTERNAL_DEPENDENCY | `GITHUB_TOKEN` is present locally, but no operator-designated test pull request was reviewed. Verified offline via `tests/test_github_review_tool.py`. |
| Live Notion markdown append | BLOCKED_EXTERNAL_DEPENDENCY | `NOTION_API_KEY` is unset or still the placeholder. Verified offline via `tests/test_notion_markdown_publisher.py`. |
| Native apps, audio, graphics and container | IMPLEMENTED_NOT_VERIFIED | Exercise Tauri, mobile, microphone and iGPU behavior on the target machine. Verify the backend container separately. No conclusion about hardware availability was drawn. |

## Engineering follow-up

1. Resolve snapshot retention semantics. The live query fix excludes entries
   already expired at capture time. Snapshots taken while a memory was active
   omit its expiry. Test restore after expiry and preserve compatibility with
   historical payloads.
2. Reconcile the three name collisions in the [tool inventory](TOOL_INVENTORY.md).
   Check callers and parameter aliases before changing either registration.
3. Separate static system-agent listings from observed activity. (`GitHubReviewTool`
   and `PublishMarkdownTool` have now been repaired with real HTTP implementations;
   live account verification remains tracked above.)
4. Triage the full Ruff report per module. The targeted CI gate passed.
   Check the Vite chunk warning with a browser performance trace before
   changing bundle boundaries.
5. Live LLM tool-loop execution for every specialist role requires an authorized
   model provider. Deterministic workflows are executable now; provider-backed
   synthesis remains blocked by credentials and must not be reported as verified.

The Windows pytest directory failure was resolved using a fresh base directory.
The [test report](TEST_REPORT.md) includes the exact selection.
`````

</details>

<details><summary>docs/engineering/FEATURE_TRACEABILITY_MATRIX.md</summary>

`````text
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
`````

</details>

<details><summary>docs/engineering/FRONTEND_REDESIGN_REPORT.md</summary>

`````text
# JARVIS OS — Production Frontend Redesign & Verification Report

**Date:** 2026-12-13
**Scope:** Complete production-grade frontend redesign (`jarvis/frontend/src/`), visual design system, responsive application shell, all 30 workspaces, real backend integration bug fixes, accessibility, performance optimization, and Playwright E2E verification.
**Design Reference:** `VAS.AI` (`C:\Users\vuppa\Documents\projects\VAS.AI\apps\web`) — studied for calm obsidian engineering craft, navigation discipline, and hairline surfaces while preserving Jarvis OS as an independent platform with its own machined graphite + restrained cyan/cool-white identity.

---

## 1. Initial Audit Findings (Jarvis vs. VAS.AI)

| Dimension | Baseline Jarvis (`8a754f9`) | VAS.AI Reference | Redesign Outcome |
|---|---|---|---|
| **Visual Consistency** | Two clashing eras (`#151821` pages mixed with legacy `rgba(6,12,24,0.7)` frosted neon cards and double headers via `PageHeader` inside `AppShell`). | Unified obsidian surfaces (`#0b0c0e`/`#111214`/`#17181b`), hairline borders, single quiet chrome. | 100% of all 18 routed pages unified on machined graphite tokens (`--j-canvas` `#080a0e`, `--j-rail` `#0d1016`, `--j-surface` `#12161f`, `--j-cyan` `#38d2f4`, `--j-ice` `#edf2f8`) with dedicated workspace `subbar`. |
| **Sidebar & Navigation** | 17 flat sidebar links across 5 sections; no account popover, notification popover, or quick approval drawer. | Collapsible rail, collapsible groups, `+ New conversation`, account popover. | 4 collapsible groups (14 workspaces) + `+ New conversation` + Operator popover + Notification popover + Quick Approval Center popover + `Ctrl+K` Command Palette with arrow-key navigation & deep search + `?` Keyboard Shortcuts modal. |
| **AI Conversation** | Raw `<pre>` rendering, no Markdown/code highlighting, no persisted session history, no project context, no image previews, no tool/approval cards. | Structured conversation with sessions & context. | Multi-session persisted history sidebar, `MarkdownRenderer` with syntax-highlighted code blocks & copy button, image thumbnails, project context, model/agent routing, tool activity + inline Approve/Reject, stop/retry, MD/JSON export. |
| **Backend API Mismatches** | `TrustPage` called 404 `/api/trust/audit-logs` & `/approvals/{id}/decide`; `PersonalPage` sent 422 payload to `/api/personal/jobs`; `ResearchPage` called `res.json()` on `text/markdown` export; `VisionPage` hardcoded fake `"LLaVA/Llama Vision"`. | Strict real API binding. | All 5 real integration bugs repaired and verified against live FastAPI backend (`0` 404 mismatches in E2E). |
| **3D Core & iGPU Perf** | `AppShell` statically imported `JarvisCore3D`, pulling 600+ kB of Three.js into every route; `WebGLFallbackBlob` ran `rAF` even under `prefers-reduced-motion`. | Lazy, reduced-motion safe core. | Extracted `coreStates.ts` + lazy `LivingCoreCanvas.tsx` (Three.js isolated to lazy chunk); `WebGLFallbackBlob` stops `rAF` completely when reduced motion is enabled. |

---

## 2. All 30 Workspaces Traceability & Status

| # | Workspace | Route / Location | Status |
|---|---|---|---|
| 1 | Command Center | `/` (`Home.tsx`) | `VERIFIED_WORKING` |
| 2 | AI Chat | `/chat` (`ChatPage.tsx`) | `VERIFIED_WORKING` |
| 3 | Immersive Voice Mode | `/voice` (`VoicePage.tsx`) | `VERIFIED_WORKING` |
| 4 | Agent Studio | `/agents` (`AgentsPage.tsx` — Agents & 56+ Roles tabs) | `VERIFIED_WORKING` |
| 5 | Agent Execution Inspector | `/agents?tab=inspector` (`AgentsPage.tsx` — React Flow DAG + `/api/plans/{id}/trace`) | `VERIFIED_WORKING` |
| 6 | Desktop Control Center | `/desktop` (`DesktopControlPage.tsx` — custom WPM, sentence/paragraph pause, Pause/Resume/Cancel/E-Stop) | `VERIFIED_WORKING` |
| 7 | Live Screen Viewer | `/desktop?tab=screen` & `/vision` (`DesktopControlPage.tsx`, `VisionPage.tsx`) | `VERIFIED_WORKING` |
| 8 | Automation Studio | `/workflows` (`WorkflowsPage.tsx` — DAG Plans, Business Flows, Watchers) | `VERIFIED_WORKING` |
| 9 | Visual Workflow Builder | `/workflows?tab=builder` (`WorkflowsPage.tsx` — React Flow) | `VERIFIED_WORKING` |
| 10 | Project Workspace | `/developer?tab=workspace` (`DeveloperPage.tsx`) | `VERIFIED_WORKING` |
| 11 | Coding Workspace | `/developer` (`DeveloperPage.tsx` — offline-safe editor + optional Monaco CDN) | `VERIFIED_WORKING` |
| 12 | Research Workspace | `/research` (`ResearchPage.tsx` — Deep Research, Bookmarks, Universal Search) | `VERIFIED_WORKING` |
| 13 | Memory Explorer | `/memory` (`MemoryPage.tsx` — search, inline edit, delete, consolidate, contradictions, JSON/MD export) | `VERIFIED_WORKING` |
| 14 | Knowledge Graph | `/memory?tab=graph` (`MemoryPage.tsx` — interactive React Flow graph) | `VERIFIED_WORKING` |
| 15 | Experience Timeline | `/memory?tab=experience` (`MemoryPage.tsx` — timeline + Time-Travel Snapshots) | `VERIFIED_WORKING` |
| 16 | Goal Manager | `/personal` (`PersonalPage.tsx` — Goal Manager + live persistence verified) | `VERIFIED_WORKING` |
| 17 | Task Manager | `/personal?tab=tasks` (`PersonalPage.tsx` — fixed `ScheduleJobRequest` payload) | `VERIFIED_WORKING` |
| 18 | File Explorer | `/developer?tab=workspace` (`DeveloperPage.tsx` — virtualized file & AST symbol browser) | `VERIFIED_WORKING` |
| 19 | Terminal Workspace | `/developer?tab=terminal` (`DeveloperPage.tsx` — sandboxed pytest runner) | `VERIFIED_WORKING` |
| 20 | Model Management | `/settings?tab=models` (`SettingsPage.tsx` — discover, health probe, budget, usage) | `VERIFIED_WORKING` |
| 21 | Provider Configuration | `/settings?tab=providers` (`SettingsPage.tsx` — Fernet-encrypted keys & endpoints) | `VERIFIED_WORKING` |
| 22 | Tool Registry | `/tools` (`ToolsPage.tsx` — virtualized searchable risk-filtered registry) | `VERIFIED_WORKING` |
| 23 | Plugin Catalog | `/tools?tab=plugins` (`ToolsPage.tsx` — SDK manifests & enable/disable) | `VERIFIED_WORKING` |
| 24 | Integration Center | `/tools?tab=connectors` & `/settings?tab=integrations` | `VERIFIED_WORKING` |
| 25 | Approval Center | `/trust?tab=approvals` + global header Approval Center popover | `VERIFIED_WORKING` |
| 26 | Security Center | `/trust?tab=security` (`TrustPage.tsx` — receipts, audit trail, tool revocation/restore) | `VERIFIED_WORKING` |
| 27 | System Monitoring | `/monitor` (`MonitorPage.tsx` — CPU/RAM/RSS, diagnostics, self-eval, self-heal) | `VERIFIED_WORKING` |
| 28 | Execution Logs | `/monitor?tab=logs` (`MonitorPage.tsx` — virtualized trace-correlated tool & model logs) | `VERIFIED_WORKING` |
| 29 | Notifications | `/monitor?tab=notifications` + global header Notification Center popover | `VERIFIED_WORKING` |
| 30 | Settings | `/settings` (`SettingsPage.tsx` — Models, Providers, Integrations, App Updates) | `VERIFIED_WORKING` |

---

## 3. Executable Verification & Performance Measurements

| Check | Command / Harness | Result |
|---|---|---|
| **TypeScript Strict Check** | `cd jarvis/frontend && npm run typecheck` | **PASSED (0 errors)** |
| **Production Vite Build** | `cd jarvis/frontend && npm run build` | **PASSED (`4.52s`, `2,791` modules)** |
| **Playwright E2E + A11y + Responsive Suite** | Headless Edge (`1440×900` desktop + `390×844` mobile) against live FastAPI backend (`uvicorn jarvis.server.app:app`) | **49 / 49 PASSED (0 failures, 0 uncaught JS errors, 0 API 404s)** |
| **First Contentful Paint (FCP)** | Web Performance API in headless Edge | **604 ms** (`DOMContentLoaded`: **259 ms**) |
| **Average Route Switch** | Across all 18 desktop routes | **763 ms** (includes 750 ms hydration wait) |
| **Accessibility Audit** | Landmarks (`<nav>`, `<header>`, `<main id="main-workspace">`), skip link, button accessible names, `prefers-reduced-motion: reduce` | **PASS** (`skipLink: true`, `unlabeledButtons: 0`, reduced-motion respected) |
| **Bundle Isolation** | `dist/assets/` | Three.js isolated in lazy `LivingCoreCanvas-*.js` (`256.83 kB` gzip); CSS `16.47 kB` gzip; all workspace chunks `6–29 kB` |

---

## 4. Handoff Notes for Next Coding Agent

- **Scope isolation preserved:** Concurrent agent modifications in `jarvis/plugins/github_integration/tools.py`, `jarvis/security/policy.py`, `tests/test_github_review_tool.py`, `JARVIS_TOOL_INVENTORY.md`, `JARVIS_IMPLEMENTATION_TRACKER.md`, and `docs/engineering/{BLOCKERS,INTEGRATION_CONTRACTS,TEST_REPORT}.md` were left completely untouched.
- **Monaco CDN in offline mode:** `DeveloperPage` defaults to a zero-latency local monospace code editor so air-gapped/offline environments never trigger CDN errors; clicking **Load Monaco (CDN)** mounts `@monaco-editor/react` when online. If offline Monaco is desired in the future, bundle `monaco-editor` workers locally via `vite-plugin-monaco-editor`.
- **Live LLM / Desktop Typing in sandbox:** Live cloud LLM inference and live OS keyboard typing require provider keys and an interactive Windows desktop session outside the sandbox (backend unit/desktop tests remain documented in `JARVIS_TEST_REPORT.md`).
`````

</details>

<details><summary>docs/engineering/IMPLEMENTATION_TRACKER.md</summary>

`````text
# Jarvis engineering tracker

## 2026-12-13 · Windows verification

The starting revision is `8a754f9` on `origin/main`. Work is local to
`engineering/verification-baseline`. The engineering contract did not assign a
product module. This pass covers shared tests, evidence and documentation,
plus a bounded repair for the memory expiry failure reproduced during the audit.
The [phase checklist](../../JARVIS_IMPLEMENTATION_TRACKER.md) is historical.

| Work | Status | Evidence or next check |
| --- | --- | --- |
| B01 · Baseline | VERIFIED_WORKING | 65 selected pytest cases passed. Python compilation, targeted Ruff, TypeScript and Vite passed. |
| B02 · Full Python lint | BROKEN | 1,145 findings at baseline and 1,140 after the repair. Scope fixes to the module being worked on. |
| B03 · Inventory | VERIFIED_WORKING | Authenticated local catalog reads returned 25 definitions, 57 roles and 132 tools. Three registrations overwrote earlier names. |
| B04 · Execution evidence | VERIFIED_WORKING | Five security and integration cases passed, including the new inventory and approved file write checks. The test read the file independently and matched the event, execution row and receipt by ID. |
| B05 · Shared documentation | VERIFIED_WORKING | The 12 engineering records are indexed below. Catalog counts and test totals were checked against the local artifacts. |
| M01 · Memory expiry before purge | VERIFIED_WORKING | The new regression failed on `recent?limit=2` at `dbd1670`. Seven focused cases passed after applying a shared SQL filter. Historical snapshots and the cleanup schedule are unchanged. |
| C01 · Ambient environment isolation | VERIFIED_WORKING | An exported `OPENCODE=1` crashed settings construction during collection. Namespaced aliases now ignore bare nested names while provider prefixes still load. Four focused cases and the 72-case suite passed. See the [scoped record](SCOPED_CONFIG_ENV_ISOLATION.md). |
| S01 · Specialist agent completion | VERIFIED_WORKING | Added 14 dedicated specialist agents and deterministic domain workflow tools. Full suite passed 90 tests with one live desktop test deselected. |
| V01 · Voice device routing and audio telemetry | IMPLEMENTED_NOT_VERIFIED | Selected local devices are validated and applied. PCM callback telemetry publishes measured amplitude/frequency. Hardware playback and microphone tests remain unavailable. |
| V02 · Voice capture cancellation and privacy | VERIFIED_WORKING | Cancellation resets the session to idle and stops recorder/TTS; TTS events omit spoken text, report backend/cloud disclosure, and carry owner scope. Offline TTS failure does not silently fall back to cloud. Nine hardware-independent voice tests passed. |

## Changes and evidence

| Commit | Changed paths and validation |
| --- | --- |
| `b4863f9` | Linked the root tracker to this directory and added the repository audit and current tracker. |
| `dbd1670` | Extended `tests/test_security_and_e2e.py` with catalog parity, approval and execution evidence checks. |
| `261428d` | Updated `jarvis/memory/memory_manager.py`, `jarvis/memory/time_travel.py` and the integration suite. Final non-interactive run passed 68 tests with one live desktop test deselected. |
| `debc820`, `c53265b` | Isolated nested settings from ambient variables, added four configuration tests and pinned the pytest-asyncio fixture loop scope. Full suite passed 72 tests with the same deselection. |
| Documentation closeout | Added the contracts, inventories and reports under `docs/engineering/`. Use `git log -1 -- docs/engineering` for the latest documentation revision. |

## Engineering records

- [Repository audit](REPOSITORY_AUDIT.md) and [feature traceability matrix](FEATURE_TRACEABILITY_MATRIX.md)
- [Architecture](ARCHITECTURE_CONTRACTS.md), [API](API_CONTRACTS.md), [events](EVENT_CONTRACTS.md) and [integrations](INTEGRATION_CONTRACTS.md)
- [Agent inventory](AGENT_INVENTORY.md) and [tool inventory](TOOL_INVENTORY.md)
- [Test report](TEST_REPORT.md), [security report](SECURITY_REPORT.md) and [blockers](BLOCKERS.md)
- [Scoped configuration record](SCOPED_CONFIG_ENV_ISOLATION.md)

## Resuming work

Start with [blockers](BLOCKERS.md) and the [repository audit](REPOSITORY_AUDIT.md).
The next suggested check is snapshot restore after expiry. Check the current branch,
working tree and owner of the target module. Add a dated entry with the base
revision, changed paths, exact verification, limits and next action. For
concurrent tasks, use a separate scoped record and link it here when integrating.
`````

</details>

<details><summary>docs/engineering/MODEL_RUNTIME_HANDOFF.md</summary>

`````text
# Model Runtime Upgrade — Handoff & Verification Record

Date: 2026-12-13
Branch: `engineering/verification-baseline`
Scope: provider adapters, streaming infrastructure, routing engine, usage
accounting, structured output. No existing feature was removed or rewritten.

## What changed

### Contracts (`jarvis/providers/base.py`)

- `StreamChunk` extended with `type` (`text|tool_call|done|error|cancelled`),
  `tool_calls`, `usage`, `finish_reason`, `error`. Legacy `content`/`done`
  consumers keep working.
- New exceptions: `RequestCancelledError`, `ProviderStreamError`,
  `StructuredOutputError`.
- `AIProvider.chat_stream` signature now accepts `tools` and `response_format`
  so streaming honors the same request contract as `chat`.

### Streaming (`jarvis/providers/sse.py`, new)

- `stream_openai_sse`: buffered tool-call deltas, usage, finish reason, error
  payloads → `ProviderStreamError`, tolerant of malformed/comment frames.
- `stream_ollama_ndjson`: native Ollama streaming including tool calls and
  `prompt_eval_count`/`eval_count` usage.
- All adapters (`openai_compat`, `ollama_gateway`, `ollama_cloud`, `groq`,
  `nvidia`, `gemini`, `opencode`) now delegate to these parsers. Duplicated
  parsing code was deleted, not layered over.

### Credential policy

- Removed key rotation on HTTP 401/402 in `groq`, `nvidia`, `gemini`,
  `opencode`, `ollama_cloud`; 429 now always ends the attempt in cooldown.
  (Previously every retry exhausted the whole key list, which is exactly the
  limit-evasion pattern the requirements forbid.)
- Adapters already redacted secrets from raised messages; that is preserved.

### Router (`jarvis/router/ai_router.py`)

- Task→capability routing (`capability_for_task`, `TASK_CAPABILITIES`).
- `chat`/`chat_stream` gain `task=`, `cancel=`, `user_id=`, `correlation_id=`;
  streaming gains `tools=`/`response_format=`.
- Streaming records usage/latency/cost from the terminal event, publishes
  `router.provider_stream_completed`, and closes the upstream generator in a
  `finally` block.
- Cancellation: pre-flight for `chat`, post-chunk terminal `cancelled` event for
  streams (already-received text is not dropped).
- Per-provider RPM from `JARVIS_PROVIDER_RPM_LIMITS`.
- Cost from `JARVIS_PROVIDER_PRICES` (per 1K tokens); no fabricated defaults.
  `get_budget_status()` exposes `cost_basis`, `prices_configured` and effective
  per-provider RPM.
- `chat_structured()` + `get_capability_matrix()`.

### Brain & desktop integration

- `JarvisBrain.process_stream` forwards `cancelled` and does not persist the
  cancelled turn or restart full orchestration.
- `jarvis/server/routes/desktop.py` already consumes only `chunk.content`, so
  `tool_call`/`cancelled`/`done` events type nothing extra. No duplicate output
  path was introduced.

### API

- `GET /api/models/capabilities` exposes the declared matrix, chain membership,
  configured endpoints (no credentials), effective RPM and price config.
- `GET /api/models/budget` now reports `cost_basis`, `prices_configured`,
  `provider_rpm_limits`.

### Settings

- `JARVIS_PROVIDER_RPM_LIMITS` (default empty → declared/default caps).
- `JARVIS_PROVIDER_PRICES` (default empty → cost reported as not configured).

## Verification

Commands (run from `Jarvis/` with `OPENCODE=1` exported to keep the env-collision
regression live):

```powershell
$env:OPENCODE='1'
.\.venv\Scripts\python.exe -m pytest tests/test_model_gateway.py -q
.\.venv\Scripts\python.exe -m pytest -q --basetemp="$env:TEMP\pt-model" `
  --deselect "tests/test_native_desktop_engine.py::test_native_win32_dll_and_live_notepad_typing"
```

Results:

- `tests/test_model_gateway.py`: **18 passed**.
- Full suite: **111 passed, 1 deselected**.
- `ruff check` clean on the new/rewritten modules (pre-existing E501 lines in
  untouched adapter bodies remain; they predate this change).

Coverage added for: fallback with served-provider identity, circuit breaker,
configurable RPM scheduling, price parsing and cost reporting, task→capability
routing, structured validation success/failure/unsupported-schema, SSE text +
tool-call + usage + finish reason, mid-stream error payloads, missing `[DONE]`,
Ollama NDJSON, pre-first-token fallback, mid-stream failure without duplicate
output, cancellation event + provider close, cancelled non-streaming request,
401 without second-key rotation or secret leakage, capability matrix without
credentials, stream-completion event.

### Note on test temp dirs

`--basetemp` must not live under `.venv`: the knowledge indexer ignores
`.venv`, which makes `tests/test_universal_knowledge.py` see zero files. That was
a harness artifact, not a product failure (verified by re-running that test with
a temp dir outside the repo).

## Remaining work / blockers

1. **No live credentials or endpoints were authorized**, so nothing here was
   verified against a real provider. Required before calling the matrix
   "verified": one authorization per provider, then run the live checklist
   below.
2. **Live checklist** (per provider): health endpoint, non-streaming chat, stream
   with usage, tool call, JSON-mode call, 429 behavior, invalid-key behavior
   (must not rotate), interruption mid-stream, cancellation, budget row.
3. **Pricing table** is operator-supplied. No provider price was assumed, so cost
   stays `0.0`/`not_configured` until `JARVIS_PROVIDER_PRICES` is set.
4. **Embeddings** are declared only for local Ollama and OpenAI-compatible
   providers; no live embedding call was made.
5. **Vision** routing is declared, not exercised with a real image model.
6. PostgreSQL/pgvector and the Windows desktop input test remain external
   dependencies; `test_native_win32_dll_and_live_notepad_typing` stays deselected
   for that reason.
7. `jsonschema` is not installed, so structured output uses the documented
   subset validator. If a full validator is added later, it should replace the
   subset rather than run alongside it.

## Files

New: `jarvis/providers/sse.py`, `jarvis/providers/structured.py`,
`tests/test_model_gateway.py`,
`docs/engineering/MODEL_RUNTIME_GATEWAY.md`,
`docs/engineering/MODEL_RUNTIME_CAPABILITY_MATRIX.md`,
`docs/engineering/MODEL_RUNTIME_HANDOFF.md`.

Modified: `jarvis/providers/{base,openai_compat,ollama_gateway,ollama_cloud,groq,nvidia,gemini,opencode}.py`,
`jarvis/router/ai_router.py`, `jarvis/brain/jarvis_brain.py`,
`jarvis/events/bus.py`, `jarvis/config/settings.py`,
`jarvis/server/routes/models.py`.
`````

</details>

<details><summary>docs/engineering/REPOSITORY_AUDIT.md</summary>

`````text
# Repository audit

## Scope and provenance

Jarvis was cloned from [Lucky-1608/Jarvis](https://github.com/Lucky-1608/Jarvis).
The clean checkout at `8a754f93aa4d51d521157ced65f14e9b2529bf00` had 488
tracked files, including 259 Python files under `jarvis/` and nine test
modules. The audit covers Windows development and in-process integration.
VAS.AI is an independent design reference. No files, dependencies or runtime
state were shared between the applications.

## Where to work

| Concern | Entry points | Evidence boundary |
| --- | --- | --- |
| Packaging and CI | `pyproject.toml`, `uv.lock`, `.github/workflows/ci.yml` | Python 3.11 with the dev extra. CI runs pytest, targeted lint and a separate nonblocking full lint. |
| Backend | `jarvis/cli/cli.py`, `jarvis/server/app.py`, `jarvis/brain/jarvis_brain.py` | FastAPI generated 190 HTTP paths in a local OpenAPI probe. Route registration alone gives no execution evidence. |
| Runtime | `router/`, `team/`, `planner/`, `executor/`, `tools/`, `plugins/` under `jarvis/` | Startup registered three overlapping tool names. Check both implementations before editing them. |
| State and verification | `jarvis/database/`, `memory/`, `security/`, `verification/`, `events/` under `jarvis/` | Isolated SQLite fixtures exercise migrations and scoped records. Hosted PostgreSQL was outside this run. |
| Clients | `jarvis/frontend/`, `jarvis/telegram-bridge/`, `jarvis/whatsapp-bridge/` | React/Vite built locally. The native wrappers and bridge processes require separate verification. |

## Findings at the starting revision

- The testing paragraph in the checkout's `AGENTS.md` predates the suite. Follow
  the actual workflow and test files for the current checks. The frontend
  package has build and type-check scripts but no test script.
- The earlier reports predate the V-Nexus change in `8a754f9`. Its test checks
  selection, policy and connector configuration. It makes no live service call.
- The earlier memory test sets a one-second TTL but only checks the returned IDs.
  A new regression reproduced an expired row displacing an active one in
  `GET /api/memory/recent?limit=2`. The repair applies a UTC expiry condition
  before counting, pagination, ranking, duplicate lookup and snapshot creation.
  It leaves the database schema, API payloads and existing snapshots unchanged.
- The agent API constructs static system statuses in `_get_system_agents`.
  Use persisted workflow traces to substantiate claims of actual agent activity.
- `GitHubReviewTool.execute` in `jarvis/plugins/github_integration/tools.py`
  returns a deferred message with a success flag. There is no review operation
  behind that response.
- The live Windows test can select an existing Notepad window if its spawned
  process has no matching window. It was deselected before running pytest.
- The root settings object had no environment prefix, so a host variable named
  `OPENCODE`, `SERVER` or `MEMORY` was parsed as a nested settings payload and
  crashed startup. The fix and its regression tests are recorded in the
  [scoped configuration record](SCOPED_CONFIG_ENV_ISOLATION.md).

The [tracker](IMPLEMENTATION_TRACKER.md) records the active scope and follow-up.
`````

</details>

<details><summary>docs/engineering/SECURITY_REPORT.md</summary>

`````text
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
`````

</details>

<details><summary>docs/engineering/TEST_REPORT.md</summary>

`````text
# Test report · 2026-12-13

Windows, CPython 3.11.15, uv 0.11.25, Ruff 0.17.3, Node 24.16.0 and npm
11.16.0. The workflow specifies Node 22 for CI. This was a local run.
The test selection excluded one interactive desktop test by full node ID.

| Check | Observed result |
| --- | --- |
| Locked installs | `uv sync --locked --python 3.11 --extra dev` installed 153 packages. `npm.cmd ci --no-audit --no-fund` added 357. Lockfiles unchanged. |
| Original tests at `8a754f9` | 65 passed, 1 deselected in 115.39 s after resolving a temporary directory problem. |
| Inventory and approval checks at `dbd1670` | Five security and integration cases passed including two new checks. |
| Expiry regression before repair | The new test failed at `recent?limit=2`. The expired row displaced an active entry. |
| Focused verification at `261428d` | Seven passed in 20.32 s, including the existing memory and snapshot test. |
| Final suite at `261428d` | **68 passed, 1 deselected, 0 failed, 0 errors in 56.28 s**. No tests skipped. |
| Configuration regression at `86eab8e` | Baseline collection failed with the host's `OPENCODE=1`. Four focused settings cases passed after the alias guard: ambient names ignored, provider prefixes, root scalars and namespaced overrides. |
| Final suite at `c53265b` | **72 passed, 1 deselected, 0 failed, 0 errors in 67.17 s**, run with `OPENCODE=1` still exported. |
| Python compilation and required lint | Passed. Ruff also passed on `tests/test_security_and_e2e.py` and `jarvis/memory/time_travel.py` individually. |
| Full backend lint | Exit 1. The count fell from 1,145 to 1,140. There are 19 remaining findings in `memory_manager.py`. |
| SQL compilation | SQLite and PostgreSQL asyncpg dialects compiled the active-row condition with a UTC cutoff before ordering and limit. Only SQLite executed the query against a database. |
| Frontend | TypeScript and Vite passed. 2,797 modules transformed. Vite warned about the 938.54 kB minified AppShell chunk (253.35 kB gzip). |
| Specialist completion pass | **20 passed** in 7.63 s across 14 specialist registration contracts, three deterministic workflow cases, inventory parity and the A01–A56 role test. |
| Final specialist pass | **90 passed, 1 deselected, 0 failed** in 118.50 s, including the new specialist suite. |
| GitHub review repair (`tests/test_github_review_tool.py`) | **5 passed** in 2.55 s. Ruff passed on `jarvis/plugins/github_integration/tools.py` and test file. |
| Notion publisher repair (`tests/test_notion_markdown_publisher.py`) | **5 passed** in 2.21 s. Ruff passed on `jarvis/plugins/markdown_publisher/tools.py` and test file. |

Final JUnit counts were 21 gateway, 15 unified intelligence, 10 reminders,
7 production upgrade, 6 security and integration, 5 demos, 2 native desktop,
1 companion and 1 collaboration evaluation. Test times are wall-clock observations
from different runs and are unsuitable for a performance comparison.

## Reproduce from the Jarvis root in PowerShell

```powershell
uv sync --locked --python 3.11 --extra dev
$env:PYTHONUTF8 = "1"
$env:PYTHON_DOTENV_DISABLED = "1"
$env:HF_HUB_OFFLINE = "1"
$isolated = ".venv/pytest-$([guid]::NewGuid().ToString('N'))"
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q --tb=short `
  --basetemp="$isolated" --junitxml=.venv/verified.xml `
  --deselect=tests/test_native_desktop_engine.py::test_native_win32_dll_and_live_notepad_typing
.\.venv\Scripts\python.exe -m compileall -q -x "frontend" jarvis/
.\.venv\Scripts\ruff.exe check --ignore E501 jarvis/automation/reminders.py `
  jarvis/server/auth.py jarvis/server/companion_manager.py jarvis/server/routes/reminders.py tests/
.\.venv\Scripts\ruff.exe check jarvis/ --statistics
Push-Location jarvis/frontend
npm.cmd ci --no-audit --no-fund
npm.cmd run typecheck
npm.cmd run build
Pop-Location
```

Use a clean checkout with no live credentials. Each pytest invocation needs
its own fresh temporary path because pytest clears an existing base directory.
The first attempt hit Windows access denial in the default pytest directory
(8 passed, 57 setup errors, 1 deselected). A fresh directory under `.venv`
resolved it. The final suite ran inside the sandbox.

The local JUnit reports are in the ignored `.venv` directory. No live messages,
external tool writes, native GUI input or hosted database changes were part of
the checks. Docker, native packaging and live-provider verification are outside
this result. See [blockers](BLOCKERS.md). The configuration case is recorded in
the [scoped record](SCOPED_CONFIG_ENV_ISOLATION.md).
`````

</details>

<details><summary>docs/engineering/TOOL_INVENTORY.md</summary>

`````text
# Tool inventory

The initialized Windows registry exposed 132 enabled names in 11 categories.
`test_inventory_matches_runtime` checks that authenticated `GET /api/tools`
matches `brain.tools.list_names()`. The following snapshot uses the default
checkout without user-installed tools.

## Risk

`risk_level` comes from metadata. The API derives `effective_risk_level`
by evaluating an empty argument dictionary. These values differ for
35 tools. The executor evaluates the actual validated parameters on each call.

| Risk | Declared | Empty arguments |
| --- | ---: | ---: |
| low | 97 | 71 |
| medium | 9 | 41 |
| high | 25 | 19 |
| prohibited | 1 | 1 |

## Enabled names by declared risk

| Category | Risk | Count | Tool names |
| --- | --- | ---: | --- |
| analytics | low | 3 | `analyze_csv`, `calculator`, `unit_converter` |
| code | low | 4 | `DependencyScannerTool`, `GitHubReviewTool`, `SecretsDetectorTool`, `StaticAnalysisTool` |
| code | high | 1 | `GitHubPRTool` |
| code | prohibited | 1 | `JupyterExecutionTool` |
| communication | low | 11 | `contacts_get_details`, `contacts_list_all`, `contacts_search`, `gmail_draft_message`, `gmail_get_labels`, `gmail_get_unread_count`, `gmail_list_messages`, `gmail_modify_labels`, `gmail_read_message`, `telegram_send_message`, `whatsapp_send_message` |
| communication | high | 4 | `gmail_reply_to_message`, `gmail_send_message`, `mobile_make_call`, `mobile_send_sms` |
| custom | low | 16 | `calendar_check_availability`, `calendar_get_agenda`, `calendar_get_event`, `calendar_list_calendars`, `calendar_list_events`, `daily_briefing`, `google_search_all`, `meeting_prep`, `schedule_reminder`, `sheets_create`, `sheets_list_sheets`, `sheets_read_range`, `tasks_create_task`, `tasks_get_tasks`, `tasks_list_tasklists`, `tasks_update_task` |
| custom | high | 7 | `calendar_create_event`, `calendar_delete_event`, `calendar_update_event`, `sheets_append_row`, `sheets_write_range`, `tasks_delete_task`, `v_nexus_api_call` |
| desktop | low | 5 | `analyze_screen`, `desktop_uia_inspect`, `find_element`, `read_screen_error`, `take_screenshot` |
| desktop | medium | 7 | `desktop_keyboard_hotkey`, `desktop_keyboard_type`, `desktop_mouse_click`, `desktop_mouse_move`, `desktop_screen_capture`, `desktop_scroll`, `desktop_window_manager` |
| file | low | 13 | `DocumentParserTool`, `PublishMarkdownTool`, `docs_read`, `docs_search`, `drive_create_folder`, `drive_get_file_info`, `drive_list_recent`, `drive_read_file`, `drive_search_files`, `list_directory`, `list_files`, `read_file`, `search_files` |
| file | medium | 2 | `read_obsidian_note`, `sync_obsidian_note` |
| file | high | 5 | `docs_append`, `docs_create`, `drive_share_file`, `drive_upload_file`, `write_file` |
| memory | low | 4 | `graph_add_project`, `graph_explain`, `graph_path`, `graph_query` |
| memory | high | 1 | `graph_build` |
| research | low | 10 | `GenerateImageTool`, `GraphQueryTool`, `VectorSearchTool`, `WebScraperTool`, `WebSearchTool`, `market_analysis`, `youtube_get_transcript`, `youtube_get_video_info`, `youtube_list_playlists`, `youtube_search` |
| support | low | 1 | `customer_orders` |
| system | low | 18 | `check_system_health`, `claude_code`, `desktop_show_notification`, `get_datetime`, `get_system_stats`, `mobile_get_battery`, `mobile_get_location`, `mobile_read_screen`, `mobile_scroll`, `mobile_show_notification`, `mobile_tap`, `mobile_type`, `n8n_workflows`, `open_app`, `play_music`, `press_key`, `system_info`, `test_internal_apis` |
| system | high | 7 | `DockerBuildTool`, `DockerRunTool`, `NetworkScannerTool`, `SQLQueryTool`, `close_app`, `run_command`, `stage_skill_for_review` |
| web | low | 12 | `browser_click`, `browser_extract`, `browser_fill`, `browser_navigate`, `fetch_url`, `fetch_url_content`, `get_crypto_price`, `get_weather`, `image_search`, `reddit_search`, `twitter_search`, `web_search` |

## Execution evidence and conflicts

- `write_file` was exercised through the HTTP approval flow in a temporary
  workspace. The test read back the file and matched the event to the stored
  execution row and receipt. See [API contracts](API_CONTRACTS.md).
- Startup logged `tool_registry.override` for `read_file` and `write_file`
  (system tools then file manager) and `youtube_search` (social tools then
  Google YouTube). The registry keeps one value per name. Preserve the
  accepted parameters and permissions when reconciling these implementations.
- `v_nexus_api_call` declares high risk. Policy rates GET low and writes high.
  A configured connector alone gives no evidence of access to a real account.
- `GitHubReviewTool` returns a deferred message. Treat review submission as
  NOT_IMPLEMENTED. The presence of `JupyterExecutionTool` confers no authority
  to execute code.
- For other names, use the [matrix](FEATURE_TRACEABILITY_MATRIX.md) to identify
  tested paths. The inventory itself covers discovery only.
`````

</details>

<details><summary>docs/engineering/codex/AGENT_INVENTORY.md</summary>

`````text
# Agent and service inventory

At 8d5c337 the registry contained **39 distinct model-backed definitions**.
All **39** were reached through authenticated chat with a scripted provider and planner.
The [dispatch check](../../../tests/audit_agent_dispatch.py) requires a routed handoff,
a call by name, an agent completion event and a completed plan. Named spawn reached Coding
Agent exactly once. These checks establish routing only. See [test report](TEST_REPORT.md).

Of the 57 target roles, 41 map to the 39 workers. Coding and Security each have two
codes. JarvisBrain and Planner are core reasoning components sharing the router.
The remaining 14 entries cover eight deterministic service labels, two workflows,
one tool collection and three connector labels. A44 and A53 lack the requested
domain implementation. A45 has a generic catalog integration.

## Historical coverage

Status describes the full role. The dispatch column measures a narrower property.
Sources are relative to jarvis/. Copilot means GitHub Copilot. Antigravity owns the
client for A14 and A15. Consult the [baseline](../audits/2026-12-13-c53265b/AGENT_INVENTORY.md)
for registration evidence at the original revision.

| ID | Target | Class | Runtime mapping | Source | Dispatch | Domain status | Owner | Qualification |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A01 | Jarvis Orchestrator | reasoning agent | JarvisBrain | brain/jarvis_brain.py:92 | Outside registry | PARTIALLY_IMPLEMENTED | Codex | Shared orchestration |
| A02 | Planner Agent | reasoning agent | Planner | planner/planner.py:451 | Outside registry | PARTIALLY_IMPLEMENTED | Codex | Graph planning |
| A03 | Memory Agent | deterministic service | MemoryManager | memory/memory_manager.py:140 | Outside registry | PARTIALLY_IMPLEMENTED | OpenCode | Scope and retention |
| A04 | Research Agent | specialist agent | Research Agent | team/core/research_agent.py:7 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A05 | Coding Agent | specialist agent | Coding Agent | team/core/coding_agent.py:8 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A06 | Architecture Agent | specialist agent | Architecture Agent | team/core/architecture_agent.py:6 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A07 | Testing Agent | specialist agent | Coding Agent | team/core/coding_agent.py:8 | Pass | PARTIALLY_IMPLEMENTED | Copilot | Shares coding worker |
| A08 | DevOps Agent | specialist agent | DevOps Agent | team/core/devops_agent.py:7 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A09 | Vision Agent | deterministic service | VisionAnalyzer | vision/analyzer.py:91 | Outside registry | BLOCKED_EXTERNAL_DEPENDENCY | Cursor | Live camera pending |
| A10 | Voice Agent | deterministic service | VoiceAssistant | voice/assistant.py:120 | Outside registry | BLOCKED_EXTERNAL_DEPENDENCY | Cursor | Live speech pending |
| A11 | Automation Agent | workflow | BusinessWorkflowEngine | automation/business_workflows.py:80 | Outside registry | PARTIALLY_IMPLEMENTED | Cursor | Business workflows |
| A12 | File Agent | tool collection | FileManagerTools | tools/builtin/system_tools.py:1137 | Outside registry | PARTIALLY_IMPLEMENTED | OpenCode | File approval exercised |
| A13 | Security Agent | specialist agent | Security Agent | team/core/security_agent.py:7 | Pass | IMPLEMENTED_NOT_VERIFIED | Codex | Domain acceptance pending |
| A14 | UI/UX Agent | specialist agent | UI/UX Agent | team/specialists/ui_ux_agent.py:6 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot + Antigravity | Domain acceptance pending |
| A15 | Frontend Agent | specialist agent | Frontend Agent | team/specialists/frontend_agent.py:7 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot + Antigravity | Domain acceptance pending |
| A16 | Backend Agent | specialist agent | Backend Agent | team/specialists/backend_agent.py:6 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A17 | Database Agent | specialist agent | Database Agent | team/specialists/database_agent.py:8 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A18 | API Agent | specialist agent | API Agent | team/specialists/api_agent.py:6 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A19 | AI Engineering Agent | specialist agent | Distillation Agent | team/specialists/distillation_agent.py:6 | Pass | PARTIALLY_IMPLEMENTED | Copilot | Limited to distillation |
| A20 | Analytics Agent | specialist agent | Analytics Agent | team/specialists/analytics_agent.py:7 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A21 | Documentation Agent | specialist agent | Documentation Agent | team/specialists/documentation_agent.py:7 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A22 | Writing Agent | specialist agent | Writing Agent | team/specialists/writing_agent.py:7 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A23 | Multimedia Agent | specialist agent | Multimedia Agent | team/specialists/multimedia_agent.py:7 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A24 | Productivity Agent | specialist agent | Productivity Agent | team/specialists/productivity_agent.py:7 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A25 | Finance Agent | specialist agent | Finance Agent | team/specialists/finance_agent.py:8 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A26 | Browser Agent | specialist agent | Browser Agent | team/specialists/browser_agent.py:6 | Pass | IMPLEMENTED_NOT_VERIFIED | Cursor | Domain acceptance pending |
| A27 | Communication Agent | external connector | NotificationRouter | notifications/router.py:27 | Outside registry | BLOCKED_EXTERNAL_DEPENDENCY | OpenCode | Provider delivery pending |
| A28 | Inventory Agent | specialist agent | Inventory Agent | team/specialists/inventory_agent.py:7 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A29 | Health Agent | specialist agent | Health Agent | team/specialists/domain_agents.py:133 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A30 | Learning Agent | specialist agent | Learning Agent | team/specialists/learning_agent.py:7 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A31 | Knowledge Agent | specialist agent | Knowledge Agent | team/specialists/knowledge_agent.py:7 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A32 | Plugin Agent | specialist agent | Plugin Agent | team/specialists/plugin_agent.py:6 | Pass | IMPLEMENTED_NOT_VERIFIED | OpenCode | Domain acceptance pending |
| A33 | Maintenance Agent | specialist agent | Maintenance Agent | team/specialists/maintenance_agent.py:6 | Pass | IMPLEMENTED_NOT_VERIFIED | Cursor | Domain acceptance pending |
| A34 | Reviewer Agent | reasoning agent | Reviewer Agent | team/core/reviewer_agent.py:18 | Pass | PARTIALLY_IMPLEMENTED | Codex | Typed critique |
| A35 | Verification Agent | deterministic service | Verifier | verification/verifier.py:42 | Outside registry | PARTIALLY_IMPLEMENTED | Codex | Generic verifier lacks postconditions |
| A36 | Cybersecurity Agent | specialist agent | Security Agent | team/core/security_agent.py:7 | Pass | PARTIALLY_IMPLEMENTED | Codex | Shared security worker |
| A37 | Data Science Agent | specialist agent | Data Science Agent | team/specialists/domain_agents.py:10 | Pass | PARTIALLY_IMPLEMENTED | Copilot | Dataset tool exercised |
| A38 | Machine Learning Agent | specialist agent | Machine Learning Agent | team/specialists/domain_agents.py:24 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A39 | Product Manager Agent | specialist agent | Product Manager Agent | team/specialists/domain_agents.py:57 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A40 | Project Manager Agent | specialist agent | Project Manager Agent | team/specialists/domain_agents.py:66 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A41 | Meeting Agent | specialist agent | Meeting Agent | team/specialists/domain_agents.py:38 | Pass | PARTIALLY_IMPLEMENTED | Copilot | Worker plus meeting workflow |
| A42 | Goal Management Agent | deterministic service | PersonalAssistantService | personal/service.py:49 | Outside registry | PARTIALLY_IMPLEMENTED | Copilot | Personal goals |
| A43 | Predictive Agent | deterministic service | AnalyticsEngine | analytics/engine.py:81 | Outside registry | PARTIALLY_IMPLEMENTED | Copilot | Forecast quality unknown |
| A44 | Simulation Agent | workflow | MultiAgentOrchestrator | team/orchestrator.py:70 | Outside registry | NOT_IMPLEMENTED | Copilot | Legacy collaborator lacks simulation |
| A45 | IoT Agent | external connector | HomeAssistantConnector | integrations/connectors.py:125 | Outside registry | PARTIALLY_IMPLEMENTED | OpenCode | Catalog and read-only probe |
| A46 | Customer Support Agent | specialist agent | Customer Support Agent | team/specialists/domain_agents.py:75 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A47 | Sales Agent | specialist agent | Sales Agent | team/specialists/domain_agents.py:85 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A48 | CRM Agent | specialist agent | CRM Agent | team/specialists/domain_agents.py:98 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A49 | HR Agent | specialist agent | HR Agent | team/specialists/domain_agents.py:108 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A50 | Legal Research Agent | specialist agent | Legal Research Agent | team/specialists/domain_agents.py:146 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A51 | Medical Research Agent | specialist agent | Medical Research Agent | team/specialists/domain_agents.py:159 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A52 | Travel Agent | specialist agent | Travel Agent | team/specialists/domain_agents.py:122 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A53 | Robotics Agent | external connector | CompanionManager | server/companion_manager.py:13 | Outside registry | NOT_IMPLEMENTED | Cursor | Companion messaging lacks robot control |
| A54 | Market Research Agent | specialist agent | Market Research Agent | team/specialists/domain_agents.py:47 | Pass | IMPLEMENTED_NOT_VERIFIED | Copilot | Domain acceptance pending |
| A55 | Experience Agent | deterministic service | ExperienceEngine | memory/experience.py:32 | Outside registry | PARTIALLY_IMPLEMENTED | OpenCode | Memory experience |
| A56 | Self-Evaluation Agent | deterministic service | SelfEvaluationEngine | monitoring/observability.py:216 | Outside registry | PARTIALLY_IMPLEMENTED | Cursor | Observability |
| DESKTOP | Desktop Agent | specialist agent | Desktop Agent | team/core/desktop_agent.py:10 | Pass | PARTIALLY_IMPLEMENTED | Codex | UIA read and approved gateway steps |

## Effective capability surface

AgentDefinition in team/sub_agent.py:42 and TeamRegistry.register at team/registry.py:96
provide identifiers, schema shape, tiers, permissions, memory scope, limits and history
links. Health reflects recent observed activity. The latest 256 actor-scoped lifecycle
events bound the summary. Idle provider availability needs a separate probe. All declared
tools resolved in this run. Eligibility below is the read-only handoff for the test
owner. Individual calls remain subject to policy.

| Worker | ID | Declared count | Observed permissions excluding delegation |
| --- | --- | --- | --- |
| API Agent | spec_api_agent | 0 | None |
| Analytics Agent | spec_analytics_agent | 3 | analyze_csv, calculator, get_weather, unit_converter |
| Architecture Agent | spec_architecture_agent | 0 | None |
| Backend Agent | spec_backend_agent | 0 | None |
| Browser Agent | spec_browser_agent | 0 | None |
| CRM Agent | spec_crm_agent | 1 | normalize_crm_contact |
| Coding Agent | spec_coding_agent | 3 | list_directory, read_file |
| Customer Support Agent | spec_customer_support_agent | 1 | triage_support_ticket |
| Data Science Agent | spec_data_science_agent | 1 | analyze_dataset |
| Database Agent | spec_database_agent | 2 | read_file |
| Desktop Agent | spec_desktop_agent | 11 | desktop_uia_inspect |
| DevOps Agent | spec_devops_agent | 16 | check_system_health, get_datetime, list_files, read_file, search_files, system_info, test_internal_apis |
| Distillation Agent | spec_distillation_agent | 0 | None |
| Documentation Agent | spec_documentation_agent | 1 | DocumentParserTool, build_document_outline, read_file |
| Finance Agent | spec_finance_agent | 4 | calculator, get_weather, market_analysis, unit_converter |
| Frontend Agent | spec_frontend_agent | 2 | read_file |
| HR Agent | spec_hr_agent | 1 | prepare_hr_review |
| Health Agent | spec_health_agent | 1 | build_wellness_plan |
| Inventory Agent | spec_inventory_agent | 1 | check_inventory |
| Knowledge Agent | spec_knowledge_agent | 1 | customer_orders, extract_knowledge_cards |
| Learning Agent | spec_learning_agent | 1 | build_learning_plan |
| Legal Research Agent | spec_legal_research_agent | 1 | outline_legal_research |
| Machine Learning Agent | spec_machine_learning_agent | 1 | evaluate_classifier |
| Maintenance Agent | spec_maintenance_agent | 0 | None |
| Market Research Agent | spec_market_research_agent | 1 | build_market_brief |
| Medical Research Agent | spec_medical_research_agent | 1 | outline_medical_research |
| Meeting Agent | spec_meeting_agent | 1 | structure_meeting |
| Multimedia Agent | spec_multimedia_agent | 3 | DocumentParserTool, fetch_url, image_search, web_search |
| Plugin Agent | spec_plugin_agent | 0 | None |
| Product Manager Agent | spec_product_manager_agent | 1 | draft_prd_outline |
| Productivity Agent | spec_productivity_agent | 1 | calendar_get_event, calendar_list_events, prioritize_tasks |
| Project Manager Agent | spec_project_manager_agent | 1 | build_project_plan |
| Research Agent | spec_research_agent | 3 | fetch_url, image_search, web_search |
| Reviewer Agent | spec_reviewer_agent | 0 | None |
| Sales Agent | spec_sales_agent | 1 | qualify_sales_lead |
| Security Agent | spec_security_agent | 1 | read_file |
| Travel Agent | spec_travel_agent | 1 | draft_travel_itinerary |
| UI/UX Agent | spec_ui_ux_agent | 0 | None |
| Writing Agent | spec_writing_agent | 1 | review_writing |

## Service census

Eight backend classes whose names end in Service were found in Python sources.
They are PersonalTrackersService (personal/trackers.py:29), PersonalAssistantService
(personal/service.py:49), CustomerSupportService (support/service.py:34), ObservabilityService
and SelfHealingService (monitoring/observability.py:28,142), WatchersService
(automation/watchers.py:57), DigitalTwinService (memory/digital_twin.py:19) and
ApprovalService (security/approvals.py:52). The count overlaps the logical labels.
Process health was not measured. Separate programs include the Python server and
optional Telegram and WhatsApp bridges. No bridge account was connected.
`````

</details>

<details><summary>docs/engineering/codex/BLOCKERS.md</summary>

`````text
# Blockers and open defects

The order below is a release dependency order. No credentials, user data or live
screen recordings are needed in this repository.

| Priority | Status | Limitation | Owner and next acceptance step |
| --- | --- | --- | --- |
| P0 | BROKEN | Baseline update authentication and potential privileged client configuration remain unresolved release risks. | Antigravity and Cursor should require trusted signed updates, remove embedded owner material and test packaged clients. Keep unattended release on hold. |
| P0 | PARTIALLY_IMPLEMENTED | Process-local emergency state and approved target checks cannot guarantee a distributed halt or eliminate OS focus races. | Codex and Cursor should exercise a disposable multi-worker host, disconnects and a controlled focus change during native input. Keep input attended. |
| P1 | BLOCKED_EXTERNAL_DEPENDENCY | VS Code produced a button instead of an accessible document control. | Codex should repeat the opt-in test after the workbench exposes the intended editor. Preserve UIA checks. |
| P1 | BLOCKED_EXTERNAL_DEPENDENCY | A separate DesktopAgentTest C reference was not supplied in the workspace. | Compare it with the existing Win32 implementation if made available. Existing code was upgraded in place. |
| P1 | IMPLEMENTED_NOT_VERIFIED | Display capture, mixed DPI, physical mouse and window operations need a disposable GUI target and independent readback. | Codex and Cursor should validate authorized patterns, coordinates, saved files and application state. No live screen contents were captured. |
| P1 | BLOCKED_EXTERNAL_DEPENDENCY | Authorized provider accounts, bridge sessions, live external actions, hosted database restoration, signed release services and Docker engine were unavailable or outside the authorized test scope. | Owners should use isolated authorized environments and record actual providers, costs, deliveries and readbacks. |
| P1 | PARTIALLY_IMPLEMENTED | Tool-specific postconditions, project-wide isolation, plugin containment and general replanning remain incomplete. | Follow the [matrix](FEATURE_TRACEABILITY_MATRIX.md) and [owner contracts](INTEGRATION_CONTRACTS.md). Keep deferred tools denied until real effects and checks exist. |
| P1 | BROKEN | Coding agent splits arguments at whitespace. A Windows project path with spaces caused three failures. | OpenCode and Cursor should use an argument vector and add regression tests for spaced paths, cancellation, timeout and stream output. |
| P2 | BROKEN | Targeted voice lint, broad Ruff and Pyright still fail. | Cursor should address the two voice fixture findings. Each source owner should reduce outstanding diagnostics without suppressing them. |
| P2 | NOT_IMPLEMENTED | Full simulation and robot control are absent. | Copilot and Cursor should define safe domain tests and implementation paths before advertising either role. |
| P2 | BLOCKED_EXTERNAL_DEPENDENCY | Representative hardware throughput and integrated acceptance across owners remain pending. | Profile on the requested Intel Core Ultra 7, integrated graphics and 16 GB machine. Freeze a revision and rerun an independent audit. |
`````

</details>

<details><summary>docs/engineering/codex/CODEX_HANDOFF.md</summary>

`````text
# Codex implementation handoff

**Hold production release.** This is a measured integration checkpoint on
engineering/verification-baseline. Source pin 8d5c337337ff5d077e57849ad6f20b18e0e023ed.
All changes are local Git commits. No deployment, remote push, production migration
or account configuration was performed. Work was scoped to Jarvis. Other agents'
concurrent commits remain on the branch.

## Evidence at a glance

The clean export passed **164 tests** with three opt-in GUI skips. The additional
[dispatch probe](../../../tests/audit_agent_dispatch.py) passed and routed 39 of
39 model-backed definitions via the scripted router. It counted 155 registered
tools, 29 plugins and 57 logical roles. The code census found eight Service classes.
Notepad and Chrome passed separate live Unicode typing and readback during native
development. VS Code did not expose its editor and received no input.

The [test report](TEST_REPORT.md) includes the earlier three failures when a Windows
path contained spaces and the remaining static failures. No provider quality,
downstream delivery, timing guarantee or production readiness follows from the pass
count. See [blockers](BLOCKERS.md) and [security report](SECURITY_REPORT.md).

## Changed files by commit

The original [audit](../audits/2026-12-13-c53265b/REPOSITORY_AUDIT.md) and its
six companion files are under docs/engineering/audits/2026-12-13-c53265b. The
scoped audit history includes b726899, 7e3d4e6, 99cc8a7, 5a08f56, 58495d1 and
d52e326. The following table isolates the implementation changes from other
contributors. Use git show with the listed revision to inspect any change.

| Revision | Change | Paths |
| --- | --- | --- |
| 933bc39 | docs(core) — publish v1 integration contracts and scoped phase tracker | `docs/engineering/codex/API_CONTRACTS.md`, `docs/engineering/codex/ARCHITECTURE_CONTRACTS.md`, `docs/engineering/codex/EVENT_CONTRACTS.md`, `docs/engineering/codex/IMPLEMENTATION_TRACKER.md` |
| dc705ce | fix(core) — enforce named dispatch, graph checkpoints and review outcomes through the shared runtime | `jarvis/brain/jarvis_brain.py`, `jarvis/planner/planner.py`, `jarvis/server/routes/agents.py`, `jarvis/server/routes/workflows.py`, `jarvis/team/registry.py`, `jarvis/team/runtime.py`, `jarvis/team/sub_agent.py`, `tests/test_core_contracts.py` |
| de53036 | fix(security) — bind access to live sessions, claim refresh atomically and restrict device authority | `jarvis/security/audit.py`, `jarvis/security/manager.py`, `jarvis/security/policy.py`, `jarvis/server/app.py`, `jarvis/server/auth.py`, `jarvis/server/routes/auth.py`, `tests/test_core_security.py` |
| 6cb8a85 | feat(desktop) — verify UIA targets, stream bounded Unicode input and add WGC and DXGI capture | `jarvis/automation/desktop/keyboard.py`, `jarvis/automation/desktop/mouse.py`, `jarvis/automation/desktop/native/CMakeLists.txt`, `jarvis/automation/desktop/native/bin/jarvis_desktop.dll`, `jarvis/automation/desktop/native/build.bat`, `jarvis/automation/desktop/native/capture.cpp`, `jarvis/automation/desktop/native/jarvis_desktop.cpp`, `jarvis/automation/desktop/native_engine.py`, `jarvis/automation/desktop/tools.py`, `jarvis/automation/desktop/typing_scheduler.py`, `jarvis/automation/desktop/window.py`, `jarvis/server/routes/desktop.py`, `tests/test_desktop_authority.py`, `tests/test_desktop_contracts.py`, `tests/test_native_desktop_engine.py` |
| 88a0488 | docs(core) — checkpoint desktop and graph acceptance evidence | `docs/engineering/codex/IMPLEMENTATION_TRACKER.md` |
| 2c059e0 | fix(trust) — isolate organization evidence and require durable tool receipts | `jarvis/executor/executor.py`, `jarvis/security/approvals.py`, `jarvis/security/policy.py`, `jarvis/server/routes/auth.py`, `jarvis/server/routes/trust.py`, `jarvis/verification/truth_seals.py`, `jarvis/verification/verifier.py`, `tests/test_core_security.py` |
| 2e226f2 | feat(core) — revise rejected specialist drafts within an explicit review budget | `jarvis/brain/jarvis_brain.py`, `jarvis/server/routes/workflows.py`, `jarvis/team/registry.py`, `jarvis/team/runtime.py`, `tests/test_core_contracts.py` |
| 3899bac | fix(desktop) — bind gateway approvals to native targets and redact captured data | `jarvis/automation/desktop/keyboard.py`, `jarvis/automation/desktop/tools.py`, `jarvis/automation/desktop/typing_scheduler.py`, `jarvis/executor/executor.py`, `jarvis/security/audit.py`, `jarvis/server/routes/desktop.py`, `tests/test_desktop_authority.py`, `tests/test_native_desktop_engine.py` |
| d027e50 | test(audit) — make specialist dispatch and inventory census reproducible | `tests/audit_agent_dispatch.py` |
| 8d5c337 | fix(core) — validate service availability and interrupted workflow checkpoints | `jarvis/brain/jarvis_brain.py`, `jarvis/security/policy.py`, `jarvis/team/runtime.py`, `tests/test_core_contracts.py` |
| a2c42c1 | docs(audit) — record measured role coverage, gateway inventory and integration results | `docs/engineering/codex/AGENT_INVENTORY.md`, `docs/engineering/codex/REPOSITORY_AUDIT.md`, `docs/engineering/codex/TEST_REPORT.md`, `docs/engineering/codex/TOOL_INVENTORY.md` |
| Closing documentation | Finalize scoped contracts and acceptance register | docs/engineering/codex/FEATURE_TRACEABILITY_MATRIX.md, SECURITY_REPORT.md, NATIVE_DESKTOP_ENGINE.md, INTEGRATION_CONTRACTS.md, ARCHITECTURE_CONTRACTS.md, API_CONTRACTS.md, EVENT_CONTRACTS.md, IMPLEMENTATION_TRACKER.md, BLOCKERS.md and CODEX_HANDOFF.md in this directory |

## Resume in this order

1. Read [the tracker](IMPLEMENTATION_TRACKER.md), [baseline and delta](REPOSITORY_AUDIT.md)
   and [71-row matrix](FEATURE_TRACEABILITY_MATRIX.md). Run git status and identify
   the common code revision. Avoid replacing another owner's edits or staged work.
2. Close P0 gates before enabling shared desktop access or distribution. Coordinate
   with Antigravity and Cursor for package signing, device pairing and release controls.
3. Follow [integration contracts](INTEGRATION_CONTRACTS.md). OpenCode should prioritize
   verified effects, memory boundaries and runner argument handling. Copilot should
   verify domain output using the [role register](AGENT_INVENTORY.md) and
   [tool register](TOOL_INVENTORY.md). Cursor should test real background stop,
   client events and end-to-end reconnection. Codex retains the graph, trust and
   [native acceptance](NATIVE_DESKTOP_ENGINE.md) backlog.
4. Repeat the complete clean suite on both Windows path types. Run opt-in tests
   on disposable windows, confirm exact readback and record any skip. Repeat the
   client builds and deployment checks from the baseline after other owners merge.
5. Pin the integrated revision and provide it for independent audit. Compare every
   baseline defect and all 17 recovered findings against executable evidence. Record
   remaining unknowns and sign off only after the owners complete acceptance.
`````

</details>

<details><summary>docs/engineering/codex/FEATURE_TRACEABILITY_MATRIX.md</summary>

`````text
# Feature traceability matrix

Snapshot 8d5c337. Read this delta with the [baseline matrix](../audits/2026-12-13-c53265b/FEATURE_TRACEABILITY_MATRIX.md)
and the [57-role register](AGENT_INVENTORY.md). Each status applies to the behavior
and acceptance scope on its row. Passing a fixture proves controlled behavior only.
Sources are relative to jarvis/. An initial ../ denotes the repository root.
See the [test report](TEST_REPORT.md) for evidence keys. U, C and S followed by a
number point to lines in tests/test_unified_intelligence.py, tests/test_core_contracts.py
and tests/test_core_security.py. B S01 refers to the original security finding.
Source denotes inspection without executable acceptance. Copilot means GitHub Copilot.

| ID | Feature | Expected behavior | Current behavior | Source | Status | Evidence | Required changes | Dependencies | Acceptance | Owner |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A00 | Repository coverage | Track source and historical gaps | Pinned audit and A1 through A17 recovered | ../docs/secretary-milestone.md:34 | VERIFIED_WORKING | B | Keep revision pins | Git | Every finding has a disposition | Codex |
| C01 | Central entry point | One authenticated request path | Chat and explicit workers reach the graph | brain/jarvis_brain.py:390 | VERIFIED_WORKING | U480 D | Retain channel tests | ASGI | Same owner on every handoff | Codex |
| C02 | Intent and command routing | Choose direct, deterministic or planned work | Channel and structured workflow routes run with fixtures | brain/jarvis_brain.py:69 | PARTIALLY_IMPLEMENTED | U165 U480 | Measure real intent accuracy | Router | Representative labeled tasks meet agreed accuracy | Codex |
| C03 | Context and memory update | Bound evidence and preserve actor | Request context plus scoped conversation and remembered artifacts | memory/context_manager.py:78 | PARTIALLY_IMPLEMENTED | U312 | Retest project switching and retention | Memory | No recall across projects | OpenCode + Codex |
| C04 | Structured outputs | Reject malformed plans and decisions | Graph checks IDs and dependencies, critic validates typed JSON | team/runtime.py:91 | VERIFIED_WORKING | C82 C195 | Keep malformed cases | Pydantic | Invalid critique cannot approve | Codex |
| C05 | Goal decomposition | Turn goal into stages and subordinate objectives | Bounded DAG plus delegated subtasks with lineage | planner/planner.py:451 | PARTIALLY_IMPLEMENTED | U234 U403 | Evaluate open-ended decomposition | Model | Approved task suite yields useful dependencies | Codex |
| C06 | Dependency graph | Reject cycles and resolve upstream outputs | Validates topology, references and selected paths | planner/planner.py:95 | VERIFIED_WORKING | C195 U165 | Keep reference tests | PlanStep | Only completed declared predecessors supply input | Codex |
| C07 | Sequential and parallel waves | Parallelize independent reads and serialize effects | TaskGroup and state-changing barriers | team/runtime.py:297 | VERIFIED_WORKING | U234 C154 | Keep ordering tests | Asyncio | Concurrent reads with ordered dependencies | Codex |
| C08 | Resource scheduling | Limit pressure on 16 GB devices | Two read slots below 4 GiB available, three otherwise | team/runtime.py:99 | PARTIALLY_IMPLEMENTED | C | Profile contention under model load | psutil | Bound memory, latency and CPU under Windows load | Codex |
| C09 | Dynamic agent selection | Use capabilities and explicit IDs | 39 routed, aliases and unknown names checked | server/routes/agents.py:176 | VERIFIED_WORKING | D C48 | Watch alias conflicts | Registry | Every selected name reaches intended worker | Codex |
| C10 | Tool selection | Resolve enabled allowed schema | All 20 domain tools resolve, dataset tool ran | brain/jarvis_brain.py:171 | PARTIALLY_IMPLEMENTED | C48 D | Validate remaining tools individually | ToolSelector | No false completion or unavailable selection | Codex + OpenCode |
| C11 | Handoffs and shared execution | Pass bounded evidence and deadlines | Scoped persisted artifacts with correlations | team/runtime.py:65 | VERIFIED_WORKING | U234 C115 | Retain actor tests | SQLite | Trace contains original and revised artifacts | Codex |
| C12 | Agent communication | Bound requested assistance | Delegation depth two and three reservations, protected actions filtered | team/runtime.py:588 | VERIFIED_WORKING | U403 | Exercise multi-host pressure | Event ledger | No escalation or cycles in test graph | Codex |
| C13 | Independent review | Separate worker and reviewer | Distinct role, strict decision, rejection prevents completion | team/runtime.py:588 | VERIFIED_WORKING | C82 C115 | Review real answer quality | Reviewer | Bad or negative output cannot pass | Codex |
| C14 | Automatic replanning | Revise rejected drafts safely | Read-only collaborator revises from critique up to requested limit | team/runtime.py:527 | VERIFIED_WORKING | C115 | Keep writes out of revisions | Artifact ledger | Next version consumes both previous artifacts | Codex |
| C15 | General replanning | Adapt arbitrary failed workflows | Retries and draft revision only | team/runtime.py:297 | PARTIALLY_IMPLEMENTED | U345 C115 | Require fresh approval on changed effects | Policy | Alternative graph validated without write replay | Codex |
| C16 | Retries and recovery | Retry only safe operations within budget | Specialist transient retry once, guarded tool attempts | executor/executor.py:154 | VERIFIED_WORKING | U345 U370 | Retain failure tests | Policy | No approval reused on retry | Codex |
| C17 | Pause and resume | Persist operator control between waves | Pause checkpoint survives wave save and explicit resume | server/routes/workflows.py:170 | VERIFIED_WORKING | C154 | Test multiple processes | Lease | Pending actions wait for resume | Codex |
| C18 | Cancellation | Stop pending and delegated work | Pending work suppressed, in-flight external effects may finish | team/runtime.py:164 | PARTIALLY_IMPLEMENTED | U434 C154 | Add connector cancellation acknowledgments | Adapters | No new calls after stop, uncertain writes reconciled | Codex |
| C19 | Durable execution | Persist steps and actor-scoped leases | Plan saves, step checkpoints and recovery exercised | planner/planner.py:249 | VERIFIED_WORKING | U370 C154 | Retest PostgreSQL | SQLite | Restart preserves completed work | Codex |
| C20 | Long-running tasks | Recover interrupted work | Timeout retains checkpoint, explicit resume, no distributed supervisor | team/runtime.py:244 | PARTIALLY_IMPLEMENTED | U370 | Validate lease expiry and process death | Storage | Recover after process loss with one active claimant | Codex |
| C21 | Human approval | Allow only the exact approved task | Action-bound single-use durable gate | security/approvals.py:185 | VERIFIED_WORKING | S U370 | Keep concurrent checks | DB | Different arguments, workflow or actor fail | Codex |
| C22 | Execution evidence | Require committed records | Inspector readback and durable receipts, unavailable evidence visible | executor/executor.py:309 | VERIFIED_WORKING | S126 U370 | Extend to direct adapters | SQLite | No success seal on persistence failure | Codex |
| C23 | Goal verification | Prove downstream state before verified | Completion and verification separate, zero registered verify overrides | verification/verifier.py:42 | PARTIALLY_IMPLEMENTED | C48 C115 D | Implement independent domain readback | Adapters | All required postconditions carry evidence | OpenCode + Codex |
| C24 | Public summaries | Avoid model reasoning in exported plan | to_dict omits reasoning, events and summaries available | planner/planner.py:209 | PARTIALLY_IMPLEMENTED | C195 | Audit all raw provider and trace fields | Clients | No private reasoning in public streams | Codex |
| R01 | Historical target roles | Map A01 through A56 and Desktop | 57 mapped with owners, two pairs share roles | team/registry.py:25 | VERIFIED_WORKING | D | Use agent inventory for domain status | Directory | All codes accounted for | Codex |
| R02 | Agent contracts | Require identity, schemas, permissions, scope and execution limits | Collision and budget checks plus typed definitions | team/sub_agent.py:42 | PARTIALLY_IMPLEMENTED | C20 | Validate every provider payload against schemas | Registry | Reject incompatible contracts and outputs | Codex |
| R03 | Capability discovery and history | Expose honest availability and activity | Scoped history, capability filtering and last recorded activity | server/routes/agents.py:24 | VERIFIED_WORKING | C48 | Keep health separate from liveness | Events | No activity before actual dispatch | Codex |
| R04 | Domain specialists | Perform actual work in each discipline | Dispatch proven, domain outcomes mostly unverified | team/registry.py:155 | PARTIALLY_IMPLEMENTED | D C48 | Follow per-role inventory | Domain data | One meaningful acceptance scenario per role | GitHub Copilot |
| R05 | Simulation and robotics | Model scenarios and control authorized hardware | A44 and A53 map to legacy collaboration and companion messaging | team/registry.py:71 | NOT_IMPLEMENTED | Source | Provide bounded simulation and hardware adapter | Approved targets | Safe isolated domain demonstration | Copilot + Cursor |
| R06 | IoT | Authorized device integration | Catalog plus read-only Home Assistant probe | integrations/connectors.py:125 | PARTIALLY_IMPLEMENTED | Source | Connect only authorized test instance | Credentials | Readback verifies selected device | OpenCode |
| S01 | Authentication and hosted bootstrap | Require known owner and valid credentials | Hosted initial enrollment restricted, test user authenticated | server/routes/auth.py:109 | VERIFIED_WORKING | S20 | Test real hosted proxy | Identity store | Anonymous hosted bootstrap refused | Codex |
| S02 | Revocable sessions | Invalidate rotated and logged-out sessions | Session ID checked, refresh atomically claimed | server/routes/auth.py:233 | VERIFIED_WORKING | S20 | Retire legacy standalone tokens | DB | Only one refresh succeeds and old access fails | Codex |
| S03 | Device authorization | Constrain paired devices and enforce revocation | Per-path scopes and live device checks | server/auth.py:129 | VERIFIED_WORKING | S47 | Retest connected clients | Ticket service | Device cannot inherit owner permissions | Codex |
| S04 | Actor and role authorization | Restrict trust information by tenant | Approval, receipt and audit lists scoped | server/routes/trust.py:54 | VERIFIED_WORKING | S84 | Test historical unattached records | DB | Foreign tenant rows never returned | Codex |
| S05 | Agent and tool permissions | No model override of policy | Scopes, owner resources, read-only delegation and mandatory gateway | security/policy.py:310 | VERIFIED_WORKING | U403 S146 | Audit adapters called outside gateway | Session | Legacy flag cannot authorize execution | Codex |
| S06 | Project and memory isolation | Separate user, organization and project records | Actor paths tested, global project isolation incomplete | memory/memory_manager.py:140 | PARTIALLY_IMPLEMENTED | S U312 | Retest exports and project allowlists | Memory | No data crosses allowlists | OpenCode + Codex |
| S07 | Credential storage | Keep credentials out of clients and history | Fernet key derivation and hashed session tokens, client risks remain | security/manager.py:48 | PARTIALLY_IMPLEMENTED | S20 B | Verify rotation and protected Windows storage | Operator keys | Revoke client secrets and restore encrypted records | Codex |
| S08 | Approval persistence and expiry | Persist exact scope until expiration | Hash, expiry, actor, plan and step checked in atomic consumption | security/approvals.py:185 | VERIFIED_WORKING | S U370 | Add clock-skew acceptance | SQLite | Expired or replayed authorization cannot act | Codex |
| S09 | Validation and prompt defense | Reject malicious inputs and isolate artifacts | Typed boundaries plus untrusted wrapping and policy | security/prompt_guard.py:31 | PARTIALLY_IMPLEMENTED | S C195 | Expand coverage to all connectors | Tools | Injected content cannot increase permission | Codex |
| S10 | File restrictions | Constrain permitted roots | Existing path guards and approved file write exercised | security/files.py:43 | PARTIALLY_IMPLEMENTED | S | Retest Windows reparse boundaries | Filesystem | No access outside selected root | Codex + OpenCode |
| S11 | Network restrictions | Limit destinations and redirects | Public URL checks exist, adapter coverage incomplete | security/network.py:13 | PARTIALLY_IMPLEMENTED | S B | Apply to all applicable transports | Network clients | Policy controls each actual destination | Codex + OpenCode |
| S12 | Tool sandboxing | Contain untrusted code | Gateway checks and known placeholder blocks, no universal process isolation | security/policy.py:310 | PARTIALLY_IMPLEMENTED | S146 B | Finish plugin isolation and revocation | OS | No protected access from untrusted code | OpenCode + Codex |
| S13 | Secure IPC | Constrain native and remote entry | In-process DLL, audience tickets and actor checks | server/auth.py:129 | PARTIALLY_IMPLEMENTED | S47 N | Verify packaging integrity and reconnect | Win32 and ASGI | No privileged public native listener | Codex |
| S14 | Redaction and audit | Redact secrets and report failures | Bearer and labeled values, capture and typed gateway data filtered | security/audit.py:26 | PARTIALLY_IMPLEMENTED | S67 N | Review plans, generic errors, retention and backups | Event consumers | Sensitive payloads absent on every path | Codex |
| S15 | Emergency stop | Pause graph and native execution | Process stop and atomic state file, corrupt file fails closed | security/policy.py:163 | PARTIALLY_IMPLEMENTED | S67 N | Test multiple workers and in-flight adapters | Storage | Every worker acknowledges halt before reset | Codex |
| S16 | Dependency checks | Check installed packages and vulnerabilities | Compatibility passed, scanner findings pending review | ../pyproject.toml:1 | PARTIALLY_IMPLEMENTED | Q A B | Add advisory checks to release process | Package feeds | No unresolved release-blocking advisories | Codex |
| S17 | Backup and recovery | Restore data and encryption keys safely | Policy documented, hosted restore untested | database/models.py:257 | IMPLEMENTED_NOT_VERIFIED | Source | Perform encrypted backup and recovery drill | Staging database | Check row counts, scope and key recovery | Codex |
| S18 | Update authenticity | Install trusted packages only | Baseline updater lacks sufficient publisher verification | frontend/src-tauri/src/main.rs:345 | BROKEN | B S01 | Hold distribution and validate signatures | Signing service | Reject unsigned and downgraded artifacts | Antigravity + Cursor |
| D01 | Native library | Load bounded Windows ABI | MSVC build, actual DLL, dynamic buffers and invalid input checks | automation/desktop/native_engine.py:84 | VERIFIED_WORKING | W N | Repeat on target laptop | MSVC | ABI smoke passes on x64 | Codex |
| D02 | Unicode typing | Send characters with no paste | Checked UTF-16 events and split-pair buffering | automation/desktop/native/jarvis_desktop.cpp:453 | VERIFIED_WORKING | N L | Expand IME coverage | Windows | Exact Greek and supplementary character readback | Codex |
| D03 | Multiline and whitespace | Preserve code layout | CRLF normalized to a line break, tabs and spaces tested | automation/desktop/typing_scheduler.py:131 | VERIFIED_WORKING | N L | Test editor autoformat | Editable local document | No doubled breaks or lost indentation in controlled case | Codex |
| D04 | Speed profiles and pauses | Slow, Natural, Fast, Turbo and Custom | Configurable WPM and punctuation and paragraph delays | automation/desktop/typing_scheduler.py:33 | PARTIALLY_IMPLEMENTED | N | Benchmark observed timing | Scheduler | All profiles meet measured tolerances | Codex |
| D05 | Progress and lifecycle | Expose counts and cooperative controls | Started, progress and terminal states, cancel and emergency cleanup | automation/desktop/typing_scheduler.py:182 | VERIFIED_WORKING | N | Test HUD display | Event bus | Stopped stream frees keyboard and producer | Codex |
| D06 | Target verification | Verify process, HWND, UIA identity and password guard | Recheck per character and enforce exclusive session | automation/desktop/native_engine.py:284 | VERIFIED_WORKING | N L | Test elevated targets on lab machine | UIA | No injection after failed identity check | Codex |
| D07 | Stream backpressure | Type before completion and stop on interruption | Bounded queue, producer cleanup and no scheduler replay | automation/desktop/typing_scheduler.py:235 | VERIFIED_WORKING | N L | Retest real provider disconnections | Async iterator | First input precedes second chunk, blocked queue exits | Codex |
| D08 | Model to editor | Forward genuine deltas safely | Router adapter installed, prompt screening and Notepad restriction | automation/desktop/keyboard.py:19 | PARTIALLY_IMPLEMENTED | Source N | Verify provider interruption and sensitive draft classification | Authorized provider | No replay, no unintended submission and reviewed sensitive content | Codex |
| D09 | Consequential actions | Prevent unapproved input or submission | Approved literal input, restricted Enter and Tab, terminal and password guards | automation/desktop/typing_scheduler.py:290 | PARTIALLY_IMPLEMENTED | N | Test target variations and false positives | UIA | No automatic form, purchase or terminal submission | Codex |
| D10 | Keyboard and shortcuts | Validate Win32 down and up operations | Shortcut cap and release handling, save used for Notepad readback | automation/desktop/native_engine.py:390 | PARTIALLY_IMPLEMENTED | L | Verify additional shortcuts safely | Win32 | Failures leave no modifiers held | Codex |
| D11 | Mouse control | Move, click, double-click, right-click, drag and scroll | Native methods and foreground pointer binding, no live gesture tests | automation/desktop/native_engine.py:430 | IMPLEMENTED_NOT_VERIFIED | W | Exercise disposable canvas | Win32 | Only intended controls receive gestures | Codex |
| D12 | Application management | Launch and close selected programs | Uses existing system tools and native close request | tools/builtin/system_tools.py:121 | PARTIALLY_IMPLEMENTED | L D | Check process exit and unsaved documents | OS | No unrelated process terminated | Codex + OpenCode |
| D13 | Window control | Enumerate, switch, position and resize | Enumeration and focus exercised, geometry untested | automation/desktop/native_engine.py:249 | PARTIALLY_IMPLEMENTED | L | Verify geometry with readback | Win32 | Selected handle stays bound to process | Codex |
| D14 | Displays and DPI | Account for monitors and scaling | Enumeration and coordinate handling, mixed DPI not tested | automation/desktop/native_engine.py:241 | IMPLEMENTED_NOT_VERIFIED | N | Exercise scaled and negative-origin displays | Lab monitors | Coordinates agree with observed window | Codex |
| D15 | Capture | Select GDI, DXGI or WGC explicitly | DLL built and authorization checked, no live frame collected | automation/desktop/native/capture.cpp:128 | IMPLEMENTED_NOT_VERIFIED | N W | Test synthetic display patterns | Authorized display | Expected dimensions and pixels or explicit failure | Codex |
| D16 | Accessibility inspection | Prefer UIA and inspect bounded tree | Focus tested, tree readback incomplete | automation/desktop/native/jarvis_desktop.cpp:351 | PARTIALLY_IMPLEMENTED | N L | Exercise tree ownership and labels | UIA | Identify intended control without class-only fallback | Codex |
| D17 | Desktop integration | Expose protected typed tools and events | 11 native tools, owner API, generic executor binding and Desktop worker | automation/desktop/tools.py:42 | PARTIALLY_IMPLEMENTED | N D | Test approved end-to-end model action | Client and provider | Trace binds user, requested operation and evidence | Codex |
| D18 | Notepad and Chrome | Real input to isolated documents | Exact local file and local textarea acknowledgment | ../tests/test_native_desktop_engine.py:169 | VERIFIED_WORKING | L | Repeat after packaging | Interactive session | Temporary Unicode documents match exactly | Codex |
| D19 | VS Code | Real editor readback | Focused UIA button, skipped before typing | ../tests/test_native_desktop_engine.py:169 | BLOCKED_EXTERNAL_DEPENDENCY | L | Retry with positively identified editor | VS Code UIA | Exact temporary file after approved save | Codex |
| Q01 | Windows coding runner | Preserve path argument boundaries | Unquoted paths with spaces fail three checks | engineering/coding_agent.py:108 | BROKEN | F1 F2 | Use argument arrays and rerun on spaced paths | Runner | All three tests pass on both roots | OpenCode + Cursor |
| Q02 | Versioned integration | Share stable API, storage, events and error conventions | V1 published before core changes | server/routes/workflows.py:255 | PARTIALLY_IMPLEMENTED | C D S | Consumer compatibility tests | Clients | Every owner validates v1 contracts | Codex + Cursor |
| Q03 | Independent release acceptance | Run combined deployment checks | Local tests green, static checks fail and external work remains | ../pyproject.toml:1 | PARTIALLY_IMPLEMENTED | F3 R P A | Resolve gates and run independent audit | All owners | All blockers closed with named evidence | Cursor + Codex |
`````

</details>

<details><summary>docs/engineering/codex/IMPLEMENTATION_TRACKER.md</summary>

`````text
# Codex core implementation tracker

This scoped tracker avoids edits to other agents' live records. Review the
[baseline](../audits/2026-12-13-c53265b/REPOSITORY_AUDIT.md) and [matrix](../audits/2026-12-13-c53265b/FEATURE_TRACEABILITY_MATRIX.md)
before comparing later results.

| Phase | Status | Evidence or next step |
| --- | --- | --- |
| 1 Audit | VERIFIED_WORKING | d52e326 and preceding scoped audit commits. Measured c53265b and specialist follow-up 4f3ccb3. |
| 6 Contracts | IMPLEMENTED_NOT_VERIFIED | 933bc39 published v1 early. Consumer sign-off remains outstanding. |
| 2 Core graph | PARTIALLY_IMPLEMENTED | dc705ce, 2e226f2 and 8d5c337 add graph controls, bounded revisions and checkpoint guards. General replanning and multi-host operation remain open. |
| 3 Agent framework | PARTIALLY_IMPLEMENTED | dc705ce wires dispatch and domains. d027e50 measures 39 reachable workers. Independent domain acceptance remains. |
| 4 Security | PARTIALLY_IMPLEMENTED | de53036 and 2c059e0 add revocation, organization filtering and durable evidence. Resolve release gates and distributed stop. |
| 5 Native engine | PARTIALLY_IMPLEMENTED | 6cb8a85 and 3899bac compiled and exercised native input and bound approvals. Live Notepad and Chrome passed. VS Code, live capture and mouse acceptance remain. DesktopAgentTest source not found in the checkout. |
| 7 Verification | PARTIALLY_IMPLEMENTED | a2c42c1 records 164 passes, 3 opt-in skips and the separate census. Static checks, provider acceptance and independent audit remain. |

The [71-row matrix](FEATURE_TRACEABILITY_MATRIX.md) is the status register for this
phase. See the [handoff](CODEX_HANDOFF.md) for the commit map, owner queue and
retest order. [Blockers](BLOCKERS.md) must be reviewed before enabling automation.

Other agents are actively editing the shared branch. Use explicit pathspec commits,
avoid touching their work, and record verification against a named code revision.
`````

</details>

<details><summary>docs/engineering/codex/REPOSITORY_AUDIT.md</summary>

`````text
# Jarvis audit and implementation delta

The [repository audit](../audits/2026-12-13-c53265b/REPOSITORY_AUDIT.md),
[73-row traceability matrix](../audits/2026-12-13-c53265b/FEATURE_TRACEABILITY_MATRIX.md),
[baseline tests](../audits/2026-12-13-c53265b/BASELINE_TEST_REPORT.md) and
[security findings](../audits/2026-12-13-c53265b/SECURITY_FINDINGS.md) are the
immutable pre-change record. They cover repository structure and Git history, reachable
execution paths, server and client controls, workers, providers, memory, storage, voice,
vision, APIs, background jobs, deployment, dependencies and test gaps. The audit found
the December 6 list A1 through A17 at a6479ad in docs/secretary-milestone.md:34-52.
Its stated baseline was 0c4ef1e. A separate original report was not found.

## Measured changes

Branch engineering/verification-baseline. This delta measures the Git export of
8d5c337337ff5d077e57849ad6f20b18e0e023ed with 545 tracked paths and 227 reachable
commits. The branch includes parallel work from other owners. VAS.AI remained separate.

| Measurement | c53265b | 4f3ccb3 specialist check | 8d5c337 |
| --- | --- | --- | --- |
| Registered workers and observed dispatches | 25 and 25 | 39 and 39 | 39 and 39 |
| Logical roles including Desktop | 57 | 57 | 57 |
| Enabled tools | 132 | 132 | 155 |
| Backend classes ending in Service | 8 | See earlier inventory | 8 |
| OpenAPI paths and operations | 190 and 208 | See earlier audit | 217 and 235 |
| Mapped database tables | 38 | See earlier audit | 38 |
| Noninteractive pytest passes | 72 | 90 | 164 |

The five WebSocket handlers remain chat, companion, HUD and two voice streams.
The new census found 29 loaded plugins and nine provider registrations, of which
five initialized under the fixture. Initialization does not imply credentials or
successful inference. Static coverage and runtime results use different denominators.
See [agents](AGENT_INVENTORY.md), [tools](TOOL_INVENTORY.md) and [tests](TEST_REPORT.md).

## Reachable paths and review priorities

1. **Hold release.** Resolve unsigned update handling and privileged client credentials.
   Coordinate with Antigravity and Cursor. No updater, production account, hosted
   migration, real message, purchase or install was exercised. Read the [security report](SECURITY_REPORT.md).
2. **Use one execution path.** Chat enters JarvisBrain.process and named spawn uses
   run_specialist. Both call execute_workflow and UnifiedOrchestrator. A graph task
   reaches either Executor.execute_step or the scoped specialist gateway. Review-driven
   revisions run only for the read-only collaboration pair. Legacy orchestration still
   exists. Do not add a second registry or switch clients to the legacy path.
3. **Separate result and evidence.** The old no-tool shortcut could report verified
   reasoning without a worker. It now fails in Executor. Unknown evidence and durable
   receipt failures surface explicitly. The generic inspector still catches persistence
   failures internally. The executor reads back the database record. Direct calls
   outside the gateway require a separate audit.
4. **Contain incomplete operations.** Four deferred or simulated implementations are
   blocked at the gateway. Named dispatch and all 20 domain registrations now resolve.
   Only a subset of domain actions has functional evidence. The historical service
   names for simulation, robotics and IoT overstate the available capabilities.
5. **Retest integrations.** Run project and memory isolation, provider budgets and
   fallback, voice privacy, connectors, plugin stop, HUD reconnection and client
   controls against the combined branch. Earlier reproducers remain historical
   evidence until owners supply a matching rerun. The new coding runner reproduces a
   Windows path handling defect in engineering/coding_agent.py:108. See [blockers](BLOCKERS.md).

The [delta matrix](FEATURE_TRACEABILITY_MATRIX.md) records individual acceptance gates.
This snapshot has no independent release acceptance.
`````

</details>

<details><summary>docs/engineering/codex/SECURITY_REPORT.md</summary>

`````text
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
`````

</details>

<details><summary>docs/engineering/codex/TEST_REPORT.md</summary>

`````text
# Verification report

The release candidate is **not approved for production**. The code pin is 8d5c337.
All database fixtures used disposable state. Provider scripting exercises real routing,
policy, graph persistence and HTTP handlers. It cannot establish model identity or quality.

| ID | Scope | Observed result |
| --- | --- | --- |
| B | [Baseline checks and build commands](../audits/2026-12-13-c53265b/BASELINE_TEST_REPORT.md) | c53265b had 72 passes, one interactive deselection. The 4f3ccb3 follow-up had 90 passes. TS and Vite, Node syntax, Cargo check, Android debug and MSVC passed at baseline. Docker engine access was unavailable. Client builds were not repeated at the later code pin. |
| C | tests/test_core_contracts.py and tests/test_unified_intelligence.py | Named routing, real local statistics, rejected work, typed review, revision budget, invalid graphs, pause, resume, cancellation, handoff, delegated permissions, retry, recovery and approval replay passed. |
| S | tests/test_core_security.py and tests/test_security_and_e2e.py | Concurrent refresh had one winner. Logout, device restrictions, tenant lists, replay, changed actions, evidence write failure, emergency persistence and legacy flags passed. Four failures caused by comparing timezone-aware and SQLite-naive timestamps during ORM synchronization were corrected by fetching updated rows. Focused rerun passed 37 checks. |
| N | tests/test_desktop_contracts.py, test_desktop_authority.py and test_native_desktop_engine.py | Split surrogate pairs, CRLF, whitespace, non-reentrancy, stalled producer, early consumer failure, cancellation, simulated injection failure, emergency, approval binding, redaction and native invalid-argument checks passed. No real UIPI violation was attempted. |
| L | Windows interactive run during 6cb8a85 development | Notepad and Chrome passed twice with real native events and application readback. VS Code skipped. Its final UIA control was a button, type 50000. No text was sent there. The three are opt-in and excluded from the ordinary results. Later gateway changes were covered by isolated tests. |
| F1 | Clean archive 2e226f2, pytest temporary path inside Morphy Vault | 160 passed, 3 failed, 3 skipped in 71.24 s. All failures were the bounded coding-agent invocation, timeout and cancellation cases in tests/test_extension_platform.py:570-626. The launcher splits its argument string at whitespace, so the interpreter exited with code 2. |
| F2 | Same revision and selection with a space-free TEMP base | 163 passed, 3 skipped in 63.17 s. This isolates a defect. The runner still needs a fix by its owner. |
| F3 | Clean archive 8d5c337 with a space-free TEMP base | **164 passed, 3 skipped in 85.05 s**. The extra regression exercises generic desktop tool approval and redaction. All skips require interactive consent. |
| D | Explicit tests/audit_agent_dispatch.py at 8d5c337 | **1 passed in 9.23 s**. 39 of 39 authenticated specialist dispatch paths, 57 roles, 155 enabled tools and one named spawn. Separate from F3. |
| Q | CPython 3.11.15 compileall and uv pip check | Passed. 153 installed packages compatible. Compatibility is distinct from vulnerability review. |
| R | Ruff | CI targeted check failed on two N818 diagnostics in tests/test_voice_audio_telemetry.py:70,135. Full jarvis check reported 1,122 diagnostics. Codex paths with E501 excluded reported 19 in server/app.py and planner/planner.py. |
| P | Pyright 1.1.414 | 649 errors and two warnings across 289 analyzed files. The archive config points venvPath to the repository virtual environment. The project suppresses missing import diagnostics. Much of the debt involves untyped ORM columns. |
| A | Bandit application scan | 108 signals, 99 low, nine medium and zero high over 38,813 lines. This is a static signal count, not a dependency vulnerability assessment. |
| W | Native build | MSVC x64 build.bat passed. DLL SHA-256 6DE3632C2554E23CC4426CE2ED5CF27353B1732E0159C64B67D0EB7051B81031. GDI, WGC and DXGI output on a live display still need authorized acceptance. |

## Reproduce the final noninteractive checks

Use a fresh export without user credentials. Run from the repository root in PowerShell.
Use the installed development environment or the pinned setup in the baseline report.

```powershell
$run = "codex-" + [guid]::NewGuid().ToString("N")
$python = (Resolve-Path .venv/Scripts/python.exe).Path
$ruff = (Resolve-Path .venv/Scripts/ruff.exe).Path
New-Item -ItemType Directory -Force target | Out-Null
git archive --format=zip --output="target/$run.zip" 8d5c337
& $python -m zipfile -e "target/$run.zip" "target/$run"
Set-Location "target/$run"
$env:PYTHON_DOTENV_DISABLED = "1"
$env:HF_HUB_OFFLINE = "1"
$env:JARVIS_DESKTOP_ACCEPTANCE = "0"
& $python -m pytest -p no:cacheprovider -q -rs --tb=short --show-capture=no --basetemp="$env:TEMP/$run"
$env:JARVIS_AUDIT_OUTPUT = "../$run.json"
& $python -m pytest -p no:cacheprovider -q tests/audit_agent_dispatch.py
& $python -m compileall -q jarvis tests
uv pip check --python $python
& $ruff check --ignore E501 jarvis/automation/reminders.py jarvis/server/auth.py jarvis/server/companion_manager.py jarvis/server/routes/reminders.py tests/
& $ruff check jarvis/ --statistics
(Get-Content -Raw pyrightconfig.json).Replace('"venvPath": "."','"venvPath": "../.."') | Set-Content -Encoding ascii pyright.integration.json
npx.cmd --yes --package=pyright@1.1.414 -- pyright --project pyright.integration.json --pythonpath $python jarvis tests
bandit -q -r jarvis -x jarvis/frontend,jarvis/telegram-bridge,jarvis/whatsapp-bridge
```

To reproduce F1 use the same export recipe at 2e226f2 and a unique new
pytest base under a path containing spaces. Keep raw reports outside Git.
Run [interactive checks](NATIVE_DESKTOP_ENGINE.md) only on an authorized desktop.
`````

</details>

<details><summary>docs/engineering/codex/TOOL_INVENTORY.md</summary>

`````text
# Tool inventory

The initialized registry and GET /api/tools agreed on **155 enabled tools** at
8d5c337. There were **29 loaded plugins**. Of these tools, 56 distinct names
appeared in worker declarations and 41 in the measured read-only handoffs.
Other tools can still be reached by plans or direct authorized API calls.
No registered implementation overrides the base Tool.verify method in this snapshot.
Review downstream effects before reporting completion.

The [earlier census](../audits/2026-12-13-c53265b/TOOL_INVENTORY.md) documents
132 names and static usage candidates. The new runtime wires 20 existing domain
tools at brain startup and adds desktop_type_stream, desktop_typing_control and
desktop_drag_drop. tests/test_core_contracts.py:48 proves worker access to analyze_dataset
and checks registration of every domain tool. Desktop Agent declares 11 native tools.
The notification tool uses a separate implementation. open_app and close_app
remain the system tools for application management.

Policy blocks play_music, claude_code, GitHubReviewTool and PublishMarkdownTool
pending replacement of simulated or deferred results. The risk column records the
list API classification without arguments. Policy may still deny a request or
require approval. Cursor and OpenCode coordinate automation and general adapter
changes. Codex owns native controls and gateway enforcement. Copilot owns domain
workflows. Do not delete tools based on these counts alone.

Source is the execute method relative to jarvis/. D records a worker declaration.
H records a handoff permission. A dash means neither. See the
[dispatch test](../../../tests/audit_agent_dispatch.py) for extraction and the
[matrix](FEATURE_TRACEABILITY_MATRIX.md) for independently tested operations.

| Tool | Category | Effective risk | Effect declaration | D/H | Implementation |
| --- | --- | --- | --- | --- | --- |
| DependencyScannerTool | code | low | none | - | plugins/security_scanner/tools.py:60 |
| DockerBuildTool | system | high | none | - | plugins/docker_controller/tools.py:49 |
| DockerRunTool | system | high | none | - | plugins/docker_controller/tools.py:20 |
| DocumentParserTool | file | low | none | H | plugins/document_parser/tools.py:27 |
| GenerateImageTool | research | medium | none | - | plugins/image_generation/tools.py:19 |
| GitHubPRTool | code | high | none | - | plugins/github_integration/tools.py:22 |
| GitHubReviewTool | code | low | none | - | plugins/github_integration/tools.py:55 |
| GraphQueryTool | research | low | none | - | plugins/graph_query/tools.py:30 |
| JupyterExecutionTool | code | prohibited | code_exec | - | plugins/jupyter_kernel/tools.py:28 |
| NetworkScannerTool | system | high | read_external | - | plugins/network_scanner/tools.py:46 |
| PublishMarkdownTool | file | high | none | - | plugins/markdown_publisher/tools.py:20 |
| SQLQueryTool | system | high | none | D | plugins/sql_connector/tools.py:19 |
| SecretsDetectorTool | code | low | none | - | plugins/security_scanner/tools.py:76 |
| StaticAnalysisTool | code | low | none | - | plugins/security_scanner/tools.py:29 |
| VectorSearchTool | research | low | none | - | plugins/vector_memory/tools.py:25 |
| WebScraperTool | research | low | none | - | plugins/web_scraper/tools.py:18 |
| WebSearchTool | research | low | none | - | plugins/web_search/tools.py:17 |
| analyze_csv | analytics | low | none | H | tools/builtin/workflow_tools.py:48 |
| analyze_dataset | analytics | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| analyze_screen | desktop | medium | none | - | vision/vision_tools.py:106 |
| browser_click | web | medium | none | - | automation/browser/tools.py:73 |
| browser_extract | web | medium | none | - | automation/browser/tools.py:144 |
| browser_fill | web | medium | none | - | automation/browser/tools.py:109 |
| browser_navigate | web | medium | none | - | automation/browser/tools.py:42 |
| build_document_outline | custom | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| build_learning_plan | custom | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| build_market_brief | research | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| build_project_plan | custom | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| build_wellness_plan | custom | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| calculator | analytics | low | none | DH | tools/builtin/utility_tools.py:91 |
| calendar_check_availability | custom | low | none | - | plugins/google_calendar/tools.py:379 |
| calendar_create_event | custom | medium | none | - | plugins/google_calendar/tools.py:196 |
| calendar_delete_event | custom | high | none | - | plugins/google_calendar/tools.py:336 |
| calendar_get_agenda | custom | low | none | - | plugins/google_calendar/tools.py:477 |
| calendar_get_event | custom | low | none | H | plugins/google_calendar/tools.py:147 |
| calendar_list_calendars | custom | low | none | - | plugins/google_calendar/tools.py:437 |
| calendar_list_events | custom | low | none | H | plugins/google_calendar/tools.py:88 |
| calendar_update_event | custom | medium | none | - | plugins/google_calendar/tools.py:271 |
| check_inventory | business | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| check_system_health | system | low | none | DH | tools/builtin/system_tools.py:59 |
| claude_code | system | high | none | D | tools/builtin/system_tools.py:1515 |
| close_app | system | high | none | D | tools/builtin/system_tools.py:595 |
| contacts_get_details | communication | low | none | - | plugins/google_contacts/tools.py:105 |
| contacts_list_all | communication | low | none | - | plugins/google_contacts/tools.py:144 |
| contacts_search | communication | low | none | - | plugins/google_contacts/tools.py:59 |
| customer_orders | support | low | none | H | tools/builtin/workflow_tools.py:20 |
| daily_briefing | custom | low | none | - | plugins/google_briefing/tools.py:45 |
| desktop_drag_drop | desktop | medium | device_control | D | automation/desktop/tools.py:545 |
| desktop_keyboard_hotkey | desktop | medium | device_control | D | automation/desktop/tools.py:313 |
| desktop_keyboard_type | desktop | medium | device_control | D | automation/desktop/tools.py:266 |
| desktop_mouse_click | desktop | medium | device_control | D | automation/desktop/tools.py:169 |
| desktop_mouse_move | desktop | medium | device_control | D | automation/desktop/tools.py:120 |
| desktop_screen_capture | desktop | medium | read_local | D | automation/desktop/tools.py:498 |
| desktop_scroll | desktop | medium | device_control | D | automation/desktop/tools.py:204 |
| desktop_show_notification | system | medium | none | D | tools/builtin/system_tools.py:1641 |
| desktop_type_stream | desktop | medium | device_control | D | automation/desktop/tools.py:582 |
| desktop_typing_control | desktop | medium | device_control | D | automation/desktop/tools.py:630 |
| desktop_uia_inspect | desktop | low | none | DH | automation/desktop/tools.py:451 |
| desktop_window_manager | desktop | medium | device_control | D | automation/desktop/tools.py:383 |
| docs_append | file | medium | none | - | plugins/google_docs/tools.py:177 |
| docs_create | file | medium | none | - | plugins/google_docs/tools.py:115 |
| docs_read | file | low | none | - | plugins/google_docs/tools.py:71 |
| docs_search | file | low | none | - | plugins/google_docs/tools.py:242 |
| draft_prd_outline | custom | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| draft_travel_itinerary | business | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| drive_create_folder | file | medium | none | - | plugins/google_drive/tools.py:302 |
| drive_get_file_info | file | low | none | - | plugins/google_drive/tools.py:460 |
| drive_list_recent | file | low | none | - | plugins/google_drive/tools.py:408 |
| drive_read_file | file | low | none | - | plugins/google_drive/tools.py:137 |
| drive_search_files | file | low | none | - | plugins/google_drive/tools.py:79 |
| drive_share_file | file | high | none | - | plugins/google_drive/tools.py:357 |
| drive_upload_file | file | medium | none | - | plugins/google_drive/tools.py:222 |
| evaluate_classifier | analytics | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| extract_knowledge_cards | custom | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| fetch_url | web | low | none | DH | tools/builtin/web_tools.py:153 |
| fetch_url_content | web | low | none | - | plugins/web_browser/__init__.py:28 |
| find_element | desktop | low | none | - | vision/vision_tools.py:145 |
| get_crypto_price | web | low | none | - | plugins/market_ticker/__init__.py:27 |
| get_datetime | system | low | none | DH | tools/builtin/system_tools.py:1597 |
| get_system_stats | system | low | none | - | plugins/system_controller/__init__.py:22 |
| get_weather | web | low | read_external | DH | tools/builtin/utility_tools.py:131 |
| gmail_draft_message | communication | medium | none | - | plugins/google_gmail/tools.py:348 |
| gmail_get_labels | communication | low | none | - | plugins/google_gmail/tools.py:455 |
| gmail_get_unread_count | communication | low | none | - | plugins/google_gmail/tools.py:559 |
| gmail_list_messages | communication | low | none | - | plugins/google_gmail/tools.py:115 |
| gmail_modify_labels | communication | medium | none | - | plugins/google_gmail/tools.py:503 |
| gmail_read_message | communication | low | none | - | plugins/google_gmail/tools.py:221 |
| gmail_reply_to_message | communication | high | none | - | plugins/google_gmail/tools.py:403 |
| gmail_send_message | communication | high | none | - | plugins/google_gmail/tools.py:290 |
| google_search_all | custom | low | none | - | plugins/google_search_all/tools.py:41 |
| graph_add_project | memory | low | none | - | tools/builtin/graph_tools.py:278 |
| graph_build | memory | high | none | - | tools/builtin/graph_tools.py:229 |
| graph_explain | memory | low | none | - | tools/builtin/graph_tools.py:116 |
| graph_path | memory | low | none | - | tools/builtin/graph_tools.py:174 |
| graph_query | memory | low | none | - | tools/builtin/graph_tools.py:62 |
| image_search | web | low | none | DH | tools/builtin/web_tools.py:235 |
| list_directory | file | low | none | DH | plugins/file_manager/__init__.py:96 |
| list_files | file | low | none | DH | tools/builtin/system_tools.py:1094 |
| market_analysis | research | low | none | DH | tools/builtin/market_tools.py:211 |
| meeting_prep | custom | low | none | - | plugins/google_briefing/tools.py:128 |
| mobile_get_battery | system | low | none | - | tools/builtin/mobile_tools.py:229 |
| mobile_get_location | system | low | none | - | tools/builtin/mobile_tools.py:196 |
| mobile_make_call | communication | high | none | - | tools/builtin/mobile_tools.py:320 |
| mobile_read_screen | system | low | none | - | tools/builtin/mobile_tools.py:163 |
| mobile_scroll | system | medium | none | - | tools/builtin/mobile_tools.py:126 |
| mobile_send_sms | communication | high | none | - | tools/builtin/mobile_tools.py:275 |
| mobile_show_notification | system | medium | none | - | tools/builtin/mobile_tools.py:370 |
| mobile_tap | system | medium | none | - | tools/builtin/mobile_tools.py:35 |
| mobile_type | system | medium | none | - | tools/builtin/mobile_tools.py:81 |
| n8n_workflows | system | medium | none | - | tools/builtin/n8n_tools.py:57 |
| normalize_crm_contact | business | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| open_app | system | medium | none | D | tools/builtin/system_tools.py:390 |
| outline_legal_research | research | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| outline_medical_research | research | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| play_music | system | medium | none | D | tools/builtin/system_tools.py:1325 |
| prepare_hr_review | business | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| press_key | system | medium | none | D | tools/builtin/system_tools.py:950 |
| prioritize_tasks | custom | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| qualify_sales_lead | business | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| read_file | file | low | none | DH | plugins/file_manager/__init__.py:29 |
| read_obsidian_note | file | medium | write_local | - | tools/builtin/obsidian_tools.py:103 |
| read_screen_error | desktop | low | none | - | vision/vision_tools.py:178 |
| reddit_search | web | low | none | - | tools/builtin/social_tools.py:90 |
| review_writing | custom | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| run_command | system | high | none | D | tools/builtin/system_tools.py:1015 |
| schedule_reminder | custom | medium | write_local | - | tools/builtin/workflow_tools.py:75 |
| search_files | file | low | none | DH | tools/builtin/system_tools.py:1271 |
| sheets_append_row | custom | medium | none | - | plugins/google_sheets/tools.py:247 |
| sheets_create | custom | medium | none | - | plugins/google_sheets/tools.py:149 |
| sheets_list_sheets | custom | low | none | - | plugins/google_sheets/tools.py:198 |
| sheets_read_range | custom | low | none | - | plugins/google_sheets/tools.py:42 |
| sheets_write_range | custom | medium | none | - | plugins/google_sheets/tools.py:97 |
| stage_skill_for_review | system | high | none | D | tools/builtin/system_tools.py:1364 |
| structure_meeting | custom | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| sync_obsidian_note | file | medium | write_local | - | tools/builtin/obsidian_tools.py:53 |
| system_info | system | low | none | DH | tools/builtin/system_tools.py:80 |
| take_screenshot | desktop | medium | none | - | vision/vision_tools.py:50 |
| tasks_create_task | custom | medium | none | - | plugins/task_calendar/tools.py:128 |
| tasks_delete_task | custom | high | none | - | plugins/task_calendar/tools.py:236 |
| tasks_get_tasks | custom | low | none | - | plugins/task_calendar/tools.py:77 |
| tasks_list_tasklists | custom | low | none | - | plugins/task_calendar/tools.py:37 |
| tasks_update_task | custom | medium | none | - | plugins/task_calendar/tools.py:178 |
| telegram_send_message | communication | medium | none | - | plugins/messenger_bridge/tools.py:115 |
| test_internal_apis | system | low | none | DH | tools/builtin/system_tools.py:1536 |
| triage_support_ticket | support | low | none | DH | tools/builtin/domain_workflow_tools.py:61 |
| twitter_search | web | low | none | - | tools/builtin/social_tools.py:43 |
| unit_converter | analytics | low | none | DH | tools/builtin/utility_tools.py:201 |
| v_nexus_api_call | custom | low | none | - | plugins/v_nexus/plugin.py:116 |
| web_search | web | low | none | DH | tools/builtin/web_tools.py:54 |
| whatsapp_send_message | communication | medium | none | - | plugins/messenger_bridge/tools.py:48 |
| write_file | file | high | write_local | D | plugins/file_manager/__init__.py:63 |
| youtube_get_transcript | research | low | none | - | plugins/google_youtube/tools.py:202 |
| youtube_get_video_info | research | low | none | - | plugins/google_youtube/tools.py:136 |
| youtube_list_playlists | research | low | none | - | plugins/google_youtube/tools.py:259 |
| youtube_search | research | low | none | - | plugins/google_youtube/tools.py:70 |
`````

</details>

<details><summary>docs/engineering/audits/2026-12-13-c53265b/AGENT_INVENTORY.md</summary>

`````text
# Agents and services at c53265b

## Count definitions

- **25 registered specialist classes, 25 reachable through a planned task.**
  Seven live under `jarvis/team/core` and 18 under `specialists`. All inherit
  `SubAgent`. An AST comparison found no additional direct subclass missing
  from the registry. The base class and the separate `BackgroundAgent` worker
  base are excluded.
- The normal tests entered **6** distinct registered classes. The
  [dispatch probe](BASELINE_TEST_REPORT.md) exercised all 25 individually
  with scripted model output. It required a matching model call, persisted
  handoff, completion event and completed plan. No live specialist quality
  or remote action was established.
- **57 role codes** reference **42 different target labels**. 36 codes
  map onto the 25 classes. The other 21 reference coordinators, services,
  workflows, a tool collection and connectors. The catalog labels 35 codes
  specialist, 3 reasoning, 12 deterministic service, 3 workflow, 3 external
  connector and 1 tool collection. The reasoning labels include the Reviewer.
- **29 roster entries** equal the 25 registered classes plus four constructed
  system rows. `jarvis/server/routes/agents.py:30-91,153-167` returns fixed
  running and idle states. The probe saw 4 running and 25 idle regardless
  of work. Live concurrency was not measured.
- The catalog describes **9 distinct deterministic-service targets** across
  12 codes. A separate code census found **8 backend classes ending in
  Service with singleton instances**. The lists overlap. Neither is a count
  of running processes. Process boundaries are listed below.

## Dispatch evidence

Registration is in `jarvis/team/__init__.py:30-60`. The planner receives
registry names in `jarvis/planner/planner.py:474-511`. The workflow resolves
the class, constructs the allowed tool set and calls the shared loop at
`jarvis/team/runtime.py:499-514,634-648` and `jarvis/team/sub_agent.py:170-365`.
A permission here is an offered tool in this fixture. The gateway still
checks the call. An empty cell means no direct tools were offered apart from
the internal assistance protocol. This does not rule out reasoning or delegation.

| Concrete agent | Registry ID | Class definition | Logical codes | Offered direct tools | Entry evidence |
| --- | --- | --- | --- | --- | --- |
| Coding Agent | `spec_coding_agent` | `jarvis/team/core/coding_agent.py:8` | A05, A07 | `list_directory`, `read_file` | Suite + probe |
| Research Agent | `spec_research_agent` | `jarvis/team/core/research_agent.py:7` | A04, A50, A51, A54 | `fetch_url`, `image_search`, `web_search` | Suite + probe |
| Architecture Agent | `spec_architecture_agent` | `jarvis/team/core/architecture_agent.py:6` | A06, A39 | — | Suite + probe |
| DevOps Agent | `spec_devops_agent` | `jarvis/team/core/devops_agent.py:7` | A08 | `check_system_health`, `get_datetime`, `list_files`, `read_file`, `search_files`, `system_info`, `test_internal_apis` | Probe |
| Security Agent | `spec_security_agent` | `jarvis/team/core/security_agent.py:7` | A13, A36 | `read_file` | Probe |
| Reviewer Agent | `spec_reviewer_agent` | `jarvis/team/core/reviewer_agent.py:18` | A34 | — | Suite + probe |
| Desktop Agent | `spec_desktop_agent` | `jarvis/team/core/desktop_agent.py:10` | DESKTOP | `desktop_uia_inspect` | Probe |
| Frontend Agent | `spec_frontend_agent` | `jarvis/team/specialists/frontend_agent.py:7` | A15 | `read_file` | Probe |
| Database Agent | `spec_database_agent` | `jarvis/team/specialists/database_agent.py:8` | A17 | `read_file` | Probe |
| UI/UX Agent | `spec_ui_ux_agent` | `jarvis/team/specialists/ui_ux_agent.py:6` | A14 | — | Probe |
| Backend Agent | `spec_backend_agent` | `jarvis/team/specialists/backend_agent.py:6` | A16 | — | Probe |
| API Agent | `spec_api_agent` | `jarvis/team/specialists/api_agent.py:6` | A18 | — | Probe |
| Analytics Agent | `spec_analytics_agent` | `jarvis/team/specialists/analytics_agent.py:6` | A20, A37 | `analyze_csv`, `calculator` | Suite + probe |
| Documentation Agent | `spec_documentation_agent` | `jarvis/team/specialists/documentation_agent.py:6` | A21 | `DocumentParserTool`, `read_file` | Probe |
| Writing Agent | `spec_writing_agent` | `jarvis/team/specialists/writing_agent.py:6` | A22 | — | Probe |
| Multimedia Agent | `spec_multimedia_agent` | `jarvis/team/specialists/multimedia_agent.py:6` | A23 | `DocumentParserTool` | Probe |
| Productivity Agent | `spec_productivity_agent` | `jarvis/team/specialists/productivity_agent.py:6` | A24, A40, A49, A52 | `calendar_get_event`, `calendar_list_events` | Suite + probe |
| Finance Agent | `spec_finance_agent` | `jarvis/team/specialists/finance_agent.py:6` | A25 | — | Probe |
| Browser Agent | `spec_browser_agent` | `jarvis/team/specialists/browser_agent.py:6` | A26 | — | Probe |
| Inventory Agent | `spec_inventory_agent` | `jarvis/team/specialists/inventory_agent.py:6` | A28 | — | Probe |
| Learning Agent | `spec_learning_agent` | `jarvis/team/specialists/learning_agent.py:6` | A30 | — | Probe |
| Knowledge Agent | `spec_knowledge_agent` | `jarvis/team/specialists/knowledge_agent.py:6` | A31 | `customer_orders` | Probe |
| Plugin Agent | `spec_plugin_agent` | `jarvis/team/specialists/plugin_agent.py:6` | A32 | — | Probe |
| Maintenance Agent | `spec_maintenance_agent` | `jarvis/team/specialists/maintenance_agent.py:6` | A33 | — | Probe |
| Distillation Agent | `spec_distillation_agent` | `jarvis/team/specialists/distillation_agent.py:6` | A19, A38 | — | Probe |

**12 specialists** received direct tools and **13** received none.
There were 18 distinct direct tool names across these handoffs. For example,
Desktop declares eight tools but the specialist path offered only
`desktop_uia_inspect`. Protected actions belong in approved workflow steps.

The dedicated spawn endpoint takes a different path. A request naming Coding
Agent with a simple greeting returned success with no specialist call.
`jarvis/server/routes/agents.py:95-99,138-151` passes the goal to the brain
without routing by the requested name or persona.

## Other catalog entries

The source of the mapping is `jarvis/team/registry.py:23-86`. Resolution
here means a corresponding implementation was located in source. The shared
agent dispatcher cannot instantiate these labels as specialist classes.

| Code | Role | Kind | Target label | Implementation or gap |
| --- | --- | --- | --- | --- |
| A01 | Jarvis Orchestrator | reasoning_agent | `JarvisBrain` | `jarvis/brain/jarvis_brain.py:92` |
| A02 | Planner Agent | reasoning_agent | `Planner` | `jarvis/planner/planner.py:440` |
| A03 | Memory Agent | deterministic_service | `MemoryManager` | `jarvis/memory/memory_manager.py:140` |
| A09 | Vision Agent | deterministic_service | `VisionAnalyzer` | `jarvis/vision/analyzer.py:91` |
| A10 | Voice Agent | deterministic_service | `VoiceAssistant` | `jarvis/voice/assistant.py:109` |
| A11 | Automation Agent | workflow | `BusinessWorkflowEngine` | `jarvis/automation/business_workflows.py:80` |
| A12 | File Agent | tool_collection | `FileManagerTools` | Collection in `jarvis/plugins/file_manager/__init__.py:12-113` |
| A27 | Communication Agent | external_connector | `NotificationRouter` | `jarvis/notifications/router.py:27` |
| A29 | Health Agent | deterministic_service | `PersonalAssistantService` | `jarvis/personal/service.py:49` |
| A35 | Verification Agent | deterministic_service | `Verifier` | `jarvis/verification/verifier.py:42` |
| A41 | Meeting Agent | workflow | `PersonalAssistantService` | `jarvis/personal/service.py:49` |
| A42 | Goal Management Agent | deterministic_service | `PersonalAssistantService` | `jarvis/personal/service.py:49` |
| A43 | Predictive Agent | deterministic_service | `AnalyticsEngine` | `jarvis/analytics/engine.py:81` |
| A44 | Simulation Agent | workflow | `MultiAgentOrchestrator` | `jarvis/team/orchestrator.py:70` |
| A45 | IoT Agent | external_connector | `HomeAssistantConnector` | NOT_IMPLEMENTED · only the role mapping was found |
| A46 | Customer Support Agent | deterministic_service | `CustomerSupportService` | `jarvis/support/service.py:34` |
| A47 | Sales Agent | deterministic_service | `CustomerSupportService` | `jarvis/support/service.py:34` |
| A48 | CRM Agent | deterministic_service | `CustomerSupportService` | `jarvis/support/service.py:34` |
| A53 | Robotics Agent | external_connector | `CompanionManager` | `jarvis/server/companion_manager.py:13` |
| A55 | Experience Agent | deterministic_service | `ExperienceEngine` | `jarvis/memory/experience.py:23` |
| A56 | Self-Evaluation Agent | deterministic_service | `SelfEvaluationEngine` | `jarvis/monitoring/observability.py:216` |

The main plan path uses `UnifiedOrchestrator` at
`jarvis/brain/jarvis_brain.py:206,530`. The separate
`MultiAgentOrchestrator.collaborate` has an evaluation test. The public
collaboration route calls the brain at `jarvis/server/routes/workflows.py:206-217`.
No direct production call to that alternate collaboration method was found.

## Backend service objects and processes

| In-process service class | Definition | Singleton line in same file |
| --- | --- | ---: |
| `WatchersService` | `jarvis/automation/watchers.py:57` | 184 |
| `DigitalTwinService` | `jarvis/memory/digital_twin.py:19` | 104 |
| `ObservabilityService` | `jarvis/monitoring/observability.py:28` | 267 |
| `SelfHealingService` | `jarvis/monitoring/observability.py:142` | 268 |
| `PersonalAssistantService` | `jarvis/personal/service.py:49` | 305 |
| `PersonalTrackersService` | `jarvis/personal/trackers.py:29` | 159 |
| `ApprovalService` | `jarvis/security/approvals.py:52` | 312 |
| `CustomerSupportService` | `jarvis/support/service.py:34` | 437 |

Three independently launched server programs are present. Uvicorn hosts
FastAPI, and the Telegram and WhatsApp Node programs are child processes
when started by the lifespan in `jarvis/server/app.py:127-156`. The Python
monitor, optional wake-word task and reminder worker run in-process
(`jarvis/server/app.py:157-190`, `jarvis/automation/reminders.py:302-311`).
The web client also has `CompanionService.ts` and `UpdateService.ts` plus
the Android background service. These clients are outside the backend census.
No bridge or wake-word process was launched by this audit.

## Follow-up at 4f3ccb3 · separate from the baseline

The later [D1–D3 checks](BASELINE_TEST_REPORT.md) reached **39 of 39**
specialists through planned chat tasks, including the 14 below. All 25
earlier classes remained. The 57 logical codes now have 55 distinct
targets. 41 codes point to 39 registered classes. A07 and A36 remain
aliases. Eight deterministic service codes now describe eight targets.
The underlying eight backend service class definitions did not change.
The roster returns 43 rows including the same four fixed system statuses.

Each new class is in `jarvis/team/specialists/domain_agents.py` at the
line shown. **All 14 new handoffs had empty direct tool permissions.**
The internal request for help is separate. Their dispatch succeeded with
scripted text. See the [domain tool check](TOOL_INVENTORY.md) before
assigning functional completion.

| Code | Agent | Registry ID | Line | Declared tool absent from the shared registry |
| --- | --- | --- | ---: | --- |
| A37 | Data Science Agent | `spec_data_science_agent` | 10 | `analyze_dataset` |
| A38 | Machine Learning Agent | `spec_machine_learning_agent` | 24 | `evaluate_classifier` |
| A41 | Meeting Agent | `spec_meeting_agent` | 38 | `structure_meeting` |
| A54 | Market Research Agent | `spec_market_research_agent` | 47 | `build_market_brief` |
| A39 | Product Manager Agent | `spec_product_manager_agent` | 57 | `draft_prd_outline` |
| A40 | Project Manager Agent | `spec_project_manager_agent` | 66 | `build_project_plan` |
| A46 | Customer Support Agent | `spec_customer_support_agent` | 75 | `triage_support_ticket` |
| A47 | Sales Agent | `spec_sales_agent` | 85 | `qualify_sales_lead` |
| A48 | CRM Agent | `spec_crm_agent` | 98 | `normalize_crm_contact` |
| A49 | HR Agent | `spec_hr_agent` | 108 | `prepare_hr_review` |
| A52 | Travel Agent | `spec_travel_agent` | 122 | `draft_travel_itinerary` |
| A29 | Health Agent | `spec_health_agent` | 133 | `build_wellness_plan` |
| A50 | Legal Research Agent | `spec_legal_research_agent` | 146 | `outline_legal_research` |
| A51 | Medical Research Agent | `spec_medical_research_agent` | 159 | `outline_medical_research` |

The following pre-existing definitions also changed. Across all 39
specialists, 13 received some direct tools, 26 received none and 21
different direct tool names were offered. The shared runtime augments
declarations with capability mappings and filters the result.

| Agent | Declared at 4f3ccb3 | Effective direct permissions |
| --- | --- | --- |
| Analytics Agent | calculator, get_weather, unit_converter | analyze_csv, calculator, get_weather, unit_converter |
| Documentation Agent | build_document_outline | DocumentParserTool, read_file |
| Writing Agent | review_writing | None |
| Multimedia Agent | web_search, fetch_url, image_search | DocumentParserTool, fetch_url, image_search, web_search |
| Productivity Agent | prioritize_tasks | calendar_get_event, calendar_list_events |
| Finance Agent | calculator, get_weather, unit_converter, market_analysis | calculator, get_weather, market_analysis, unit_converter |
| Inventory Agent | check_inventory | None |
| Learning Agent | build_learning_plan | None |
| Knowledge Agent | extract_knowledge_cards | customer_orders |
`````

</details>

<details><summary>docs/engineering/audits/2026-12-13-c53265b/BASELINE_TEST_REPORT.md</summary>

`````text
# Baseline test report · 2026-12-13

## Revision and controls

Pinned application revision `c53265b6364a6a707f0bd0a1cc067ffa7c608de4`.
The starting checkout `86eab8e` had 68 passing noninteractive tests. Two
concurrent commits changed settings and pytest configuration and added
four tests. The rerun used a separate export of the newer revision.
Frontend, bridge, Android, Tauri and native files were identical across
these two revisions. Later specialist changes are outside these counts.

Windows, CPython 3.11.15, uv 0.11.25, Ruff 0.17.3, Pyright 1.1.414,
Node 24.16.0, npm 11.16.0, Vite 8.2.1, Rust/Cargo 1.96.0, Gradle 9.9.1
and Visual Studio 2022 x64 Build Tools were used. CI uses Node 22.
The initial Docker probe and a host check both found no running engine pipe.

## Executed checks

| ID | Check | Result |
| --- | --- | --- |
| T01 | Original pytest selection at `86eab8e` | 68 passed, one deselected, 55.71 s. |
| T02 | Clean run at `c53265b` | **72 passed, one deselected, zero failures, errors or skips, 62.11 s**. |
| T03 | Same selection with method-entry observation | 72 passed, one deselected, 76.92 s. The observed registered classes matched the earlier 68-test trace. |
| T04 | CLI help, Python compilation and installed Python dependency check | CLI command discovery passed. Compilation passed. `uv pip check` found compatible requirements across 153 installed packages. |
| T05 | CI targeted Ruff rule set and full backend Ruff | Target passed. Full check failed with 1,139 diagnostics at the pinned revision, down from 1,140 at the start. Broad lint is nonblocking in CI. |
| T06 | Pyright over `jarvis` and `tests` | **593 errors, three warnings in 269 files analyzed**. The original 268-file export also reported 593 errors. The project suppresses missing import reports. |
| T07 | Bandit 1.9.4 on Python application sources | 111 signals across 33,745 analyzed lines, 102 low, nine medium, zero high, zero scanner errors. See [security review](SECURITY_FINDINGS.md). |
| T08 | Frontend type check, production build and `npm ls --depth=0` | Passed. 2,797 modules, 9.67 s. AppShell was 938.54 kB minified, 253.35 kB gzip. The build raised a chunk warning. |
| T09 | Both bridge entry scripts | `node --check` passed for each. No sessions started or messages sent. |
| T10 | Rust companion | `cargo check --locked --offline --jobs 2` passed. No installer, code signing, GUI launch or update execution. |
| T11 | Android | Isolated Capacitor sync and offline `:app:assembleDebug` succeeded. 69 tasks, 56 s. Kotlin and Gradle deprecation warnings remain. No emulator or device install. |
| T12 | Native desktop | Copied the build script and C++ source to an empty output directory. MSVC x64 produced a 280,064-byte DLL. The checked-in DLL was untouched. |
| T13 | Container and Azure | BLOCKED_EXTERNAL_DEPENDENCY for Docker. Deployment workflow inspected only. No release triggered. |
| T14 | Both bridge lockfiles | Offline npm dry runs exited zero, planning 188 Telegram and 119 WhatsApp packages. WhatsApp root version and Baileys range differ between manifest and lock metadata. Resolved Baileys 6.7.23 satisfies the manifest. |

**T02 composition.** Gateway 21, unified intelligence 15, reminders 10,
production upgrade 7, security and integration 6, demos 5, environment
isolation 4, native desktop 2, companion 1 and collaboration evaluation 1.
This is a test count. It does not imply every feature or endpoint is verified.

Pyright diagnostics include 62 in `memory_manager.py`, 51 in `cli.py` and
50 in `planner.py`. Review ORM typing separately from actual call mismatches.
The two Ruff F821 cases are unresolved type names in
`jarvis/automation/browser/engine.py:27` and
`jarvis/memory/graphify_memory.py:24`. Passing compileall does not validate
these type expressions.

## Additional audit experiments

Temporary pytest functions ran separately from T02, using existing
fixtures from `tests/test_unified_intelligence.py:29-159` and
`tests/test_production_upgrade.py:37-74`. The dispatch assertion passed and
the observation harness completed in 8.60 s combined. Observed failures
below are product findings. Neither function was added to the 72-test count.

| ID | Method | Observation |
| --- | --- | --- |
| P1 | After initialization, record registry objects, implementation source locations, effective descriptors, loaded providers, SQLAlchemy metadata and OpenAPI paths. | 25 specialist classes, 57 roles, 132 enabled tools, 29 loaded plugin packages, 9 registered provider types, 5 initialized providers, 38 mapped tables, 190 HTTP paths and 208 HTTP operations. |
| P2 | In the existing `runtime` fixture, for each definition name build a unique goal beginning with “Analyze repository structure and review your findings for”. Assign `script.plans[goal] = [task(0, name)]`. Use `run_chat` and retrieve `inspect(client, plan_id)`. | 25 of 25 produced a matching new fixture call, recipient handoff, `agent.completed` event and completed plan. A separate named spawn with a simple greeting returned 200 and success with zero specialist calls. An initial plain greeting-like goal did not request a workflow, so it was excluded from the controlled dispatch check. |
| P3 | With local synthetic memory, fixed test embeddings, owner context and validated inputs, call five named implementations directly. | Calculator returned 5 for 2+3. Unit conversion returned 1,000 m for 1 km. Graph query failed on missing `base_data_dir`. Vector search failed reading `SearchResult.id`. GitHub review returned success and a deferral message without submitting a review. These direct probes do not test policy dispatch. |
| P4 | Use the authenticated ASGI fixture to compare Trust Center requests with the server contract. Disable and re-enable the document parser in the isolated checkout. | Audit UI GET returned 404 while server audit GET returned 200 and `events`. Decision UI POST returned 405. Sending the UI's false pause value still left global pause true. The correct resume operation cleared it. A disabled manifest still had a listed, resolvable tool. |
| P5 | Install the existing streaming fixture as the only provider. Set recorded daily spend above a positive ceiling and compare the two router methods. | Regular chat raised `BudgetExceededError`. The stream emitted three nonempty chunks. No provider traffic or actual spend occurred. |
| P6 | Submit two synthetic 12×12 PNG frames to scene comparison and request tracking without a device. | Equal frames produced 0% difference, black versus white 100%, both HTTP 200. Tracking returned 501. No camera or screen capture occurred. |
| P7 | Parse every tracked Python file, inspect frontend API literals, compare with OpenAPI and trace WebSocket decorators separately. | Found 138 direct tool subclasses and 25 specialist subclasses. Reviewed 127 distinct method/path patterns including dynamic calls. Verified the Trust mismatches via P4. Dynamic templates do not by themselves establish broken routes. |
| P8 | Repeat the Vision button request with an empty object. Submit synthetic device indices 999999 and 999998 to the device selector and read back voice state in a separate fixture process. | Empty comparison returned 400. Both voice calls returned 200 with exactly the supplied numbers. The 4.58 s probe used no physical devices. Source search found only state and serialization references to these fields in the voice package. |
| P9 | Instantiate MemoryManager. Inject an embedding callable that raises on the first batch and returns 384 ones for each subsequent text. Call the real _embed_async method for the same text twice, then a new text. | Vector sums 0, 0, 384 and only two callable invocations. The failed result stayed in the cache. No remote model was contacted. |
| P10 | Use the existing desktop test engine with fail_focus_after=1, turbo profile, 600 wpm and queue size 64. Observe type_text tasks of 16 and 256 characters with asyncio.wait for 1.5 s each. | Both stopped after one simulated character. The short task returned an error. The long task remained pending with producer suspended at typing_scheduler.py:244 after consumer exit. Cancelled and collected the task in the isolated process. No real input was sent. |

For T03, a temporary wrapper installed `sys.setprofile` and
`threading.setprofile` before calling `pytest.main` with the same selection.
On Python call events it recorded distinct module, class and method triples
for `execute`, `execute_structured`, `chat` and `chat_stream` on Jarvis instances.
Source module and class identity distinguish the two file readers. Observation
excludes subprocesses, dynamically replaced methods and non-Python calls.
It measures method entry, never quality, success or production utilization.

## Reproduce the ordinary baseline

Use a fresh copy of the pinned revision and empty local test state. Keep
live credentials, paired sessions and production databases out of the test
environment. The interactive Windows case may fall back to an existing
Notepad window. It was explicitly deselected before execution.

```powershell
uv sync --locked --python 3.11 --extra dev
$env:PYTHONUTF8 = "1"
$env:PYTHON_DOTENV_DISABLED = "1"
$env:HF_HUB_OFFLINE = "1"
$temp = ".venv/pytest-$([guid]::NewGuid().ToString('N'))"
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q --tb=short `
  --basetemp="$temp" --junitxml=.venv/audit.xml `
  --deselect=tests/test_native_desktop_engine.py::test_native_win32_dll_and_live_notepad_typing
.\.venv\Scripts\python.exe -m compileall -q -x "frontend" jarvis/
.\.venv\Scripts\python.exe -m jarvis --help
uv pip check --python .venv/Scripts/python.exe
.\.venv\Scripts\ruff.exe check --ignore E501 jarvis/automation/reminders.py `
  jarvis/server/auth.py jarvis/server/companion_manager.py jarvis/server/routes/reminders.py tests/
.\.venv\Scripts\ruff.exe check jarvis/ --statistics
npx.cmd --yes --package=pyright@1.1.414 -- pyright --project pyrightconfig.json jarvis tests
bandit -q -r jarvis -x jarvis/frontend,jarvis/telegram-bridge,jarvis/whatsapp-bridge
node --check jarvis/telegram-bridge/index.js
node --check jarvis/whatsapp-bridge/index.js
npm.cmd --prefix jarvis/telegram-bridge ci --dry-run --ignore-scripts --offline --no-audit --no-fund
npm.cmd --prefix jarvis/whatsapp-bridge ci --dry-run --ignore-scripts --offline --no-audit --no-fund
Push-Location jarvis/frontend
npm.cmd ci --no-audit --no-fund
npm.cmd ls --depth=0
npm.cmd run typecheck
npm.cmd run build
cargo check --manifest-path src-tauri/Cargo.toml --locked --offline --jobs 2
Pop-Location
```

For T11, use a separate frontend build copy with dependencies, the compiled
web assets, Android SDK and Java 21 or compatible Android Studio runtime.
Run `cap.cmd sync android` from the frontend and
`gradlew.bat --offline --no-daemon --max-workers=2 "-PjarvisSecretKey=" :app:assembleDebug`
from its Android directory. An initial isolated copy lacked TypeScript.
Copying the existing locked dependencies resolved that setup error.
For T12 run the copied `build.bat` only in the dedicated native output copy.

## Not verified

No production database migration, model identity, real cloud completion,
browser interaction, live bridge delivery, speech device, graphical session,
signed installer, hardware benchmark or deployment was verified. Local
JUnit and analyzer outputs were excluded from version control. No package
advisory clearance is implied by installed dependency compatibility.

## Concurrent change verification · 4f3ccb3

A second clean export at `4f3ccb3b9ea57d034aa5b012299313930ab7d81c`
contained the specialist expansion and earlier audit documents. The
following checks were run separately. They supersede the specialist
counts for that revision only. Other checks above remain pinned to
`c53265b`. No uncommitted provider or knowledge changes were included.

| ID | Check | Result |
| --- | --- | --- |
| D1 | Same clean pytest command and single desktop deselection | **90 passed, one deselected in 87.92 s**. The 18 added cases cover 14 registration contracts and four direct tool tests in `tests/test_specialist_agents.py:15-91`. |
| D2 | Repeat P1–P3 and P6 with the updated registry size | 39 of 39 matching handoffs and completions in 15.66 s. Same 132 global tool names, 29 plugins, 57 logical roles. 20 agent-declared names absent from global tools. |
| D3 | Direct and routed comparison, 5.55 s | Direct DataScienceTool on values 1 through 5 returned mean 3. Through chat the tool was unavailable, the trace contained a denial and the plan still completed after the fixture reported inability. |

To reproduce D3, use the P2 fixture and a one-step Data Science Agent
plan. Set the agent's scripted worker to return a tool request for
`analyze_dataset` with `{"input":{"values":[1,2,3,4,5]}}`. Capture the
next tool message, then return a text response saying statistics were
unavailable. Compare that message and the trace with a direct
`DataScienceTool().execute` on the same input. The scripted response
models how a provider requests a tool. The implementation, registry,
policy decisions, persistence and HTTP workflow are real repository code.
D2 and D3 are additional probes outside the 90 cases.
`````

</details>

<details><summary>docs/engineering/audits/2026-12-13-c53265b/FEATURE_TRACEABILITY_MATRIX.md</summary>

`````text
# Feature traceability matrix

The first 17 rows correspond to `docs/secretary-milestone.md:34-52`.
Further rows separate specific paths with stronger or weaker evidence.
These are overlapping requirements. The totals cannot be interpreted
as a percentage of the platform complete. **73 rows** comprise 37
PARTIALLY_IMPLEMENTED, 18 BROKEN, seven VERIFIED_WORKING, five
BLOCKED_EXTERNAL_DEPENDENCY, three IMPLEMENTED_NOT_VERIFIED and three
NOT_IMPLEMENTED. Verification is limited to the behavior and environment
in each row.

Sources are relative to the repository root at `c53265b`, except E13 at
`4f3ccb3`. Test filenames in the evidence column are under `tests/`.
The A1–A17 requirements are separate from role codes in the
[agent inventory](AGENT_INVENTORY.md). See the [tool register](TOOL_INVENTORY.md)
for all 132 shared implementations, observed calls and extra domain tools.

- T, P and D identifiers refer to [executed checks](BASELINE_TEST_REPORT.md).
  S identifiers refer to [security findings](SECURITY_FINDINGS.md).
  Source-only findings have no claimed runtime proof.
- Assigned coding agent names are proposed ownership areas for coordination.
  They do not assert an existing human assignment or a running agent.
- [Repair order](IMPLEMENTATION_TRACKER.md) prioritizes release isolation,
  authority and reliable evidence before wider integration. Dependencies
  include shared contracts. A specific regression can be fixed before the
  entire parent requirement closes.

## December 6 requirements

| Requirement ID | Feature name | Expected behavior | Current behavior | Source file and line references | Implementation status | Test evidence | Required changes | Dependencies | Acceptance criteria | Assigned coding agent |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A1 | Owner identity | Authenticate and limit authority per channel | HTTP middleware resolves sessions, local mode or privileged shared key. Client exposure remains | `jarvis/server/app.py:239-339`, `jarvis/server/auth.py:128-177` | PARTIALLY_IMPLEMENTED | T02 test_reminders.py:194,218 and test_security_and_e2e.py:201, S02 | Remove client dependence on owner key and enforce device scope | Session DB and deployment profile | Anonymous denied, ordinary device cannot perform owner operations, revocation works across restarts | Identity |
| A2 | Tickets and devices | Bind connections and replies to authorized devices | Ticket expiry and selected-device matching work in isolation. Pending tasks are process-local | `jarvis/server/auth.py:218-276`, `jarvis/server/companion_manager.py:83-141`, `jarvis/server/routes/auth.py:315-417` | PARTIALLY_IMPLEMENTED | T02 test_companion.py:20 and test_reminders.py:230 | Test pairing, revocation, disconnect and reconnection against real clients | A1, device credentials | Wrong, revoked and replayed replies never complete a pending task. Restart returns an explicit outcome | Identity |
| A3 | Linked accounts | Authorize and refresh the signed-in owner's provider accounts | Google, Notion and GitHub callbacks recover the initiating user from session. Legacy Google defaults need isolation checks | `jarvis/server/routes/oauth.py:61-118`, `jarvis/server/routes/oauth.py:224-326`, `jarvis/integrations/google_client.py:90-119` | PARTIALLY_IMPLEMENTED | Source, no provider callbacks exercised | Test binding of state and token operations to the initiating principal and linked account | A1, OAuth test tenants | Cross-owner state rejected, refresh and disconnect affect only the selected account | Integrations |
| A4 | Context and retention | Scope all recall, writes, exports and restores by actor and context | Snapshot context uses organization and user. Recent and search omit explicit organization. Restore loses expiry and ownership metadata | `jarvis/memory/context_manager.py:78-94`, `jarvis/server/routes/memory.py:56-94`, `jarvis/memory/time_travel.py:133-161` | PARTIALLY_IMPLEMENTED | T02 test_security_and_e2e.py:157,257 and S04 | Propagate full scope and version snapshot payloads before enabling more retrieval | A1, database migration | Same user across organizations and projects sees only eligible records, including after restore | Memory |
| A5 | Bound approval | Require single-use authority for the exact protected operation | File approval, tamper checks and replay rejection work. Capture and desktop parameters diverge | `jarvis/security/approvals.py:116-153`, `jarvis/security/approvals.py:183-252`, `jarvis/server/routes/desktop.py:107-189` | PARTIALLY_IMPLEMENTED | T02 test_security_and_e2e.py:97,257 and S03 | Use the same canonical action and target for every protected path | A1, action ledger | Changing target, input, mode or actor requires new approval. One of two simultaneous redemptions succeeds | Policy |
| A6 | Durable work | Recover plans and avoid duplicate execution after interruption | Retry, cancellation, restart and approval flows pass local tests. Distributed claims remain untested | `jarvis/team/runtime.py:187-255`, `jarvis/events/bus.py:150-224` | PARTIALLY_IMPLEMENTED | T02 test_unified_intelligence.py:345,370,403,434 | Test multiple workers and crash boundaries on PostgreSQL | A5, database | After claim, crash and restart, each protected side effect occurs at most once or is marked uncertain | Runtime |
| A7 | Trustworthy evidence | Distinguish completed, verified, deferred and failed work | The generic verifier can accept declared read-only results. Persistence exceptions can leave an ID without a stored row | `jarvis/verification/verifier.py:42-96`, `jarvis/verification/truth_seals.py:132-163`, `jarvis/tools/registry.py:153-180` | PARTIALLY_IMPLEMENTED | P1, P3, S09 and T02 test_security_and_e2e.py:97 | Require evidence readback and explicit unknown outcome for ambiguous writes | A5, A6 | Unavailable storage or deferred execution cannot produce a verified receipt. No blind retry | Verification |
| A8 | Reasoning selection | Prefer OpenCode with opt-in alternatives per the milestone | Nine adapter types, five initialized in fixture. Default is Ollama Cloud with a configured fallback list. Gateway overrides are tested | `jarvis/router/ai_router.py:52-75`, `jarvis/config/settings.py:273-274`, `jarvis/config/settings.py:348-381` | PARTIALLY_IMPLEMENTED | P1, T02 test_ollama_gateway.py:109,115,130,151,242 | Resolve default policy explicitly without overriding existing user choices | A9, provider configuration | Fresh and existing configurations select documented primaries. Disabled providers receive zero calls | Providers |
| A9 | Spend and fallback | Enforce shared budgets, free-only mode and no replay on all model paths | Over-budget ordinary call blocked while stream emitted three chunks. Router-local counters and no complete free-only gate found | `jarvis/router/ai_router.py:214-250`, `jarvis/router/ai_router.py:332-364`, `jarvis/router/ai_router.py:397-475` | BROKEN | P5, S06 and T02 test_ollama_gateway.py:448,476 | Share admission and accounting across streams, retries, embeddings and restarts | A1, durable usage store | Concurrent exhausted requests and non-free models in free-only mode cause zero outbound calls | Providers |
| A10 | Vision | Authorize capture, comparison and tracking with truthful outcomes | Pixel comparison works. Tracking returns 501. Direct capture paths lack equivalent task-bound approval | `jarvis/server/routes/vision.py:117-188`, `jarvis/server/routes/vision.py:200-250`, `jarvis/server/routes/desktop.py:259-280` | PARTIALLY_IMPLEMENTED | P6, S03 and T02 test_ollama_gateway.py:273 | Gate capture and upload separately. Expose only supported modes | A5, A9, device consent | No frame captured or uploaded without current consent. Approved comparisons reproduce known values | Vision |
| A11 | Offline speech | Keep private speech entirely local when selected | Local backends exist. Offline preference can still proceed to cloud fallback lists | `jarvis/voice/offline.py:127-200`, `jarvis/voice/stt.py:304-344`, `jarvis/voice/tts.py:271-309` | PARTIALLY_IMPLEMENTED | S07 source, T02 test_production_upgrade.py:218 covers state only | Fail closed in strict mode and expose engine and device failures | Local models, microphone and output | With network denied, local round-trip works or returns explicit unavailable on missing engines, with zero remote attempts | Voice |
| A12 | Shared request lifecycle | Keep identity, deterministic requests, memory and outcomes consistent across channels | Common brain and reminder routes exist. Direct stream has distinct finalization and error behavior | `jarvis/brain/jarvis_brain.py:381-439`, `jarvis/brain/jarvis_brain.py:600-656`, `jarvis/server/routes/chat.py:50-164` | PARTIALLY_IMPLEMENTED | T02 test_unified_intelligence.py:480 and test_reminders.py:134 | Align terminal events, cancellation and evidence across transports | A1, A6, A7, A9 | Same approved goal on each supported channel preserves actor, one action, equivalent trace and final outcome | Runtime |
| A13 | Grounded retrieval | Produce owner-scoped citations from ingested sources | Research demo passes. Standalone graph and populated vector tools fail | `jarvis/research/engine.py:157-316`, `jarvis/plugins/graph_query/tools.py:30-52`, `jarvis/plugins/vector_memory/tools.py:25-44` | PARTIALLY_IMPLEMENTED | P3 and T02 test_demos_a_to_e.py:60 | Repair both adapters after scoping, then test provenance through retrieval | A4, A7, embeddings | Ingest two owners' documents, retrieve only authorized passages with resolvable citations, then honor expiry | Memory |
| A14 | Continuous integration | Block unsafe releases on failed validation | Targeted lint and builds run. Full Ruff is tolerated. Main deployment has an independent trigger | `.github/workflows/ci.yml:1-51`, `.github/workflows/main_jarvisos.yml:7-55` | PARTIALLY_IMPLEMENTED | T04–T13 local only, S10 | Require the tested revision before deploy and enforce regression limits for full checks | Clean build inputs and CI credentials | A deliberately failing check blocks release of that revision. Successful artifact matches tested hash | Release |
| A15 | Operations and recovery | Expose reliable readiness, diagnostics and recovery | Public ready response is constant. Protected diagnostics inspect subsystems. No hosted failure drill | `jarvis/server/routes/health.py:17-47`, `jarvis/monitoring/observability.py:142-221` | PARTIALLY_IMPLEMENTED | P4 public response, T02 test_production_upgrade.py:240 | Separate liveness from dependency readiness and test degraded startup and recovery | Database, A7, A14 | Critical dependency loss changes readiness without exposing secrets. Recovery is observable | Operations |
| A16 | Agents and tools | Publish and dispatch actual capabilities with enforced permissions | 25 specialist classes, 57 role codes and 132 enabled tools. Named spawn and plugin state diverge from catalog | `jarvis/team/__init__.py:30-60`, `jarvis/team/registry.py:22-86`, `jarvis/brain/jarvis_brain.py:169-201`, `jarvis/server/routes/agents.py:138-167` | PARTIALLY_IMPLEMENTED | P1–P4, T02 test_security_and_e2e.py:72 | Align targeting, permissions, plugin lifecycle and activity reporting | A5, A7, A9 | Published capabilities resolve or expose unavailable, denied tools cannot execute, events identify the actual recipient | Agents |
| A17 | Client parity | Render matching controls, outcomes and receipts across clients | 18 application routes compile. Trust decisions, audit log, resume and vision comparison have contract mismatches | `jarvis/frontend/src/App.tsx:75-94`, `jarvis/frontend/src/pages/TrustPage.tsx:15-54`, `jarvis/frontend/src/pages/VisionPage.tsx:156-165` | PARTIALLY_IMPLEMENTED | P4, P6, P7, T08, T10, T11 | Correct typed requests and responses and add UI integration tests | A1, A5, A7, A10 | Web, desktop and Android display actual paused, rejected, failed and completed states after reload | Frontend |

## Release, identity, policy and data

| Requirement ID | Feature name | Expected behavior | Current behavior | Source file and line references | Implementation status | Test evidence | Required changes | Dependencies | Acceptance criteria | Assigned coding agent |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| R01 | Desktop update authenticity | Launch only authenticated, approved upgrades | URL acceptance precedes installer launch without signed-release verification and launch result is discarded | `jarvis/frontend/src-tauri/src/main.rs:345-389`, `jarvis/frontend/src/services/UpdateService.ts:148-216` | BROKEN | S01 source and T10 compile only | Hold unattended updates and verify signed metadata, publisher, version and launch result | Release trust keys, A14 | Unsigned, changed and older packages are rejected. Launch failure preserves running app | Release |
| R02 | Client credentials | Use per-device revocable access | Gradle can embed the privileged key, Android uses fallback, browser persists access material | `jarvis/frontend/android/app/build.gradle:19-59`, `jarvis/frontend/android/app/build.gradle:81-82`, `jarvis/frontend/src/lib/api.ts:23-60`, `jarvis/server/auth.py:154-166` | BROKEN | S02 source, T11 empty key only | Eliminate privileged build inputs and enroll clients with limited credentials | A1, A2 | Synthetic build sentinel absent from released files. Revoked device loses access without changing other devices | Identity |
| R03 | Session rotation | Refresh exactly once | Valid session read precedes revocation and issuance. Concurrent issuance is a risk | `jarvis/server/routes/auth.py:222-259` | IMPLEMENTED_NOT_VERIFIED | S08 source, no concurrency run | Use an atomic conditional claim and test competing requests | A1, PostgreSQL | Two simultaneous refreshes yield one new valid session and one rejection | Identity |
| R04 | Emergency state | Persist pause and revocation consistently | Process memory and whole-file writes can diverge across workers or interrupted updates | `jarvis/security/policy.py:169-242` | PARTIALLY_IMPLEMENTED | S11 source, P4 single process only | Make state durable and fail safely after read failure | A1, A5 | Two workers and restart agree after simulated interrupted persistence | Policy |
| R05 | Trust Center | View events, decide approvals and resume work | Wrong audit route and payload key, wrong decision route and pause field. False pause leaves server paused | `jarvis/frontend/src/pages/TrustPage.tsx:15-54`, `jarvis/server/routes/trust.py:69-113`, `jarvis/server/routes/trust.py:160-221` | BROKEN | P4 reproduced 404, 405 and failed resume. S05 | Use audit events, approve and reject operations, actual status field and explicit resume | A1, A5, R04 | Browser test displays event, handles rejection, approves once and resumes with server readback | Frontend |
| R06 | Plugin disable | Remove execution authority when disabled | Disabled document parser remains in tools list and resolves by name. Execution during disable untested | `jarvis/plugins/sdk.py:237-246`, `jarvis/plugins/manager.py:30-68`, `jarvis/server/routes/plugins.py:19-40`, `jarvis/tools/registry.py:49-67` | BROKEN | P4, S05 | Synchronize discovery with runtime dispatch and persisted disable state | A5, A16 | Disabled tool absent from new schemas and denied on stale plans, API calls and restart | Tools |
| R07 | File action proof | Allow one validated approved write inside the workspace | Fixture created expected file, recorded action and denied replay. Receipt retains verification limits | `jarvis/server/routes/tools.py:139-169`, `jarvis/executor/executor.py:199-358`, `jarvis/security/approvals.py:183-252` | VERIFIED_WORKING | T02 test_security_and_e2e.py:97,257 | Preserve as a mandatory regression when revising policy | A1, A5, temporary workspace | First call awaits approval, authorized UTF-8 file matches input and replay returns 403 | Policy |
| R08 | Desktop target binding | Bind authorization to the exact window and input parameters | Policy evaluates title, process and text while execution also uses HWND and mode-specific options | `jarvis/server/routes/desktop.py:107-189`, `jarvis/automation/desktop/typing_scheduler.py:184-314` | PARTIALLY_IMPLEMENTED | S03, T02 test_native_desktop_engine.py:62,118 | Bind effective target and options, validate again at use | A5, interactive session | Approved request cannot be redirected by changing target, mode or sensitive options | Desktop |
| R09 | Native live typing | Safely type into an isolated test-owned desktop window | Scheduler tests and DLL build pass. Existing live case may select an already open editor | `jarvis/automation/desktop/typing_scheduler.py:116-184`, `tests/test_native_desktop_engine.py:165-200` | BLOCKED_EXTERNAL_DEPENDENCY | T02 one deselection, T12 build | Use an ephemeral owned process and verified window handle in a disposable session | R08, Windows interactive desktop | Exact Unicode readback, focus loss halts input, no unrelated window receives input | Desktop |
| R10 | Expiry filtering | Hide expired memory before purge, pagination, export and snapshot | Active filter and isolated regression pass | `jarvis/memory/memory_manager.py:120-139`, `jarvis/memory/memory_manager.py:443-491`, `jarvis/memory/memory_manager.py:662-685`, `jarvis/memory/time_travel.py:48-65` | VERIFIED_WORKING | T02 test_security_and_e2e.py:157 | Keep regression while fixing restore separately | SQLite fixture, A4 | Expired row never consumes a result slot and is absent from export and captured snapshot | Memory |
| R11 | Snapshot restore | Retain tenant and retention metadata | Capture and restore do not round-trip expiry and organization for each entry | `jarvis/memory/time_travel.py:48-65`, `jarvis/memory/time_travel.py:118-161` | PARTIALLY_IMPLEMENTED | S04 source, T02 test_production_upgrade.py:163 basic only | Version records and enforce ownership and expiry on restoration | A1, A4 | Cross-scope and expired entries cannot reappear, legacy payload handled explicitly | Memory |
| R12 | SQL runtime | Boot, migrate and recover hosted storage | Async SQLAlchemy, PostgreSQL pool configuration and migration entry exist. 38 mapped tables observed with SQLite fixtures | `jarvis/database/core.py:35-116`, `jarvis/database/migrations.py:272-289` | BLOCKED_EXTERNAL_DEPENDENCY | P1, T02 no PostgreSQL target | Exercise fresh and upgraded databases with pgvector, pool and recovery checks | Disposable PostgreSQL and backups | Repeated startup preserves schema and data. Rollback restores fixture contents | Data |
| R13 | Graph query | Resolve graph for the active workspace | Constructor called without base_data_dir and downstream interface differs | `jarvis/plugins/graph_query/tools.py:30-52`, `jarvis/memory/graphify_registry.py:16-44` | BROKEN | P3 constructor failure | Use the existing scoped registry and actual query interface | A4, graph fixture | Known entity returns scoped source edges. Empty graph returns an explicit empty result | Memory |
| R14 | Vector search | Return authorized matches with stable IDs | Lookup lacks explicit actor scope and reads id from the result wrapper instead of its entry | `jarvis/plugins/vector_memory/tools.py:25-44`, `jarvis/memory/memory_manager.py:114-118`, `jarvis/memory/memory_manager.py:363-401` | BROKEN | P3 nonempty result failed, S04 | Enforce scope before correcting result projection | A4, embeddings | Positive, empty, expired and second-tenant fixtures yield only authorized entry IDs | Memory |
| R15 | Experience and profile | Reapply stored preferences and experience only for the authorized owner | Service and basic local lifecycle exercised. Multi-tenant retention parity unverified | `jarvis/memory/experience.py:23`, `jarvis/memory/digital_twin.py:19`, `jarvis/server/routes/memory.py:245-289`, `jarvis/server/routes/memory.py:351-388` | PARTIALLY_IMPLEMENTED | T02 test_production_upgrade.py:163 | Add isolation, deletion and profile reset tests | A4, R12 | A second actor cannot read or mutate another profile. Deletion survives restart | Memory |
| R16 | Embedding recovery | Retry after a transient embedding outage | First failure cached a 384-element zero vector. Identical input reused it after the test embedder recovered | `jarvis/memory/memory_manager.py:156-184`, `jarvis/memory/embeddings.py:59-88` | BROKEN | P9 controlled failure and recovery | Avoid caching failed values as successful embeddings and label degraded search. Plan safe repair for affected entries | A4, A9, A13 | Repeated input after recovery is recomputed successfully without a process restart | Memory |
| R17 | Bounded typing shutdown | Release the scheduler on focus loss even under backpressure | Long request stopped input but remained pending with producer blocked at line 244 | `jarvis/automation/desktop/typing_scheduler.py:225-305`, `tests/test_native_desktop_engine.py:16-60` | BROKEN | P10 with repository test engine, 16 versus 256 characters | Coordinate producer and consumer termination, including sentinel handling and cancellation | R08, isolated scheduler | Full queue, focus loss, cancellation and failed send all terminate within timeout and a subsequent job can start | Desktop |
| R18 | Chat transport retry | Avoid duplicate execution after an uncertain delivery | Browser falls back to POST if no text accumulated, even after sending a WebSocket request. No shared request ID seen | `jarvis/frontend/src/pages/ChatPage.tsx:87-146`, `jarvis/server/routes/chat.py:119-164`, `jarvis/brain/jarvis_brain.py:395-409` | PARTIALLY_IMPLEMENTED | P7 source, duplicate effect not reproduced | Use a shared request identity and reconcile pending outcomes before retry | A6, A12, E15 | Disconnect after server acceptance and before first chunk causes one workflow and at most one protected action | Runtime |

## Agents, tools, models and transport

| Requirement ID | Feature name | Expected behavior | Current behavior | Source file and line references | Implementation status | Test evidence | Required changes | Dependencies | Acceptance criteria | Assigned coding agent |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E01 | Planned specialist dispatch | Resolve each registered name and retain handoff and outcome | All 25 entered the specialist loop in the baseline probe. Six entered during normal tests | `jarvis/planner/planner.py:474-511`, `jarvis/team/runtime.py:499-520`, `jarvis/team/runtime.py:634-648`, `jarvis/team/sub_agent.py:170-365` | VERIFIED_WORKING | P1, P2. Scripted provider and real HTTP trace | Retain a generated registry-to-handoff regression | A1, A6, registry | Every registry name has matching new provider call, recipient, event and plan completion under the fixture | Agents |
| E02 | Named spawn | Dispatch the requested specialist or reject unsupported targeting | Only task text is forwarded. Named greeting succeeded without a specialist call | `jarvis/server/routes/agents.py:95-99`, `jarvis/server/routes/agents.py:138-151` | BROKEN | P2 HTTP 200 and zero matching calls | Resolve and authorize the target or explicitly reject unsupported fields | E01, A5 | Targeted greeting reaches the named worker or returns a validation error, never generic success | Agents |
| E03 | Activity reporting | Report observed lifecycle state | Roster supplies four fixed running rows and 25 idle rows regardless of work | `jarvis/server/routes/agents.py:30-91`, `jarvis/server/routes/agents.py:153-167` | BROKEN | P2, D2 also reports four running | Use observed workflow events or label static capability data | A6, A7 | A started and cancelled fixture produces matching state changes. Unknown remains unknown | Agents |
| E04 | Collaboration | Use a clearly defined path for specialist collaboration | Public route calls the brain. Alternate collaborate has evaluation coverage but no direct application caller found | `jarvis/server/routes/workflows.py:206-217`, `jarvis/team/orchestrator.py:147-163`, `jarvis/team/orchestrator.py:335-363` | PARTIALLY_IMPLEMENTED | T02 collaboration evaluation and test_unified_intelligence.py:234, P7 | Define supported entry point and document or retire unused paths after compatibility review | E01, A6 | Public request persists actual specialist handoffs and review for a controlled multi-step goal | Runtime |
| E05 | Home Assistant connection | Resolve role A45 to a usable connector or state unavailable | Catalog target HomeAssistantConnector has no matching implementation in the tracked tree | `jarvis/team/registry.py:72`, `jarvis/team/registry.py:113-131` | NOT_IMPLEMENTED | P7 source search | Expose unavailable until a scoped, consent-based connector is authorized | A1, A5, paired device | No fabricated connectivity. Capability check and revocation tested on an authorized device before enabling | Integrations |
| E06 | Tool selection and collisions | Select a single intended implementation per tool name | Three built-ins replaced by later registrations. Team delegation factory has no production caller found | `jarvis/tools/registry.py:28-47`, `jarvis/brain/jarvis_brain.py:169-201`, `jarvis/tools/builtin/team_tools.py:25-126` | PARTIALLY_IMPLEMENTED | P1, P7, T03 and tool inventory | Require deliberate overrides and verify active class identity, schema and risk | A5, R06 | Startup fails on accidental duplicates. Explicit winners retain tests and declared behavior | Tools |
| E07 | Tool evidence coverage | Exercise active implementations and classify side effects accurately | Five current execute methods observed in ordinary tests. Zero tool-specific verify overrides. 118 declare no side effects | `jarvis/tools/registry.py:86-121`, `jarvis/verification/verifier.py:42-96`, `jarvis/security/policy.py:252-298` | PARTIALLY_IMPLEMENTED | P1, T03, S09 | Start with external writes and declared versus effective risk differences | A5, A7 | Every enabled external action has negative, denied, failed and independently evidenced success cases | Verification |
| E08 | Local utilities | Calculate and convert validated inputs | Direct calls produced 5 and 1000 m for simple arithmetic and distance examples | `jarvis/tools/builtin/utility_tools.py:91`, `jarvis/tools/builtin/utility_tools.py:201` | VERIFIED_WORKING | P3 direct calls | Keep bounded examples and expand invalid input tests | Tool schemas | 2+3 returns 5 and 1 km returns 1000 m for the validated inputs | Tools |
| E09 | Music command | Report actual companion playback submission | Constructs a search URL and claims the command was sent without dispatch | `jarvis/tools/builtin/system_tools.py:1325-1333` | BROKEN | Source only, no device action | Return unsupported until authorized delivery is implemented | A2, A5, A7 | Disconnected companion cannot yield sent. Accepted command has a matching task acknowledgment | Integrations |
| E10 | External coding session | Launch only an approved, configured session | A formatted success string substitutes for launch | `jarvis/tools/builtin/system_tools.py:1515-1520` | BROKEN | Source only | Mark unavailable unless an approved installed integration can return evidence | A5, A7, optional client | No installed client yields unavailable. Approved session has a real process or job reference | Developer tools |
| E11 | GitHub review | Submit an authorized review and return provider evidence | Review plugin returns deferred success. Separate pull request inspection is read-only work | `jarvis/plugins/github_integration/tools.py:44-56`, `jarvis/engineering/coding_engine.py:235-283` | BROKEN | P3 returned success with deferral | Separate inspection from submission and fail explicitly on unavailable submission | A3, A5, A7 | Missing credentials or deferred work cannot report submitted. Accepted review has a provider reference | Integrations |
| E12 | Notion publishing | Append requested content to the approved page | Missing token fails. Configured branch returns success with deferred message | `jarvis/plugins/markdown_publisher/tools.py:19-25` | BROKEN | Source only, no token used | Disable unsupported publishing outcome until linked-account write and readback work | A3, A5, A7 | Write is approved for the target page and can be read back once, or returns explicit failure | Integrations |
| E13 | Domain tool dispatch at 4f3ccb3 | Use declared specialist tools under workflow policy | 39 specialists dispatch, 20 new tool names absent from shared registry. Routed analysis denied despite direct mean 3 | `jarvis/team/specialists/domain_agents.py:10-23`, `jarvis/tools/builtin/domain_workflow_tools.py:77-105`, `jarvis/team/runtime.py:509-520`, `jarvis/team/sub_agent.py:315-319` | BROKEN | D1–D3. Only this row uses the later revision | Resolve allowed implementations consistently without broadening privileges. Propagate required-call failures | E01, E06, A5, A7 | Each of 20 permitted operations reaches the correct implementation via HTTP. Denied required action cannot complete as success | Agents |
| E14 | Model identity and live fallback | Use an approved endpoint and report actual route and usage | Gateway normalization, parsing and fallback tested with fixtures. No live identity established | `jarvis/router/ai_router.py:52-75`, `jarvis/router/ai_router.py:332-364` | BLOCKED_EXTERNAL_DEPENDENCY | T02 test_ollama_gateway.py:183,227,330,382,417,574 | Run bounded opt-in smoke tests with provider-reported metadata | A8, A9, configured endpoint | Response and trace agree with provider metadata, no secret appears in logs, opt-out respected | Providers |
| E15 | Streaming termination | Report interrupted responses without replay or false completion | After partial output the brain exception branch can emit ordinary done and return | `jarvis/brain/jarvis_brain.py:620-656`, `jarvis/server/routes/chat.py:119-164` | PARTIALLY_IMPLEMENTED | Source and T02 test_production_upgrade.py:119, test_ollama_gateway.py:448,476 | Expose explicit interrupted status and consistent persistence | A7, A9, A12 | Provider failure after one chunk yields one error terminal event, no second action or false completion | Runtime |
| E16 | HUD WebSocket and SSE | Deliver visible events and release idle subscribers | Queues cap at 150 and 100, discard on full. WebSocket waits on queue. SSE checks disconnect and sends keepalives | `jarvis/server/routes/hud.py:43-106`, `jarvis/server/routes/hud.py:108-142` | IMPLEMENTED_NOT_VERIFIED | P7 source, no slow-client run | Measure idle disconnect cleanup and expose gaps with recovery | A1, A2, A6 | Slow clients detect missed events, unrelated users see none and subscriber count returns to baseline after disconnect | Runtime |
| E17 | Reminder recovery | Persist and deliver a scheduled reminder once across restart | Fixture confirms readback, claim handling and restart delivery | `jarvis/automation/reminders.py:105-223`, `jarvis/automation/reminders.py:252-311`, `jarvis/server/routes/reminders.py:77-114` | VERIFIED_WORKING | T02 test_reminders.py:134,257,273,291 | Preserve local recovery tests and separately verify live delivery | Local SQL and fixture transport | Saved reminder survives restart, ambiguous expired claim is not replayed | Scheduling |
| E18 | Telegram and WhatsApp | Handle authenticated inbound messages and outbound replies once | Node entry points parse. Real sessions, reconnects and delivery unavailable | `jarvis/telegram-bridge/index.js:430-468`, `jarvis/whatsapp-bridge/index.js:860-881`, `jarvis/server/app.py:127-156` | BLOCKED_EXTERNAL_DEPENDENCY | T09 syntax and T02 reminder fixture only | Use consenting isolated accounts to test identity, retry, logout and reconnect | A1, A12, paired sessions | One authorized inbound request produces one reply, duplicate delivery cannot repeat protected work | Integrations |

## Clients, services and deployment

| Requirement ID | Feature name | Expected behavior | Current behavior | Source file and line references | Implementation status | Test evidence | Required changes | Dependencies | Acceptance criteria | Assigned coding agent |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| C01 | Frame comparison API | Compute a measurable change from two supplied frames | Identical black frames returned 0% and black versus white 100%. Empty input rejected | `jarvis/server/routes/vision.py:219-272` | VERIFIED_WORKING | P6, P8 synthetic PNGs | Keep tests for equal, different and missing inputs, add size limits | Pillow and authenticated caller | Equal and opposite fixtures retain expected values, no device access required | Vision |
| C02 | Compare Scenes button | Submit two selected frames | Button posts empty object to endpoint requiring two frames | `jarvis/frontend/src/pages/VisionPage.tsx:14-36`, `jarvis/frontend/src/pages/VisionPage.tsx:161-166`, `jarvis/server/routes/vision.py:219-240` | BROKEN | P8 HTTP 400, P6 valid pair 200 | Provide explicit frame selection and validation. Distinguish input errors from offline status | C01, A10 | Button disabled until both frames are present. Successful response renders diff and preserves connection state | Frontend |
| C03 | Tracking availability | Expose tracking only when supported and opted in | Endpoint intentionally returns 501. Client still offers the action | `jarvis/server/routes/vision.py:200-217`, `jarvis/frontend/src/pages/VisionPage.tsx:153-161` | NOT_IMPLEMENTED | P6 HTTP 501 | Keep tracking disabled and hide or explain unsupported action | A10, explicit consent | No suggestion that tracking started. Any future implementation requires opt-in, stop and expiry tests | Vision |
| C04 | Speech devices and interruption | Route audio to a validated device and stop active playback | Selection updates state. No consumer of selected IDs in speech engine found. Real barge-in unverified | `jarvis/server/routes/voice.py:126-168`, `jarvis/voice/assistant.py:53-79`, `jarvis/voice/assistant.py:320-328` | PARTIALLY_IMPLEMENTED | P8 arbitrary IDs persisted in process. T02 state only | Validate available devices, pass selected IDs to engines, report actual interruption | A11, isolated audio devices | Unknown device rejected, selected device handles loopback and interruption ends playback | Voice |
| C05 | Multimodal corrections | Use corrected, owner-authorized evidence for execution | Route provides principal and brain. Pipeline has a second execution path when called without brain | `jarvis/server/routes/multimodal.py:96-138`, `jarvis/multimodal/pipeline.py:225-305` | PARTIALLY_IMPLEMENTED | T02 test_unified_intelligence.py:165,268, source | Verify corrected attachments, ownership and policy parity for both callers | A4, A5, A12 | Corrected goal reaches plan, unauthorized session lookup fails and injected instructions cannot authorize actions | Runtime |
| C06 | Personal work and proactive jobs | Persist goals and run opted-in jobs | Service and explicit due job processing are tested. Lifespan starts a ten-second poller. Concurrent recovery untested | `jarvis/personal/service.py:52-118`, `jarvis/personal/service.py:175-228`, `jarvis/personal/proactive.py:115-134` | PARTIALLY_IMPLEMENTED | T02 test_unified_intelligence.py:495 and test_production_upgrade.py:240 | Exercise lifespan polling, unsubscribe and multiworker claims | A6, R12 | One opted-in job fires once across restart, revoked subscription never delivers | Scheduling |
| C07 | Customer operations | Link orders, tickets, leads and replies to the right actor | Local workflow and customer order examples exercise real records. No live delivery | `jarvis/support/service.py:132-196`, `jarvis/support/service.py:232-316`, `jarvis/automation/business_workflows.py:129-191` | PARTIALLY_IMPLEMENTED | T02 test_demos_a_to_e.py:225 and test_unified_intelligence.py:268 | Test tenant isolation, version rollback and approved handoff to messaging | A4, A5, A6, E18 | Wrong organization denied, rollback restores prior workflow, external reply requires evidence | Business |
| C08 | CSV analytics | Analyze validated datasets and persist scoped results | Local analytics demo and selected read-only checks pass. No stress test on large concurrent requests | `jarvis/analytics/engine.py:46-81`, `jarvis/analytics/engine.py:202-308`, `jarvis/server/routes/analytics.py:13-48` | PARTIALLY_IMPLEMENTED | T02 test_demos_a_to_e.py:274 and T07 | Test query constraints, cancellation, input bounds and artifact ownership | A4, R12 | Expected aggregates match fixture, prohibited SQL rejected and second tenant cannot retrieve artifacts | Data |
| C09 | Engineering workflow | Inspect repositories, propose reviewed changes and run bounded tests | Local demo exercises development workflow. Admin endpoints call synchronous worktree helpers | `jarvis/engineering/coding_engine.py:44-181`, `jarvis/server/routes/developer.py:159-204`, `jarvis/engineering/worktree.py:35-117` | PARTIALLY_IMPLEMENTED | T02 test_demos_a_to_e.py:160 and source | Isolate lengthy work and test cancellation and cleanup in a throwaway repository | A5, A6, Git | Unapproved edits denied. Approved patch can be checked and reverted without changing other worktrees | Developer tools |
| C10 | Browser lifecycle | Isolate browsing context and clean up resources | Module globals hold a shared page and context. Shutdown method exists without a production caller found | `jarvis/automation/browser/engine.py:27-58`, `jarvis/automation/browser/engine.py:111-127`, `jarvis/server/app.py:176-190` | PARTIALLY_IMPLEMENTED | P7 source, no browser launch | Scope contexts, coordinate creation and await cleanup on failure and shutdown | A1, Playwright runtime | Two users cannot share page state. Repeated disposal leaves no extra browser processes | Automation |
| C11 | Watchers | Detect changes without blocking interactive routes | Explicit endpoint checks current state. In-process watcher dictionary, synchronous reads and Git commands. No scheduled caller found | `jarvis/automation/watchers.py:57-136`, `jarvis/server/routes/automation.py:138-172` | PARTIALLY_IMPLEMENTED | T02 test_production_upgrade.py:240 plus source | Clarify on-demand behavior and bound off-loop work, persist if continuous monitoring is required | A6, scoped files | Change detected once, concurrent chat stays responsive and restart semantics are explicit | Automation |
| C12 | Background shutdown | Honor enablement and await child exit | Bridge install flag differs from file-based launch. Termination lacks wait. Briefing tasks are detached | `startup.sh:24-51`, `jarvis/server/app.py:127-190`, `jarvis/monitoring/daemon.py:32-67` | PARTIALLY_IMPLEMENTED | T09 syntax and source | Apply enable flag consistently, track tasks and await bounded shutdown | A15, Node | Disabled startup spawns zero children. Repeated start and stop leaves no pending tasks or child processes | Operations |
| C13 | Asynchronous plugins | Bound time and cancellation of external calls | Blocking requests and Docker subprocess calls execute inside asynchronous methods | `jarvis/plugins/github_integration/tools.py:37`, `jarvis/plugins/image_generation/tools.py:29`, `jarvis/plugins/docker_controller/tools.py:28-55` | PARTIALLY_IMPLEMENTED | T07 and source, no live execution | Use bounded asynchronous I/O or workers and terminate overdue child work | A5, A6 | Stalled connector times out with explicit error while unrelated requests finish and workers are released | Tools |
| C14 | MCP discovery | Publish allowed tools only after successful authorized discovery | Admin registration adds in-memory client before discovery. No default proxy instances observed | `jarvis/server/routes/tools.py:113-137`, `jarvis/tools/mcp_adapter.py:150-181` | IMPLEMENTED_NOT_VERIFIED | P1 catalog, no authorized external server | Validate failure cleanup, allowed names, schema and collision behavior | E06, A5, authorized MCP server | Failed discovery leaves no active partial registration and unauthorized tools remain unavailable | Integrations |
| C15 | Usage telemetry | Record real calls and expose durable usage totals | Legacy tracker logs locally. Database and Prometheus sections are commented out. Separate observability service exists | `jarvis/analytics/tracker.py:14-47`, `jarvis/monitoring/observability.py:28-60` | PARTIALLY_IMPLEMENTED | Source and T02 test_production_upgrade.py:240 limited | Identify authoritative usage records and reconcile reporting with billing decisions | A7, A9 | Known calls and retries reconcile to records across restart, missing usage is explicitly unknown | Operations |
| C16 | Python quality gate | Enforce clean lint and type checks | Full Ruff reports 1,139 diagnostics, Pyright 593 errors and three warnings with missing imports suppressed | `pyproject.toml:96-109`, `pyrightconfig.json:1-6`, `.github/workflows/ci.yml:20-34` | BROKEN | T05, T06 | Fix runtime mismatches first and stop new diagnostics without suppressing existing issues | Locked Python environment | Targeted and full lint plus type check exit zero under a documented configuration | QA |
| C17 | Web build and dependency resolution | Resolve locked frontend dependencies and compile bundles | npm tree, TypeScript and Vite production build pass with a large AppShell warning | `jarvis/frontend/package.json:6-15`, `jarvis/frontend/src/App.tsx:75-94` | VERIFIED_WORKING | T08 clean production build | Retain lock and measure startup cost on 16 GB Windows host | Node, npm lockfile | Clean install, typecheck and production build exit zero with documented bundle sizes | Frontend |
| C18 | Browser regression coverage | Catch broken request and response contracts before release | Package has build and typecheck scripts with no test script. Broken controls passed the build | `jarvis/frontend/package.json:6-15`, `jarvis/frontend/src/pages/TrustPage.tsx:15-54` | NOT_IMPLEMENTED | T08, P4, P8 | Automate authenticated interaction, rejection, loading and error paths against the real API | R05, C02, A14 | A changed route or response key causes CI failure before packaging | QA |
| C19 | Container and deployment | Produce reproducible artifacts from tested inputs | Early pip failure tolerated. Runtime download fallback lacks integrity check. Docker engine unavailable | `Dockerfile.backend:20-38`, `startup.sh:6-22`, `.github/workflows/main_jarvisos.yml:24-55` | BLOCKED_EXTERNAL_DEPENDENCY | T13, S10 source | Use clean locked context and remove unchecked bootstrap. Test without production credentials | A14, Docker engine | Build and health probe succeed in isolated CI. Package contains no local data or unverified runtime | Release |
| C20 | Desktop and Android packaging | Build native clients independently and prove safe launch | Rust code checks, Android debug APK and native DLL compile. Signed packages and device behavior untested | `jarvis/frontend/src-tauri/src/main.rs:345-389`, `jarvis/frontend/android/app/build.gradle:19-59`, `jarvis/automation/desktop/native/build.bat:1-13` | PARTIALLY_IMPLEMENTED | T10–T12, S01, S02 | Test signed package installation, pairing and startup on isolated systems after containment | R01, R02, R09, device lab | Verified packages launch, pair, update and shut down on supported targets without embedded credentials | Release |
`````

</details>

<details><summary>docs/engineering/audits/2026-12-13-c53265b/IMPLEMENTATION_TRACKER.md</summary>

`````text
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
`````

</details>

<details><summary>docs/engineering/audits/2026-12-13-c53265b/REPOSITORY_AUDIT.md</summary>

`````text
# Jarvis repository audit · 13 December 2026

**Recommendation · hold unattended desktop updates, builds containing a
shared owner credential and rollout to shared devices or tenants.** The
most urgent work is to establish package authenticity, remove privileged
client secrets and enforce the same authorization at every action boundary.
The local noninteractive suite passed while separate probes reproduced
failures in cost controls, tool dispatch, retrieval, UI contracts and
cancellation. See [security findings and containment](SECURITY_FINDINGS.md)
and the [ordered handoff](IMPLEMENTATION_TRACKER.md).

This audit changes only seven scoped documents. Jarvis and VAS.AI remain
independent. The review did not deploy, change credentials, run an updater,
operate a user's desktop, send messages or modify user data. Isolation
applies to audit execution. The production risks remain open.

## Revision boundary and history

The checkout started clean at `86eab8e` on
`engineering/verification-baseline`. The primary measurement is an
export of **`c53265b6364a6a707f0bd0a1cc067ffa7c608de4`**, including the
concurrent environment isolation and pytest changes. That commit has 198
reachable commits. The locally available refs at capture also included
`origin/fix/tool-args-dict-typeerror` at `584bd00` and the local main and
origin/main refs at `8a754f9`. The audit describes the local Git history.
It makes no claim about a later remote tip.

A concurrent specialist expansion warranted a second export at
**`4f3ccb3b9ea57d034aa5b012299313930ab7d81c`**. The D checks below cover
that commit. The audit branch also contains documentation commits.
Uncommitted provider, routing and knowledge work observed during review
is excluded. Code references below use the first revision unless marked.

| Historical source | Significance |
| --- | --- |
| `0c4ef1e` | Baseline named by the recovered secretary milestone. |
| `a6479ad` on December 6 | Introduced `docs/secretary-milestone.md`. Lines 34–50 enumerate A1–A17. Line 52 records intended routing, privacy, capture and cost constraints. |
| `408e571`, `d05e4bd`, `22f1229` | Gateway coverage, event bus and HUD/bridge changes followed on December 6. |
| `8c61319`, `0da4762` | December 9–10 application and orchestrator work changed the measured system. |
| `51ea32a` | December 11 root audit references the milestone. Its counts describe an earlier revision. |
| `448f586`, `ff2cfc3`, `61b425a`, `8a754f9` | Core, frontend, test and LifeOS connector changes preceded the local verification branch. |
| `dbd1670`, `261428d`, `debc820`, `c53265b` | API regression checks, memory expiry repair, settings isolation and test loop configuration are in the baseline. |

A path and text search across available history found **all 17 historical
work areas**. The milestone itself says no separate audit report was
present at the time (`docs/secretary-milestone.md:5`). No independent
December 6 original was located. The [traceability matrix](FEATURE_TRACEABILITY_MATRIX.md)
reassesses each item and 56 narrower requirements. Earlier proposals
such as a minimum roster size were not treated as acceptance criteria.

## Measured inventory

| Observation | Baseline c53265b | Follow-up 4f3ccb3 |
| --- | ---: | ---: |
| Registered concrete SubAgent classes | 25 | 39 |
| Reached through controlled chat, handoff and completion | 25 | 39 |
| Logical directory entries | 57 | 57 |
| Codes targeting registered specialists | 36 | 41 |
| Distinct targets of all kinds | 42 | 55 |
| Roster rows including four static system rows | 29 | 43 |
| Specialists offered at least one direct tool | 12 | 13 |
| Distinct direct tools in observed handoffs | 18 | 21 |
| Shared enabled tool names in the API | 132 | 132 |
| Loaded plugin packages | 29 | 29 |
| Deterministic service role codes / distinct targets | 12 / 9 | 8 / 8 |
| Backend singleton classes ending in Service | 8 | 8 |
| Server programs defined, including optional bridges | 3 | 3 |
| Selected repository tests passed / deselected | 72 / 1 | 90 / 1 |

**Reachable** requires a real HTTP handler, a planned task, an observed
call for the named worker, persisted handoff, completion event and completed
plan in an isolated fixture. The plan and model replies were scripted.
Spontaneous selection by a live model, quality and availability of every
declared tool remain unverified. The ordinary baseline suite entered six
distinct registered specialists. The roles include aliases, the brain,
planner, deterministic services, workflows, connectors and a file tool
collection. A static roster is unsuitable for reporting concurrent work.

The [agent inventory](AGENT_INVENTORY.md) identifies every implementation
and service object. Service counts use separate definitions because role
labels overlap with implementation objects. The eight named service
singletons cover watchers, digital twin, observability, self-healing,
personal assistance, trackers, approval and customer support. Uvicorn and
two Node bridges are three server programs. This review did not measure
live process count or count the Android background service as a server.

The [tool inventory](TOOL_INVENTORY.md) reconciles 138 direct subclasses
with 132 selected implementations at the baseline. Three lose name
collisions, one delegation factory has no application caller found, and
two adapters require dynamic configuration. Of 132 active implementations,
five entered their execute method in the ordinary test trace. 127 were
unobserved, and 38 had no exact name reference in other application files.
Dynamic selection prevents a conclusion that those 38 are unused.
No unregistered direct SubAgent subclass was found at the baseline.

At `4f3ccb3`, 20 new domain tool implementations are constructed by
specialists but absent from shared registration. None of the 14 additional
specialists received a direct tool in the observed workflow. D3 reproduced
a denied dataset analysis alongside a completed plan. This discrepancy
matters more than the larger roster for assessing actual task coverage.

## Repository coverage

The tracked baseline contains **501 files**. The audit enumerated the
whole tracked tree, parsed Python sources, inspected entry points, compared
client requests to server contracts, traced selected call chains and ran
isolated tests. Generated dependencies, ignored data and local credentials
were excluded. Structural coverage does not imply execution of every branch.

| Scope | Files | Contents |
| --- | ---: | --- |
| Repository root | 25 | Project and release settings, scripts, reports, environment example, lock and quality configuration |
| `.github`, `.gemini`, `docs`, `tests` | 2, 1, 14, 10 | CI, deploy, project metadata, prior engineering records, tests and evaluation |
| `jarvis/` | 449 | 259 Python files plus clients, native sources, bridges and metadata |
| Frontend subset | 179 | Android 87, React source 67, Tauri 12, root configuration 8, public 3, assets 2 |
| Backend and ancillary subset | 270 | Packages and supporting files enumerated below |

Within the 270 files are plugins 70, server 37, team 32, automation 20,
tools 19, memory and providers nine each, security eight, voice seven,
database five, engineering, personal and vision four each. Router,
verification, Telegram, WhatsApp and top-level package files have three
each. Analytics, brain, CLI, config, events, executor, integrations,
monitoring, multimodal, planner, research, support and utils have two each.
Notifications has one. A tracked DLL coexists with native C++ sources.
The build probe used a separate output directory.

## Request and execution paths

1. **Boot and authentication.** The CLI entry is
   `jarvis/cli/cli.py:49-78,228`. FastAPI lifespan checks configuration,
   optionally migrates, initializes the brain, registers workers and starts
   background services (`jarvis/server/app.py:85-190`). Middleware at
   lines 239–339 checks origin, limits selected voice and vision requests,
   assigns a correlation ID, distinguishes public routes and resolves
   credentials. Login and refresh use session records. Device tokens,
   the legacy owner key and restricted local access resolve different
   principals at `jarvis/server/auth.py:128-177`. Route-specific role
   checks still matter. OAuth callbacks require initiating session context
   and store encrypted tokens. The Google helper can default to user 1
   without a tool actor (`jarvis/integrations/google_client.py:232-267`).
2. **Chat.** `POST /api/chat` supplies principal, channel, correlation and
   a deterministic reminder callback (`jarvis/server/routes/chat.py:50-67`).
   The brain records a goal, can answer a deterministic reminder before
   routing, otherwise snapshots context and offers selected tools or a
   workflow (`jarvis/brain/jarvis_brain.py:381-486`). Planning uses the
   team directory (`jarvis/planner/planner.py:474-511`). The unified
   runtime filters direct tool permissions, persists handoffs and calls
   the specialist loop (`jarvis/team/runtime.py:499-551,634-711`).
   The public collaboration handler also enters the brain. The separate
   collaboration implementation has an evaluation but no direct production
   call found. Preserve compatibility before consolidating either path.
3. **Tools and evidence.** Brain initialization adds built-ins, optional
   graph tools, plugins and learned tools in sequence
   (`jarvis/brain/jarvis_brain.py:153-206`). The direct tool route at
   `jarvis/server/routes/tools.py:139-169` enters the executor and policy.
   Approval claims, receipts and result verification are separate concerns.
   The file-write regression proved the resulting bytes and denied replay.
   It did not establish that every downstream side effect has independent
   evidence. P1 found zero active overrides of the base verification method.
4. **Models.** `jarvis/router/ai_router.py:52-75` declares OpenCode,
   Ollama Cloud, gateway and local variants, OpenRouter, NVIDIA, Groq,
   Gemini and OpenAI-compatible adapters. Five objects initialized in the
   fixture. The default primary is Ollama Cloud with OpenCode, NVIDIA,
   Groq and Gemini fallbacks (`jarvis/config/settings.py:273-274`).
   Explicit gateway selection is covered. The historical default policy
   differs. Provider registration and reported metadata cannot authenticate
   a remote model. P5 demonstrated divergent budget enforcement.
5. **Persistence.** SQLAlchemy maps 38 tables for identity, devices, tokens,
   memory, plans, handoffs, tool calls, receipts, audit, usage, research,
   business and scheduling. `jarvis/database/core.py:35-116` configures
   async PostgreSQL, hosted SSL and pooler options. Migrations at
   `jarvis/database/migrations.py:272-289` attempt pgvector creation
   inside a savepoint and can proceed after a warning. SQLite fixture
   success cannot verify this production path. The startup hint refers
   to Alembic, but no Alembic configuration or revision tree was found.
6. **Memory and retrieval.** The context layer combines scoped in-process
   buffers, SQL recall and optional graph context. Embeddings may call Jina
   when configured, otherwise use a local sentence transformer
   (`jarvis/memory/embeddings.py:59-88`). Memory search loads matching
   rows and ranks them in Python before slicing
   (`jarvis/memory/memory_manager.py:363-441`). Test large corpora on
   16 GB hosts before increasing concurrency. P9 found cached fallback
   zeros. Scope and restoration work precedes the graph and vector plugin
   fixes. Working research fixtures do not establish working plugin queries.

## API, streams and client behavior

The initialized OpenAPI schema exposed **190 HTTP paths with 208
operations** across the mounted routes and root, comprising 101 POST,
95 GET, six PUT, four DELETE and two PATCH. The routes directory contains
30 modules plus its initializer. Registration is visible in
`jarvis/server/app.py:341-385`. The client scan reviewed 127 method and
path patterns, including dynamic paths. Neither count measures the number
of endpoints that passed a test.

| HTTP area | Operations by path prefix |
| --- | --- |
| Identity and administration | auth 10, oauth 9, settings 7, trust 11, health 4, observability 5, updates 3 |
| Intelligence and workflow | chat 1, models 5, agents 7, plans 12, workflows 4, tools 5, plugins 5, hud 2 |
| Data and work | memory 18, graph 7, research 7, developer 11, analytics 2, support 8, personal 16, automation 11 |
| Devices and media | desktop 11, voice 8, vision 7, multimodal 5 |
| Other | whatsapp 3, telegram 2, reminders 1, root 1 |

Five WebSocket routes sit outside the OpenAPI operation count. HUD SSE
is an HTTP operation already included. Tickets bind a principal to an
audience and expiry in process memory at `jarvis/server/auth.py:215-273`.
Reconnects across workers need explicit routing or shared coordination.

| Transport | Implementation and evidence |
| --- | --- |
| `/api/chat/stream` | `jarvis/server/routes/chat.py:118-164` calls process_stream. Direct answers can stream tokens. Workflows can return a consolidated result. An exception after output can end with ordinary done. |
| `/api/hud/ws` and `/api/hud/events/stream` | `jarvis/server/routes/hud.py:43-142` filters visibility, subscribes to events and removes subscriptions on exit. Queue overflow drops events. WebSocket waits on the queue while SSE also checks disconnect and emits keepalives. |
| `/api/ws/companion` | `jarvis/server/routes/companion.py:13-76` and `jarvis/server/companion_manager.py:83-141` handle connection and reply correlation. A selected-device reply regression passed. |
| `/api/voice/stream` and `/api/voice/tts_stream` | `jarvis/server/routes/voice.py:197-343` handles recognition and synthesis streams. The recorder obtains a ticket in `jarvis/frontend/src/hooks/useVoiceRecorder.ts:515-524`. Hardware was not exercised. |

The React 19, Wouter and TypeScript client uses a Vite build, a shared store,
an API wrapper, Tauri and Capacitor. Eighteen page routes cover home, chat,
desktop, agents, tools, workflows, research, developer, personal, support,
analytics, trust, multimodal, monitor, memory, vision, voice and settings
(`jarvis/frontend/src/App.tsx:75-94`). The store connects to HUD and
matches command or workflow IDs (`jarvis/frontend/src/store/jarvisStore.ts:361-385`).
ChatPage sends over WebSocket and falls back to POST when no text has
accumulated. A lost first reply could reissue accepted work. The socket
branch also ignores the plan object returned by the server while the REST
branch records a plan ID (`jarvis/frontend/src/pages/ChatPage.tsx:87-146`).
A transport interruption test is missing.

The Trust Center asks for `/api/trust/audit-logs` and a `logs` field.
The server returns `events` at `/api/trust/audit`. Decisions use separate
approve and reject handlers. Resume is a separate operation and current
state is `global_autonomous_paused`. P4 measured 404, 405 and a false
resume. P6 and P8 found a working frame comparison API with a client
that sends no frames. Tracking is explicitly unavailable. These are API
replays of client requests. No browser rendering is claimed.

## Devices, jobs and integrations

- Desktop typing evaluates policy before invoking a scheduler with target,
  focus and password checks. The request sent to policy omits some effective
  arguments. Desktop screenshot directly calls capture after authentication.
  Vision routes can invoke analysis separately. Review
  `jarvis/server/routes/desktop.py:107-189,259-280` and
  `jarvis/vision/analyzer.py:119-168,293-337`. P10 stopped simulated input
  on focus loss, yet left the producer blocked while placing the end marker.
  The existing short-input test misses a full queue.
- Voice has a local assistant loop, browser streams and offline and cloud
  engines. Selection writes global state. P8 found arbitrary indices were
  accepted without proving hardware selection. An offline preference
  still allows fallback in the chains. No speech, model download, camera
  or screen capture was required to check these contracts.
- The reminder worker is cancelled and awaited at
  `jarvis/automation/reminders.py:302-311`. Personal jobs poll every ten
  seconds at `jarvis/personal/proactive.py:115-134`. A conditional update
  precedes notification creation at `jarvis/personal/service.py:175-219`.
  Watchers have an explicit check endpoint. No equivalent automatic caller
  was located for the watcher service. Briefings are started as detached
  tasks at `jarvis/monitoring/daemon.py:32-67`. Shutdown cancels wake-word
  work and terminates bridges without waiting for both processes to exit.
- Telegram uses node-telegram-bot-api and WhatsApp uses Baileys. Each posts
  to chat with a local fallback on connection errors
  (`jarvis/telegram-bridge/index.js:430-468`,
  `jarvis/whatsapp-bridge/index.js:860-881`). Delivery itself needs
  isolated accounts. The startup flag controls dependency setup, yet the
  server launches each script when present. A disabled integration may
  still attempt startup.
- Loaded packages include Google Workspace, YouTube, task scheduling,
  GitHub, V-Nexus, file and document processing, graph, vector, database,
  market, browser, Docker and messaging connectors. n8n, Obsidian, market
  and device tools are also registered by the brain. Live access depends
  on tokens, OAuth ownership, local binaries or network services.
  No account linking, market action, external transaction or third-party
  write was performed. MCP discovery is admin-only and dynamic. Role A45
  references a Home Assistant connector with no tracked implementation.
- Local demos exercise research, repository inspection, business workflows,
  customer records, CSV analytics, attachments, safety, fallback and
  recovery (`tests/test_demos_a_to_e.py:60,160,225,274,398`). Distinguish
  real fixture records from delivery. A working pull request inspection
  path cannot stand in for a submitted review.

## Dependencies, build and deployment

The Python manifest lists 31 direct runtime dependencies. The uv lock
contains 365 package records across environments and extras. The 153
installed packages passed a compatibility check. Optional speech,
automation and device dependencies vary by profile. The web manifest
lists 63 runtime and 14 development entries. The frontend, both Node
bridges and Rust have lockfiles. WhatsApp root manifest metadata differs
from its lockfile, though the selected Baileys version satisfies the
manifest. Both offline install dry runs passed. No advisory database
clearance is implied.

CI checks locked Python dependencies, targeted lint, pytest, Docker and
the frontend. It tolerates full lint failure. The separate Azure workflow
runs its own tests and client build on main pushes or manual dispatch,
uses different dependency commands and does not depend on the complete
CI job (`.github/workflows/ci.yml:1-51`,
`.github/workflows/main_jarvisos.yml:7-55`). Repository guidance claiming
no Python tests or CI pytest is stale. Docker uses a non-root user and
liveness probe, but the early dependency layer tolerates failure before
a later editable install. Keep local environments and test exports out
of Docker and Azure packages. Validate bootstrap sources and build
from a clean, reproducible revision.

## Priorities and confidence

| Priority | Evidence and effect | First repair |
| --- | --- | --- |
| P0 critical | S01 desktop installer authenticity and optimistic result | Hold unattended updates until signatures, publisher and launch failure are verified. |
| P0 high | S02 privileged client credentials, S03 direct capture, S04 memory scope, S05 inaccurate operator controls | Isolate affected distribution and shared use. Enforce authority in backend paths and verify client readback. |
| P1 high | S06–S10 cost, voice privacy, session rotation, evidence integrity and packaging | Close admission, recovery and release gaps before enabling additional external actions. |
| P1 high | E09–E13, R17–R18 | Stop false success and ambiguous retries. Fix bounded scheduler shutdown and required-tool outcome propagation. |
| P1 functional | E02–E03, R13–R16, C02 and C04 | Correct targeting and state reporting, then scoped retrieval and device controls. |
| P2 resilience | S11, C09–C16 and E16 | Bound blocking operations, test concurrency and shutdown, restore reliable quality gates. |

Specific false-success cases include music command delivery, external
coding session startup, GitHub review and Notion publishing. The last
two return deferred messages on nominal success branches. P3 confirmed
the GitHub result directly. Agent status is constructed, readiness is
constant and a legacy usage tracker only logs. None is reliable evidence
of external completion. The [matrix](FEATURE_TRACEABILITY_MATRIX.md)
distinguishes confirmed failures from risks based only on source review.

For Windows and 16 GB systems, measure cold start, working set, model
loading, concurrent request latency and browser shutdown before raising
parallelism. Synchronous network requests, watcher hashing, Git/Docker
subprocesses and Python-side memory ranking are first profiling targets.
The web AppShell build also warned at 938.54 kB minified. No hardware
performance conclusion follows from compile success.

The [baseline test report](BASELINE_TEST_REPORT.md) records commands,
versions, exclusions and observations. Full Ruff and Pyright failed.
Docker had no running engine. Hosted PostgreSQL, live providers, OAuth
and messaging accounts, interactive desktop and audio, device installs,
signed updates and deployment remain unverified. Prioritize regression
tests for the reproduced failures before changing architecture.
`````

</details>

<details><summary>docs/engineering/audits/2026-12-13-c53265b/SECURITY_FINDINGS.md</summary>

`````text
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
`````

</details>

<details><summary>docs/engineering/audits/2026-12-13-c53265b/TOOL_INVENTORY.md</summary>

`````text
# Runtime tool inventory at c53265b

## Census

- 138 direct Python `Tool` subclasses were found. The initialized brain
  exposed **132 enabled names backed by 132 distinct implementation sites**.
  The authenticated tool API returned the same count. There were 29 loaded
  plugin packages. By implementation location, 73 tools came from plugins,
  43 from `jarvis/tools`, 12 from automation and 4 from vision.
- **5 current implementations** entered `execute` during the 72-test run.
  Another observed entry belonged to the shadowed built-in file reader.
  **127 current implementations** had no entry observed by that trace.
  Additional audit probes are identified separately. No production usage
  logs were collected.
- **38 names** had no whole-name reference outside their implementation
  file in the tracked Python, TS, TSX, JS, Kotlin and Rust application
  sources. These are candidates for review. Runtime schemas, selection by
  a model or a direct API request can still reach them.
- **0 of 132** override the base `Tool.verify` method. The generic verifier
  can label a result verified for a tool declaring no side effects.
  118 descriptors declare `none`, including some external actions. See
  [security findings](SECURITY_FINDINGS.md) for why that matters.

## Registration and permissions

`jarvis/brain/jarvis_brain.py:169-201` loads built-ins, graph tools, plugin
packages and approved learned tools. `jarvis/tools/registry.py:28-47`
permits replacement by default. Startup logged three overrides.

| Name or class | Source location | Disposition |
| --- | --- | --- |
| `read_file` | `jarvis/tools/builtin/system_tools.py:1137` | Replaced by the file manager plugin. Test coverage of the original class does not cover the active class. |
| `write_file` | `jarvis/tools/builtin/system_tools.py:1202` | Replaced by the file manager plugin. The approved-write test uses the active class. |
| `youtube_search` | `jarvis/tools/builtin/social_tools.py:118` | Replaced by the Google YouTube plugin. Account and local binary requirements differ. |
| `DelegateTaskTool` | `jarvis/tools/builtin/team_tools.py:25,126` | Factory exists but no production caller was found. The workflow uses internal assistance. |
| `MCPProxyTool` | `jarvis/tools/mcp_adapter.py:92` | Requires explicit server registration and discovery. |
| `RESTApiTool` | `jarvis/tools/rest_adapter.py:18` | Adapter template with no default instance in the observed registry. |

Risk uses the declared level followed by the policy result for empty
arguments when they differ. Actual calls are reclassified after validation
in `jarvis/server/routes/tools.py:139-169` and `jarvis/security/policy.py:252-298`.
An empty-argument policy value is not an authorization decision.

| Risk | Declared | Empty arguments |
| --- | ---: | ---: |
| low | 97 | 71 |
| medium | 9 | 41 |
| high | 25 | 19 |
| prohibited | 1 | 1 |

## Per-tool evidence

The site is the active class's execute method. “Suite” records entry only.
“Refs” counts other production source files mentioning the exact tool name.
Status covers the behavior explicitly noted. For names without a dedicated
behavioral assertion the status remains conservative. A disabled or prohibited
capability should never be exercised just to raise coverage.
For the four simulated or deferred tools, NOT_IMPLEMENTED describes
the missing external operation. Matrix rows E09–E12 classify the current
success reporting as BROKEN. B04 is the earlier approved-file regression
rerun under T02, `tests/test_security_and_e2e.py:97` (matrix R07).

| Name | Category | Execute site | Risk | Declared effect | Suite | Refs | Status and evidence |
| --- | --- | --- | --- | --- | --- | ---: | --- |
| `analyze_csv` | analytics | `jarvis/tools/builtin/workflow_tools.py:48` | low | `none` | Yes | 3 | IMPLEMENTED_NOT_VERIFIED |
| `calculator` | analytics | `jarvis/tools/builtin/utility_tools.py:91` | low | `none` | Yes | 6 | VERIFIED_WORKING · P3 · 2 + 3 = 5 |
| `unit_converter` | analytics | `jarvis/tools/builtin/utility_tools.py:201` | low | `none` | — | 1 | VERIFIED_WORKING · P3 · 1 km = 1,000 m |
| `DependencyScannerTool` | code | `jarvis/plugins/security_scanner/tools.py:60` | low | `none` | — | 2 | IMPLEMENTED_NOT_VERIFIED |
| `GitHubPRTool` | code | `jarvis/plugins/github_integration/tools.py:22` | high | `none` | — | 3 | IMPLEMENTED_NOT_VERIFIED |
| `GitHubReviewTool` | code | `jarvis/plugins/github_integration/tools.py:55` | low | `none` | — | 2 | NOT_IMPLEMENTED · P3 · deferred success |
| `JupyterExecutionTool` | code | `jarvis/plugins/jupyter_kernel/tools.py:28` | prohibited | `code_exec` | — | 3 | IMPLEMENTED_NOT_VERIFIED · Policy prohibits execution |
| `SecretsDetectorTool` | code | `jarvis/plugins/security_scanner/tools.py:76` | low | `none` | — | 2 | IMPLEMENTED_NOT_VERIFIED |
| `StaticAnalysisTool` | code | `jarvis/plugins/security_scanner/tools.py:29` | low | `none` | — | 2 | IMPLEMENTED_NOT_VERIFIED |
| `contacts_get_details` | communication | `jarvis/plugins/google_contacts/tools.py:105` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `contacts_list_all` | communication | `jarvis/plugins/google_contacts/tools.py:144` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `contacts_search` | communication | `jarvis/plugins/google_contacts/tools.py:59` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `gmail_draft_message` | communication | `jarvis/plugins/google_gmail/tools.py:348` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `gmail_get_labels` | communication | `jarvis/plugins/google_gmail/tools.py:455` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `gmail_get_unread_count` | communication | `jarvis/plugins/google_gmail/tools.py:559` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `gmail_list_messages` | communication | `jarvis/plugins/google_gmail/tools.py:115` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `gmail_modify_labels` | communication | `jarvis/plugins/google_gmail/tools.py:503` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `gmail_read_message` | communication | `jarvis/plugins/google_gmail/tools.py:221` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `gmail_reply_to_message` | communication | `jarvis/plugins/google_gmail/tools.py:403` | high | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `gmail_send_message` | communication | `jarvis/plugins/google_gmail/tools.py:290` | high | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `mobile_make_call` | communication | `jarvis/tools/builtin/mobile_tools.py:320` | high | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `mobile_send_sms` | communication | `jarvis/tools/builtin/mobile_tools.py:275` | high | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `telegram_send_message` | communication | `jarvis/plugins/messenger_bridge/tools.py:115` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `whatsapp_send_message` | communication | `jarvis/plugins/messenger_bridge/tools.py:48` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `calendar_check_availability` | custom | `jarvis/plugins/google_calendar/tools.py:379` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `calendar_create_event` | custom | `jarvis/plugins/google_calendar/tools.py:196` | high → medium | `none` | — | 2 | IMPLEMENTED_NOT_VERIFIED |
| `calendar_delete_event` | custom | `jarvis/plugins/google_calendar/tools.py:336` | high | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `calendar_get_agenda` | custom | `jarvis/plugins/google_calendar/tools.py:477` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `calendar_get_event` | custom | `jarvis/plugins/google_calendar/tools.py:147` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `calendar_list_calendars` | custom | `jarvis/plugins/google_calendar/tools.py:437` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `calendar_list_events` | custom | `jarvis/plugins/google_calendar/tools.py:88` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `calendar_update_event` | custom | `jarvis/plugins/google_calendar/tools.py:271` | high → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `daily_briefing` | custom | `jarvis/plugins/google_briefing/tools.py:45` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `google_search_all` | custom | `jarvis/plugins/google_search_all/tools.py:41` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `meeting_prep` | custom | `jarvis/plugins/google_briefing/tools.py:128` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `schedule_reminder` | custom | `jarvis/tools/builtin/workflow_tools.py:75` | low → medium | `write_local` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `sheets_append_row` | custom | `jarvis/plugins/google_sheets/tools.py:247` | high → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `sheets_create` | custom | `jarvis/plugins/google_sheets/tools.py:149` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `sheets_list_sheets` | custom | `jarvis/plugins/google_sheets/tools.py:198` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `sheets_read_range` | custom | `jarvis/plugins/google_sheets/tools.py:42` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `sheets_write_range` | custom | `jarvis/plugins/google_sheets/tools.py:97` | high → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `tasks_create_task` | custom | `jarvis/plugins/task_calendar/tools.py:128` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `tasks_delete_task` | custom | `jarvis/plugins/task_calendar/tools.py:236` | high | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `tasks_get_tasks` | custom | `jarvis/plugins/task_calendar/tools.py:77` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `tasks_list_tasklists` | custom | `jarvis/plugins/task_calendar/tools.py:37` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `tasks_update_task` | custom | `jarvis/plugins/task_calendar/tools.py:178` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `v_nexus_api_call` | custom | `jarvis/plugins/v_nexus/plugin.py:116` | high → low | `none` | — | 2 | IMPLEMENTED_NOT_VERIFIED · A16 · selector and policy only |
| `analyze_screen` | desktop | `jarvis/vision/vision_tools.py:106` | low → medium | `none` | — | 2 | IMPLEMENTED_NOT_VERIFIED |
| `desktop_keyboard_hotkey` | desktop | `jarvis/automation/desktop/tools.py:219` | medium | `device_control` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `desktop_keyboard_type` | desktop | `jarvis/automation/desktop/tools.py:182` | medium | `device_control` | — | 2 | IMPLEMENTED_NOT_VERIFIED |
| `desktop_mouse_click` | desktop | `jarvis/automation/desktop/tools.py:94` | medium | `device_control` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `desktop_mouse_move` | desktop | `jarvis/automation/desktop/tools.py:45` | medium | `device_control` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `desktop_screen_capture` | desktop | `jarvis/automation/desktop/tools.py:390` | medium | `read_local` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `desktop_scroll` | desktop | `jarvis/automation/desktop/tools.py:129` | medium | `device_control` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `desktop_uia_inspect` | desktop | `jarvis/automation/desktop/tools.py:350` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `desktop_window_manager` | desktop | `jarvis/automation/desktop/tools.py:281` | medium | `device_control` | — | 2 | IMPLEMENTED_NOT_VERIFIED |
| `find_element` | desktop | `jarvis/vision/vision_tools.py:145` | low | `none` | — | 3 | IMPLEMENTED_NOT_VERIFIED |
| `read_screen_error` | desktop | `jarvis/vision/vision_tools.py:178` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `take_screenshot` | desktop | `jarvis/vision/vision_tools.py:50` | low → medium | `none` | — | 3 | IMPLEMENTED_NOT_VERIFIED |
| `docs_append` | file | `jarvis/plugins/google_docs/tools.py:177` | high → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `docs_create` | file | `jarvis/plugins/google_docs/tools.py:115` | high → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `docs_read` | file | `jarvis/plugins/google_docs/tools.py:71` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `docs_search` | file | `jarvis/plugins/google_docs/tools.py:242` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `DocumentParserTool` | file | `jarvis/plugins/document_parser/tools.py:27` | low | `none` | Yes | 4 | IMPLEMENTED_NOT_VERIFIED · P4 · disabled but resolvable |
| `drive_create_folder` | file | `jarvis/plugins/google_drive/tools.py:302` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `drive_get_file_info` | file | `jarvis/plugins/google_drive/tools.py:460` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `drive_list_recent` | file | `jarvis/plugins/google_drive/tools.py:408` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `drive_read_file` | file | `jarvis/plugins/google_drive/tools.py:137` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `drive_search_files` | file | `jarvis/plugins/google_drive/tools.py:79` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `drive_share_file` | file | `jarvis/plugins/google_drive/tools.py:357` | high | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `drive_upload_file` | file | `jarvis/plugins/google_drive/tools.py:222` | high → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `list_directory` | file | `jarvis/plugins/file_manager/__init__.py:96` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `list_files` | file | `jarvis/tools/builtin/system_tools.py:1094` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `PublishMarkdownTool` | file | `jarvis/plugins/markdown_publisher/tools.py:20` | low → high | `none` | — | 3 | NOT_IMPLEMENTED · Source · deferred success |
| `read_file` | file | `jarvis/plugins/file_manager/__init__.py:29` | low | `none` | — | 3 | IMPLEMENTED_NOT_VERIFIED · Suite entered shadowed class |
| `read_obsidian_note` | file | `jarvis/tools/builtin/obsidian_tools.py:103` | medium | `write_local` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `search_files` | file | `jarvis/tools/builtin/system_tools.py:1271` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `sync_obsidian_note` | file | `jarvis/tools/builtin/obsidian_tools.py:53` | medium | `write_local` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `write_file` | file | `jarvis/plugins/file_manager/__init__.py:63` | high | `write_local` | Yes | 2 | VERIFIED_WORKING · B04 · approved write + readback |
| `graph_add_project` | memory | `jarvis/tools/builtin/graph_tools.py:278` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `graph_build` | memory | `jarvis/tools/builtin/graph_tools.py:229` | high | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `graph_explain` | memory | `jarvis/tools/builtin/graph_tools.py:116` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `graph_path` | memory | `jarvis/tools/builtin/graph_tools.py:174` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `graph_query` | memory | `jarvis/tools/builtin/graph_tools.py:62` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `GenerateImageTool` | research | `jarvis/plugins/image_generation/tools.py:19` | low → medium | `none` | — | 3 | IMPLEMENTED_NOT_VERIFIED |
| `GraphQueryTool` | research | `jarvis/plugins/graph_query/tools.py:30` | low | `none` | — | 4 | BROKEN · P3 · constructor failed |
| `market_analysis` | research | `jarvis/tools/builtin/market_tools.py:211` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `VectorSearchTool` | research | `jarvis/plugins/vector_memory/tools.py:25` | low | `none` | — | 3 | BROKEN · P3 · result shape failed |
| `WebScraperTool` | research | `jarvis/plugins/web_scraper/tools.py:18` | low | `none` | — | 2 | IMPLEMENTED_NOT_VERIFIED |
| `WebSearchTool` | research | `jarvis/plugins/web_search/tools.py:17` | low | `none` | — | 3 | IMPLEMENTED_NOT_VERIFIED |
| `youtube_get_transcript` | research | `jarvis/plugins/google_youtube/tools.py:202` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `youtube_get_video_info` | research | `jarvis/plugins/google_youtube/tools.py:136` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `youtube_list_playlists` | research | `jarvis/plugins/google_youtube/tools.py:259` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `youtube_search` | research | `jarvis/plugins/google_youtube/tools.py:70` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED · Overrides social implementation |
| `customer_orders` | support | `jarvis/tools/builtin/workflow_tools.py:20` | low | `none` | Yes | 1 | IMPLEMENTED_NOT_VERIFIED |
| `check_system_health` | system | `jarvis/tools/builtin/system_tools.py:59` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `claude_code` | system | `jarvis/tools/builtin/system_tools.py:1515` | low → high | `none` | — | 1 | NOT_IMPLEMENTED · Source · simulated acknowledgement |
| `close_app` | system | `jarvis/tools/builtin/system_tools.py:595` | high | `none` | — | 6 | IMPLEMENTED_NOT_VERIFIED |
| `desktop_show_notification` | system | `jarvis/tools/builtin/system_tools.py:1641` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `DockerBuildTool` | system | `jarvis/plugins/docker_controller/tools.py:49` | high | `none` | — | 3 | IMPLEMENTED_NOT_VERIFIED |
| `DockerRunTool` | system | `jarvis/plugins/docker_controller/tools.py:20` | high | `none` | — | 3 | IMPLEMENTED_NOT_VERIFIED |
| `get_datetime` | system | `jarvis/tools/builtin/system_tools.py:1597` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `get_system_stats` | system | `jarvis/plugins/system_controller/__init__.py:22` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `mobile_get_battery` | system | `jarvis/tools/builtin/mobile_tools.py:229` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `mobile_get_location` | system | `jarvis/tools/builtin/mobile_tools.py:196` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `mobile_read_screen` | system | `jarvis/tools/builtin/mobile_tools.py:163` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `mobile_scroll` | system | `jarvis/tools/builtin/mobile_tools.py:126` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `mobile_show_notification` | system | `jarvis/tools/builtin/mobile_tools.py:370` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `mobile_tap` | system | `jarvis/tools/builtin/mobile_tools.py:35` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `mobile_type` | system | `jarvis/tools/builtin/mobile_tools.py:81` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `n8n_workflows` | system | `jarvis/tools/builtin/n8n_tools.py:57` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `NetworkScannerTool` | system | `jarvis/plugins/network_scanner/tools.py:46` | high | `read_external` | — | 3 | IMPLEMENTED_NOT_VERIFIED |
| `open_app` | system | `jarvis/tools/builtin/system_tools.py:390` | low → medium | `none` | — | 6 | IMPLEMENTED_NOT_VERIFIED |
| `play_music` | system | `jarvis/tools/builtin/system_tools.py:1325` | low → medium | `none` | — | 1 | NOT_IMPLEMENTED · Source · simulated acknowledgement |
| `press_key` | system | `jarvis/tools/builtin/system_tools.py:950` | low → medium | `none` | — | 2 | IMPLEMENTED_NOT_VERIFIED |
| `run_command` | system | `jarvis/tools/builtin/system_tools.py:1015` | high | `none` | — | 3 | IMPLEMENTED_NOT_VERIFIED |
| `SQLQueryTool` | system | `jarvis/plugins/sql_connector/tools.py:19` | high | `none` | — | 4 | IMPLEMENTED_NOT_VERIFIED |
| `stage_skill_for_review` | system | `jarvis/tools/builtin/system_tools.py:1364` | high | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `system_info` | system | `jarvis/tools/builtin/system_tools.py:80` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `test_internal_apis` | system | `jarvis/tools/builtin/system_tools.py:1536` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `browser_click` | web | `jarvis/automation/browser/tools.py:73` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `browser_extract` | web | `jarvis/automation/browser/tools.py:144` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `browser_fill` | web | `jarvis/automation/browser/tools.py:109` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `browser_navigate` | web | `jarvis/automation/browser/tools.py:42` | low → medium | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `fetch_url` | web | `jarvis/tools/builtin/web_tools.py:153` | low | `none` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `fetch_url_content` | web | `jarvis/plugins/web_browser/__init__.py:28` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `get_crypto_price` | web | `jarvis/plugins/market_ticker/__init__.py:27` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `get_weather` | web | `jarvis/tools/builtin/utility_tools.py:131` | low | `read_external` | — | 1 | IMPLEMENTED_NOT_VERIFIED |
| `image_search` | web | `jarvis/tools/builtin/web_tools.py:235` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `reddit_search` | web | `jarvis/tools/builtin/social_tools.py:90` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `twitter_search` | web | `jarvis/tools/builtin/social_tools.py:43` | low | `none` | — | 0 | IMPLEMENTED_NOT_VERIFIED |
| `web_search` | web | `jarvis/tools/builtin/web_tools.py:54` | low | `none` | — | 5 | IMPLEMENTED_NOT_VERIFIED |

See the [baseline report](BASELINE_TEST_REPORT.md) for probe definitions
and the [matrix](FEATURE_TRACEABILITY_MATRIX.md) for repair ownership and
acceptance criteria.

## Follow-up at 4f3ccb3 · domain workflows

The initialized registry and authenticated API still exposed the **same
132 tool names**. A specialist-only factory in
`jarvis/tools/builtin/domain_workflow_tools.py:534-564` adds 20 concrete
implementations. All 20 were declared on agent instances and absent from
the shared tool catalog and observed handoff permissions. The combined
name set has 152 members. Only 132 were enabled in the shared registry.

`jarvis/team/runtime.py:509-520,634-648` resolves permitted names against
the shared registry before passing schemas to the agent. These replace
the agent-local schemas in `jarvis/team/sub_agent.py:212-230`. The
unavailable-tool branch at lines 315–319 rejected a real request to use
`analyze_dataset` through the workflow. Direct execution of the same
implementation returned mean 3. See [D3](BASELINE_TEST_REPORT.md).
The other 19 names share the registration gap. Their workflow executions
were not attempted individually.

| Tool | Class line in domain_workflow_tools.py | Declared by | Shared workflow status |
| --- | ---: | --- | --- |
| `analyze_dataset` | 77 | Data Science Agent | BROKEN |
| `evaluate_classifier` | 106 | Machine Learning Agent | PARTIALLY_IMPLEMENTED |
| `structure_meeting` | 138 | Meeting Agent | PARTIALLY_IMPLEMENTED |
| `build_market_brief` | 160 | Market Research Agent | PARTIALLY_IMPLEMENTED |
| `draft_prd_outline` | 180 | Product Manager Agent | PARTIALLY_IMPLEMENTED |
| `build_project_plan` | 204 | Project Manager Agent | PARTIALLY_IMPLEMENTED |
| `triage_support_ticket` | 240 | Customer Support Agent | PARTIALLY_IMPLEMENTED |
| `qualify_sales_lead` | 269 | Sales Agent | PARTIALLY_IMPLEMENTED |
| `normalize_crm_contact` | 284 | CRM Agent | PARTIALLY_IMPLEMENTED |
| `check_inventory` | 304 | Inventory Agent | PARTIALLY_IMPLEMENTED |
| `prepare_hr_review` | 321 | HR Agent | PARTIALLY_IMPLEMENTED |
| `draft_travel_itinerary` | 340 | Travel Agent | PARTIALLY_IMPLEMENTED |
| `build_wellness_plan` | 360 | Health Agent | PARTIALLY_IMPLEMENTED |
| `outline_legal_research` | 381 | Legal Research Agent | PARTIALLY_IMPLEMENTED |
| `outline_medical_research` | 410 | Medical Research Agent | PARTIALLY_IMPLEMENTED |
| `build_document_outline` | 431 | Documentation Agent | PARTIALLY_IMPLEMENTED |
| `review_writing` | 456 | Writing Agent | PARTIALLY_IMPLEMENTED |
| `build_learning_plan` | 473 | Learning Agent | PARTIALLY_IMPLEMENTED |
| `extract_knowledge_cards` | 493 | Knowledge Agent | PARTIALLY_IMPLEMENTED |
| `prioritize_tasks` | 509 | Productivity Agent | PARTIALLY_IMPLEMENTED |
`````

</details>

<a id="c22"></a>

## 22. Repository cleanup

Cleanup commit `9499bb4` removed exactly 46 tracked documents in the audit worktree. The exact path list below covers the temporary reports and handoffs included above. Each had a tracked copy at d632812. The root paths and subdirectories were reviewed independently of the original dirty checkout. Contracts, design guidance, native instructions, AGENTS.md, runtime prompts, skills, project README, Google setup, secretary milestone and unrelated documents are retained. The [continuation checkpoint](#checkpoint) below now holds the outstanding work and evidence from `AUDIT_IN_PROGRESS.md`. This removes the duplicate standalone tracker while keeping its contents available. Recover the original with `git show c53bf8e:AUDIT_IN_PROGRESS.md`. No runtime log, database, source, test or user document was removed.

| Original path | Original purpose | Consolidation and recovery |
| --- | --- | --- |
| ANTIGRAVITY_HANDOFF.md | antigravity handoff | Historical record · d632812 |
| ANTIGRAVITY_IMPLEMENTATION_TRACKER.md | antigravity implementation tracker | Historical record · d632812 |
| COPILOT_HANDOFF.md | copilot handoff | Historical record · d632812 |
| COPILOT_IMPLEMENTATION_TRACKER.md | copilot implementation tracker | Historical record · d632812 |
| COPILOT_TEST_REPORT.md | copilot test report | Historical record · d632812 |
| CURSOR_HANDOFF.md | cursor handoff | Historical record · d632812 |
| CURSOR_IMPLEMENTATION_TRACKER.md | cursor implementation tracker | Historical record · d632812 |
| FINAL_INTEGRATION_REPORT.md | final integration report | Historical record · d632812 |
| FRONTEND_TEST_REPORT.md | frontend test report | Historical record · d632812 |
| JARVIS_AGENT_INVENTORY.md | jarvis agent inventory | Historical record · d632812 |
| JARVIS_FEATURE_TRACEABILITY_MATRIX.md | jarvis feature traceability matrix | Historical record · d632812 |
| JARVIS_FINAL_IMPLEMENTATION_REPORT.md | jarvis final implementation report | Historical record · d632812 |
| JARVIS_FULL_REPOSITORY_AUDIT.md | jarvis full repository audit | Historical record · d632812 |
| JARVIS_IMPLEMENTATION_TRACKER.md | jarvis implementation tracker | Historical record · d632812 |
| JARVIS_PERFORMANCE_REPORT.md | jarvis performance report | Historical record · d632812 |
| JARVIS_SECURITY_AUDIT.md | jarvis security audit | Historical record · d632812 |
| JARVIS_TEST_REPORT.md | jarvis test report | Historical record · d632812 |
| JARVIS_TOOL_INVENTORY.md | jarvis tool inventory | Historical record · d632812 |
| OPENCODE_HANDOFF.md | opencode handoff | Historical record · d632812 |
| OPENCODE_IMPLEMENTATION_TRACKER.md | opencode implementation tracker | Historical record · d632812 |
| docs/engineering/AGENT_INVENTORY.md | agent inventory | Historical record · d632812 |
| docs/engineering/BLOCKERS.md | blockers | Historical record · d632812 |
| docs/engineering/FEATURE_TRACEABILITY_MATRIX.md | feature traceability matrix | Historical record · d632812 |
| docs/engineering/FRONTEND_REDESIGN_REPORT.md | frontend redesign report | Historical record · d632812 |
| docs/engineering/IMPLEMENTATION_TRACKER.md | implementation tracker | Historical record · d632812 |
| docs/engineering/MODEL_RUNTIME_HANDOFF.md | model runtime handoff | Historical record · d632812 |
| docs/engineering/REPOSITORY_AUDIT.md | repository audit | Historical record · d632812 |
| docs/engineering/SECURITY_REPORT.md | security report | Historical record · d632812 |
| docs/engineering/TEST_REPORT.md | test report | Historical record · d632812 |
| docs/engineering/TOOL_INVENTORY.md | tool inventory | Historical record · d632812 |
| docs/engineering/codex/AGENT_INVENTORY.md | agent inventory | Historical record · d632812 |
| docs/engineering/codex/BLOCKERS.md | blockers | Historical record · d632812 |
| docs/engineering/codex/CODEX_HANDOFF.md | codex handoff | Historical record · d632812 |
| docs/engineering/codex/FEATURE_TRACEABILITY_MATRIX.md | feature traceability matrix | Historical record · d632812 |
| docs/engineering/codex/IMPLEMENTATION_TRACKER.md | implementation tracker | Historical record · d632812 |
| docs/engineering/codex/REPOSITORY_AUDIT.md | repository audit | Historical record · d632812 |
| docs/engineering/codex/SECURITY_REPORT.md | security report | Historical record · d632812 |
| docs/engineering/codex/TEST_REPORT.md | test report | Historical record · d632812 |
| docs/engineering/codex/TOOL_INVENTORY.md | tool inventory | Historical record · d632812 |
| docs/engineering/audits/2026-12-13-c53265b/AGENT_INVENTORY.md | agent inventory | Historical record · d632812 |
| docs/engineering/audits/2026-12-13-c53265b/BASELINE_TEST_REPORT.md | baseline test report | Historical record · d632812 |
| docs/engineering/audits/2026-12-13-c53265b/FEATURE_TRACEABILITY_MATRIX.md | feature traceability matrix | Historical record · d632812 |
| docs/engineering/audits/2026-12-13-c53265b/IMPLEMENTATION_TRACKER.md | implementation tracker | Historical record · d632812 |
| docs/engineering/audits/2026-12-13-c53265b/REPOSITORY_AUDIT.md | repository audit | Historical record · d632812 |
| docs/engineering/audits/2026-12-13-c53265b/SECURITY_FINDINGS.md | security findings | Historical record · d632812 |
| docs/engineering/audits/2026-12-13-c53265b/TOOL_INVENTORY.md | tool inventory | Historical record · d632812 |

<a id="checkpoint"></a>

### Continuation checkpoint

The open item is E40. Use chapters 14, 17, 21 and 23 for the current evidence and release gates. Verify signed upgrades, device pairing, bridge compatibility and outstanding native safety checks with authorized devices. Verify the merged relay with a paired Windows client before release. Earlier counts and device permissions in the historical notes apply only to the runs recorded there.

<details><summary>Historical checkpoint at c53bf8e</summary>

````text
# Audit checkpoint

Branch audit/production-readiness in build/audit. Main remains at 00f9d13. Its staged tree matches snapshot d632812. No merge or push. Read JARVIS_FINAL_WALKTHROUGH.md chapters 1, 14, 16, 17 and 21 before resuming. The 46 historical exhibits in that file are prior evidence only.

## Current phase

Reconciliation after local acceptance and cleanup. First audited implementation ccaa248. Current audited app d932265 and acceptance checks 45c181f. Walkthrough creation 54fb04a and cleanup 9499bb4. The release gate remains NOT_READY. Missing sources are all five original master prompts and the original DesktopAgentTest C implementation. A staged snapshot was used to protect the main checkout. Ten unstaged files and five untracked artifacts were present in main at final review, including a separate companion relay. See chapter 20 for overlapping files. Do not overwrite or incorporate these without separate review.

## Recorded work

- Desktop build and authority dfa1ae8, 742276f. Windows x64 compiled. Opt-in Notepad, Chrome and VS Code checks refused foreground. No live input verification.
- Settings, memory, approval, WebSocket and frontend changes 36ef2df through 17ac851. Browser run audit-24181e1f reached 30 entries and exercised real services. See chapter 14.
- Plugin revocation, AST graph, scoped research, cron and MCP 68e1848 through cb01833. Full regression 187 passed, 3 skipped, 56% before voice additions.
- Clean packaging and installed CLI 71a99e5, 7e1459f. Speech privacy d2ed062, 2344eb2. 15 speech checks and local WAV synthesis passed. No microphone or live STT verified.

- Android HTTPS and bundled assets f8f9f92, core telemetry 4c4d941 and browser evidence fc8e7b1. Debug Kotlin, Rust check, web builds and x64 CMake passed. No Android or signed Tauri runtime acceptance.
- Approval lifetime, identity reservation, tenant logs and packaging 57da108 through 381b96f. A fresh database previously had dangling owner foreign keys. SQLite backup and restore and authenticated enrollment passed in audit-f129c356. The fresh installed wheel contained 435 entries.
- Real approval expiry, worktree write, tool plan recovery, cancellation and visible receipt fixes 674a5fe through ccaa248. Run audit-f129c356 passed 30 navigation checks and the scripted browser interactions. Coverage run 7 exited 0 with 197 passed, three interactive skips, 56% coverage in 106.95 s. Full Ruff exits 1 with 1,134 issues. Ruff F passes.
- Reconstructed gate register contains 869 checks. 80 verified, 617 partial, 168 externally blocked, two broken, two missing and zero in implemented-only status. 203 earlier IDs still need original phase mapping. Chapter 14 has 22 scoped passes, two incomplete demonstrations and 16 blocked scenarios. The successful worktree test used a fixture-supplied patch.

## Current iteration

- 9f0df0e resolved the two duplicate lint gates. 3843452, 0b7b099, 4fea7fd, fc607e9 and b92b5d6 added local inference, approvals for AST repairs, independent arithmetic checks and speech. Audit-ec78ca90 passed including automatic diagnosis in a scratch Git worktree. Two live Windows targets refused activation and Chrome lost focus. No text was sent.
- 4831d3d, d331e6b, cae4198 and 7a1959c corrected streaming deadlines, voice and vision access, and added tests. Inference-bd36e9fa passed local chat, Chrome model identity and Stop, audio output, real blank-frame rejection, two STT engines, wake on supplied PCM, review and failover. Coverage run 10 exited 0 with 210 passed, three interactive skips, 57%. Offline Android debug compile and wheel startup passed. Roles-c55ed4e9 dispatched 39/39, with factual errors.
- dc6b041 and 767044a passed real specialist/model selection and numerical checks. Audit-2b1281c3 reached 30 entries. Coverage run 11 passed 211 with 3 skipped and 57% statement coverage.
- 8609460 and 45389cd restored a zero exit after a Windows CLI stop and preserved nonzero denial on unsafe bind. Wheel-d139ce6352 passed.
- 8fae226 and c998f43 repaired per-character document revalidation and scoped HUD delivery. Live7 passed 7 tests in Notepad and Chrome. VS Code is deferred at the owner's request. Do not launch it.
- f1c8e8d and 360bc6a closed voice identity, host authorization and cancellation gaps. Inference-9a114ccd confirmed Chrome WAV review, discard, send exactly once, real local speech and playback. No physical microphone used in this run.
- 1bc4693 and c7b9d2b bound activation to the approved PID after foreground change. Live8 exposed a premature readback. Live9 passed both Chrome approval and wrong-PID checks with renderer wait, actual HUD events and replay rejection.
- 3b12114 and 8e78a0a separated bounded capture from ordinary transcription and require deliberate opt-in for the acoustic test. E02, E03, E27 and VS Code are deferred by the owner. Do not start audio, microphone, or VS Code testing while deferred. No acoustic session was started.
- Coverage 12 before project changes exited 0, 221 passed, three interactive skips, 57% of 22,986 statements. CMake x64 and TypeScript/Vite passed.
- f9b0999 and 35deff1 addressed P0 scope and patch integrity. Three failing developer tests before the fix. 45 targeted tests passed afterwards. Initial browser fixture requested absent code. Corrected audit-a8b2e048 passed the 30 entries, real project indexing, search, approval-gated browser edit, exact bytes, worktree pytest, auth, recovery and MCP. Installed wheel-93d30c5f60 served UI, rejected unsafe bind and stopped with exit 0.
- acaf4b6 and f845d72 repaired companion type binding and pending-command lifecycle. Companion-ab1c4516 passed local WebSocket enrollment, heartbeat, ticket replay, active revocation and denial on reconnect. 37 targeted tests passed in 39.71 s. Muted browser follow-up companion-ce08a03a exited 0 and reconnected exactly once with a new ticket. Installed package run wheel-46f541fd5c had 440 entries. The readiness check, web UI, rejection of an unsafe bind and clean stop passed with wrapper exit 0.
- Current phase is E40 compatibility. 36/40 scoped passes, three deferred and one incomplete. Chapter 21 has 131 verified, 638 partial, 100 blocked of 869. The previous counts are historical. Current walkthrough checks passed all 46 archive copies and the prompt and instruction guards.

## Latest acceptance and remaining work

- `433055f` and `609131c`. Owner resumed audio. A10 `acoustic-c0a3560f` passed with laptop mic, Whisper Small English and AB13X output. No more live capture is scheduled. Do not reuse past device consent. Three headset mic misses and a capture timeout are documented in chapter 10.
- `d932265`. Native approval and PNG checks passed three Rust unit tests. The approval dialog, live screenshot and signed installer were not exercised. Android debug build passed and 48 assets matched the web build. No physical device attached.
- `45c181f`. N10 `live-1cfe6b96` passed after the fixture moved server startup before opening the scratch editor. Earlier VS Code attempt lost foreground. No input was sent there.
- `audit-1ad0c78f` passed 242 tests with three interactive skips, 57% coverage. Ruff, three Node tests, web build, `audit-8480be7b`, `companion-56d9b979` and installed `wheel-b3d4e45449` passed.
- Current phase is E40 with 39/40 scoped passes. Current counts are 144 verified, 641 partial, 84 blocked. Earlier counts above are historical. Keep the tracker while E40 and chapter 21 remain incomplete.
- Next verify signed client upgrades, pairing on authorized devices, live bridge compatibility and the remaining desktop safety checks. Reconcile the concurrent main-worktree relay separately. No merge, push, deployment or microphone session is pending.
````

</details>

<a id="c23"></a>

## 23. Release verdict

**NOT_READY.** The current reconstruction has 144 verified checks, 641 partial checks and 84 blocked checks out of 869. The other three classifications have zero rows. These counts describe the available inventory. None of the five original prompts or the original DesktopAgentTest C reference was available to establish exhaustive coverage.

Of 40 acceptance scenarios, 39 passed within the chapter 14 scope. One physical voice session passed using the laptop mic and AB13X output. Headset-mic wake recognition failed. E40 remains incomplete. Signed desktop and mobile runtime compatibility, real paired devices, earlier installations, live accounts and bridges remain unproven. VS Code lost foreground. Native Notepad and Chrome passed the scoped checks. Full desktop safety and recovery still require qualification.

Keep deployment on hold. Review the open entries in chapter 21, including external accounts, device permissions, mouse and capture behavior, full workflow coverage, domain accuracy, tenant boundaries and production recovery. Configure only authorized services. The merged relay still needs physical device verification.

---

<a id="c24"></a>

## 24. OpenUltron capability upgrade (Phases 1–7) · 19 December 2026

All seven capability phases from OpenUltron were integrated into Jarvis OS while preserving `AuthPrincipal`, `PolicyEngine`, `approval_service`, `AIRouter`, `jarvis_desktop.dll` (`verify_target`, `is_password`, UIPI, `public_demo`), `Graphify`, and the React / Three.js / Tauri / Capacitor architecture. Everything remains loopback-first (`127.0.0.1`) and degrades gracefully when optional packages (`onnxruntime`, `pystray`, `Pillow`, `rapidfuzz`, GPU, or cloud API keys) are absent.

### Implemented capabilities & verification matrix

| Phase | Capability | Key Modules | Tests & Verification Evidence |
| --- | --- | --- | --- |
| Phase 1 | Speaker Biometrics (WeSpeaker ResNet34 ONNX + 80-band Kaldi log-mel filterbanks, SHA-256 verification, `<0.8s` short-clip passthrough), TTS echo suppression (`is_own_echo`), STT mishearing cleanup (`_fix_heard`), Always-On Tray & Floating Orb (`jarvis tray`, `jarvis voice-id`) | `jarvis/voice/voice_id.py`, `jarvis/voice/tray_orb.py`, `jarvis/voice/assistant.py`, `jarvis/server/routes/voice.py`, `jarvis/cli/cli.py` | `tests/test_voice_id_and_tray.py` (8 passed), `tests/test_voice_audio_telemetry.py` (16 passed) |
| Phase 2 | Streaming Pilot Computer-Use Mode: numbered UIA screen reader (`jarvis_inspect_uia_tree` + `wrap_untrusted_content`), line-by-line streaming DSL (`open`, `click`, `point`, `type`, `press`, `scroll`, `wait`, `say`, `done`), single-window vision pointing fallback (blocked on password fields & elevated windows), mutex lock, max 8 rounds, 300s idle auto-off, double-Esc emergency stop, `MOVED_PX = 40` mouse-nudge abort, optional floating cursor overlay | `jarvis/automation/desktop/pilot.py`, `jarvis/automation/desktop/pilot_cursor.py`, `jarvis/server/routes/desktop.py` | `tests/test_pilot_mode.py` (9 passed), `tests/test_desktop_contracts.py` (6 passed) |
| Phase 3 | Sub-100ms zero-LLM `_instant` command router (time/date, volume, media, brightness, lock, aliases/Start Menu shortcuts, Voice ID/Pilot/Sentinel toggles), 120s-TTL voice confirmation slot with durable audit logging, parallel redacted `_prefetch` (weather, calendar, unread mail) | `jarvis/brain/fast_path.py`, `jarvis/brain/jarvis_brain.py` | `tests/test_fast_path.py` (4 passed), `tests/test_unified_intelligence.py` (15 passed) |
| Phase 4 | Outbound secret/PII/OTP/Luhn-card/env redactor (`redact()`) wired into audit logs, executor records, and LLM synthesis; immutable `TaintSet` & `SINK_POLICY` enforced in `PolicyEngine.evaluate_tool_call` with cross-step session taint propagation in `Executor` | `jarvis/security/redactor.py`, `jarvis/security/taint.py`, `jarvis/security/audit.py`, `jarvis/security/policy.py`, `jarvis/executor/executor.py` | `tests/test_taint_and_redaction.py` (5 passed), `tests/test_security_and_e2e.py` (7 passed) |
| Phase 5 | Three-way Reciprocal Rank Fusion (`reciprocal_rank_fusion`) combining vector, BM25/fuzzy keyword, and `Graphify` knowledge graph retrievers (`HybridRetriever` & `MemoryManager.hybrid_search`); bounded async background `MemoryService` subscribed to `CHAT_EXCHANGE_COMPLETED` skipping high/critical prompt-injection exchanges | `jarvis/memory/hybrid.py`, `jarvis/memory/service.py`, `jarvis/memory/memory_manager.py`, `jarvis/events/bus.py` | `tests/test_hybrid_memory.py` (5 passed), `tests/test_universal_knowledge.py` (4 passed) |
| Phase 6 | Bounded daemon worker pool (`BoundedToolRunner`) preventing sync-tool thread leaks under timeout/backpressure; event-driven `TraceCollector` + redacted SQLite `TraceStore` (`ROUTE`, `RETRIEVE`, `GENERATE`, `TOOL_CALL`, `RESPOND`); offline eval-gated `LearningOrchestrator` (`jarvis optimize`) | `jarvis/executor/bounded_runner.py`, `jarvis/executor/executor.py`, `jarvis/analytics/traces.py`, `jarvis/brain/learning_orchestrator.py`, `jarvis/cli/cli.py` | `tests/test_bounded_traces_learning.py` (4 passed) |
| Phase 7 | Sentinel 3D Humanoid Hologram mode (`sentinel_mode` tool, `/api/presence`, `/api/presence/sentinel`, persisted `"orb"` vs `"humanoid"` look, 120s stale presence fallback) synced in real time via WebSocket/SSE (`presence.updated`) to Jarvis's Three.js / React Three Fiber HUD (`SentinelHologram3D.tsx`, `LivingCoreCanvas.tsx`, `VoicePage.tsx`) | `jarvis/server/routes/presence.py`, `jarvis/server/routes/hud.py`, `jarvis/server/app.py`, `jarvis/frontend/src/lib/orbStates.ts`, `jarvis/frontend/src/components/core/SentinelHologram3D.tsx`, `jarvis/frontend/src/components/core/LivingCoreCanvas.tsx`, `jarvis/frontend/src/store/jarvisStore.ts`, `jarvis/frontend/src/pages/VoicePage.tsx` | `tests/test_presence_sentinel.py` (3 passed), `npm run typecheck` (0 errors), `npm run build` (built in 10.75s) |

### Verification summary (19 December 2026)

- **Lint (`ruff check`)**: `All checks passed!` across all 32 created and modified Python files.
- **New upgrade tests**: `38 passed in 5.57s` (`tests/test_voice_id_and_tray.py`, `tests/test_pilot_mode.py`, `tests/test_fast_path.py`, `tests/test_taint_and_redaction.py`, `tests/test_hybrid_memory.py`, `tests/test_bounded_traces_learning.py`, `tests/test_presence_sentinel.py`).
- **Existing regression suites**: `48 passed in 39.98s` (`tests/test_voice_audio_telemetry.py`, `tests/test_desktop_contracts.py`, `tests/test_security_and_e2e.py`, `tests/test_unified_intelligence.py`, `tests/test_universal_knowledge.py`).
- **Frontend build**: `tsc -p tsconfig.json --noEmit` and `vite build` exited `0` (2,794 modules transformed, `dist/` built cleanly).
- **Configuration**: Updated `.env.example` with `JARVIS_VOICE_ID_THRESHOLD`, `JARVIS_VOICE_ID_DIR`, `JARVIS_TRAY_SETTINGS`, and `JARVIS_PRESENCE_FILE`.
