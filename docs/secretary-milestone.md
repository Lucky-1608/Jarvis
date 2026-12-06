# Jarvis secretary audit and first milestone

## Baseline

HEAD was `0c4ef1ee2acc47d13fe07659e77088afca45f12a` on `main`, matching the named audit commit. `git status --short --branch` and `git diff --stat` showed a clean checkout. Git warned that the global ignore file was unreadable. No separate audit report was present. The IDs below follow the work areas in the request.

| Baseline command | Result |
| --- | --- |
| `.\.venv\Scripts\python.exe -m jarvis --help` | Passed. The CLI parsed commands on Python 3.11.15. |
| `.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider` | Failed because pytest was missing from the repository venv. The available system `python -m pytest -p no:cacheprovider` collected zero tests. |
| `.\.venv\Scripts\python.exe -c 'import fastapi, sqlalchemy, pydantic_settings, aiosqlite, httpx'` | Failed on missing SQLAlchemy. No full server baseline was run with workspace credentials. |
| `ruff.exe check --no-cache --statistics jarvis` | 792 existing diagnostics. The repository venv had no Ruff. |
| `npm.cmd --prefix jarvis/frontend run typecheck` | Failed in the installed dependency tree on missing `lucide-react` declarations. Node was v24.16.0. |
| `node --check jarvis/telegram-bridge/index.js` and `node --check jarvis/whatsapp-bridge/index.js` | Both passed syntax checks. |

A subsequent clean install of the baseline frontend reported a missing `react-is` lock entry. The milestone pins a typed Lucide version and synchronizes that entry. Build validation uses a separate copy of the frontend and leaves the installed local dependencies in place.

## Entry points at the baseline

| Entry point | Authentication and context | Route to execution, verification, persistence and response |
| --- | --- | --- |
| [Dashboard and REST](../jarvis/server/routes/chat.py) | [HTTP middleware](../jarvis/server/app.py) accepts a shared key or local bypass. [Browser client](../jarvis/frontend/src/lib/api.ts) can store the key. | `brain.process` builds global recall and a plan, executes tools, checks results, emits a Truth Seal and writes conversation memory. REST maps the result directly. |
| [Streaming chat](../jarvis/server/routes/chat.py) | [WS helper](../jarvis/server/auth.py) accepts the shared key or a process-local ticket with an expiry. Chat uses the same global brain. | `brain.process_stream` uses a heuristic to call the full path or stream from a provider. The provider branch omits the full action and persistence path. |
| [Dashboard voice](../jarvis/server/routes/voice.py) and [CLI voice](../jarvis/voice/assistant.py) | HTTP/WS guards apply to dashboard speech. CLI uses the local process identity. | Dashboard transcribes and sends text through chat, then calls speech synthesis. CLI calls brain directly. STT/TTS routes have their own fallback chains. |
| [Telegram](../jarvis/telegram-bridge/index.js) and [WhatsApp](../jarvis/whatsapp-bridge/index.js) | Telegram filters sender ID. WhatsApp filters owner/self-chat. Both forward through the shared HTTP key with no trusted conversation envelope. | Both call REST, format the returned text and send through their respective bridges. Status goes through the event bus. A transport retry can reissue chat. |
| [Companion](../jarvis/server/routes/companion.py) and [Android service](../jarvis/frontend/android/app/src/main/java/com/jarvis/app/JarvisBackgroundService.kt) | Generic WS credentials and client-declared device type. | [Manager](../jarvis/server/companion_manager.py) dispatches commands and previously resolved replies by task ID alone. Pending tasks and connections are in memory. Companion results feed tools and UI. |
| [CLI chat](../jarvis/cli/cli.py), [background agents](../jarvis/automation/background_agent.py) and [wake word](../jarvis/voice/wake_word.py) | Local process, no explicit actor or project passed into the brain. | CLI calls brain directly. Background loops and event subscribers perform subsystem actions or notifications outside the chat path. |
| [Direct tools](../jarvis/server/routes/tools.py), [workflow approval](../jarvis/server/routes/workflows.py), and [vision](../jarvis/server/routes/vision.py) | Global HTTP guard, without target-bound approval. | Direct tool execution uses a caller boolean, workflow approval resumes an in-memory plan, and standalone vision calls its analyzer directly. They diverge in execution and evidence. |

## Requirements at the baseline

| ID | Status | Verified in checkout |
| --- | --- | --- |
| A1 Owner identity | Partial | Shared-key auth, anonymous local requests, permissive CORS and a startup script trusting all forwarded IPs. No owner browser session was found. |
| A2 Tickets and devices | Partial | Expiring one-use WS tickets were unscoped. Companion tasks were in-memory and lacked individual device credentials and revocation. |
| A3 OAuth | Partial, runtime unverified | [Authlib](../jarvis/integrations/oauth.py) registers Google, Notion and GitHub. [Callbacks](../jarvis/server/routes/oauth.py) use Authlib and a default user. [Models](../jarvis/database/models.py) store tokens as strings. Google account management and refresh use [GoogleClient](../jarvis/integrations/google_client.py). Notion has a linking route. GitHub also has a [separate plugin](../jarvis/plugins/github_integration/tools.py). |
| A4 Memory context | Partial | [Context manager](../jarvis/memory/context_manager.py) and [SQL memory](../jarvis/memory/memory_manager.py) lack an end-to-end authenticated owner/channel/conversation/project scope. |
| A5 Approval | Partial | [Executor](../jarvis/executor/executor.py) uses tool metadata and a boolean. A durable action and target-bound approval was not found. |
| A6 Durable execution | Not found | General workflow history and approvals live in [brain memory](../jarvis/brain/jarvis_brain.py). The existing [Tasks plugin](../jarvis/plugins/task_calendar/tools.py) calls Google Tasks and is separate from reminder recovery. |
| A7 Evidence | Partial | [Verifier](../jarvis/verification/verifier.py) trusts a tool result when its verifier raises. [Truth Seals](../jarvis/verification/truth_seals.py) do not establish independent downstream evidence. |
| A8 Reasoning | Partial, runtime unverified | [Provider registry](../jarvis/router/ai_router.py) has OpenCode, Ollama Cloud, NVIDIA, Groq and Gemini. [Settings](../jarvis/config/settings.py) default to Ollama Cloud. The example mentions unregistered Ollama, OpenRouter and Grok. OpenCode here is a Zen HTTP adapter, not a verified separate runtime process. |
| A9 Budget and streaming | Partial | Provider cooldown exists. A shared budget covering model calls and retries and a free-only policy were not found. The streaming router can fall back after emitting output. |
| A10 Vision | Partial, simulated, runtime unverified | [Vision tools](../jarvis/vision/vision_tools.py) expose capture and analysis without bound permission. [Track and compare](../jarvis/server/routes/vision.py) return demo data. NVIDIA model availability and mobile/desktop capture were not exercised. |
| A11 Speech | Partial, runtime unverified | [STT](../jarvis/voice/stt.py) supports Groq, Azure and ElevenLabs. [TTS](../jarvis/voice/tts.py) supports Azure, Edge and ElevenLabs. A strict offline STT/TTS pair was not found. |
| A12 Shared deterministic lifecycle | Partial | Brain has direct plans for some phrases, alongside divergent REST, streaming and bridge paths. Restart-safe Telegram scheduling was not found. |
| A13 Grounded retrieval | Partial, simulated, runtime unverified | SQL/pgvector, [embeddings](../jarvis/memory/embeddings.py), MarkItDown and a separate [Graphify path](../jarvis/memory/graphify_registry.py) exist. The [vector](../jarvis/plugins/vector_memory/tools.py) and [graph](../jarvis/plugins/graph_query/tools.py) sample plugins return simulated observations. A scoped ingestion-to-citation contract was not found. |
| A14 CI | Partial | [CI](../.github/workflows/ci.yml) ignores lint failures and builds both apps. The Azure workflow could deploy on main pushes. |
| A15 Operations | Partial | Runtime profiles, redacted evidence, recovery and a single tested deployment matrix were missing as a complete set. |
| A16 Agents and tools | Implemented registry, runtime unverified | [Team registrations](../jarvis/team/__init__.py) list 22 agents. [Brain bootstrap](../jarvis/brain/jarvis_brain.py) adds system, mobile, web, social, Obsidian, vision, browser, desktop, team, n8n, market and optional graph tools, then plugins and approved learned tools. [Tool install](../jarvis/server/routes/tools.py) simulates success. |
| A17 UX and parity | Partial, runtime unverified | [Home](../jarvis/frontend/src/pages/Home.tsx) renders the orb and chat. [Workflows](../jarvis/frontend/src/pages/WorkflowsPage.tsx) surfaces in-memory workflow state. No common receipt state contract or hardware validation was found. |

OpenCode is the intended reasoning primary, with configured opt-in fallbacks. Deterministic requests bypass models. Screen capture and upload require explicit current-task authorization. Offline speech remains a supported target with no cloud fallback. Provider budgets must cover every outbound model call, and free-only mode must fail closed. Keep SQL/pgvector and Python 3.11+ unless tests justify a migration. JWT/Auth.js, ChromaDB, Python 3.13 and a 33+ agent roster were earlier proposals.

## Verified reminder flow

The Node bridge checks the Telegram sender. For `/remind` it forwards the authenticated service envelope with the sender, private chat ID and Telegram message ID. The API checks all three against the configured identity and scopes the idempotency key to the configured owner. This single action needs no separate confirmation because the owner directly requests a bounded plaintext reminder to their own private chat. The bridge credential has no access to owner APIs. [Telegram bridge](../jarvis/telegram-bridge/index.js) · [Reminder routes](../jarvis/server/routes/reminders.py)

The store keeps the supplied timestamp with its UTC offset and uses UTC for job timing. A fresh database connection reads the saved schedule before the API reports verification. The worker claims a due reminder in a SQLite write transaction. It makes one attempt after its claim. An expired claim becomes unknown, including when the worker dies before it can determine whether the send crossed the network. A lost reply and a readback error also become unknown. The worker retains a numeric downstream reference when it has one. In the production adapter, Telegram's reply is evidence of provider acceptance. Independent delivery verification is available in the fixture. These outcomes carry the reminder ID, argument digest, timestamps and attempt count. [Store and worker](../jarvis/automation/reminders.py)

Use `GET /api/reminders/{id}` for the structured receipt, or `/reminder <id>` in REST or streaming chat for the same outcome in text. A Telegram schedule acknowledgement confirms the saved schedule only. States are scheduled, running, verified, failed and unknown. Existing dashboard, voice, ordinary bridge chat and other workflows still use the legacy pipeline. [REST and streaming dispatch](../jarvis/server/routes/chat.py)

## Fake Telegram demo

Run the fixture from the repository root with the development dependencies installed.

```powershell
.\.venv\Scripts\python.exe -m pytest -p no:cacheprovider -q -s tests/test_reminders.py::test_demo_telegram_reminder_survives_restart
```

The test schedules `/remind 2030-01-01T09:00:00+05:30 Read the fixture receipt` through the FastAPI Telegram ingress with fake credentials. It reads the commit, resubmits the same message, exits the API lifespan and opens the database in two new processes. The workers compete for a claim at the scheduled time. The fake bridge records one send and supports an independent lookup. The test restarts the API and prints the resulting durable receipt. It also checks REST and WebSocket receipt parity with the actual brain disabled. Run the whole test file to exercise a rejected send, a lost reply, a readback error and an acceptance receipt without independent verification.

## Configuration, migration and rollback

| Profile | Versions and startup | Configuration and verification |
| --- | --- | --- |
| Fake reminder fixture | Python 3.11+ with `.[dev]`. Run pytest from the repository root. | Temporary SQLite databases and fake HTTP transport. Full application routing and reminder startup are exercised in-process. Runtime integrations are stubbed. |
| Local server | Python 3.11+ and Node 22 for the web build and bridges. Use `jarvis serve --host 127.0.0.1`. Vite development listens on localhost. | Legacy integrations remain configurable. Loopback mode trusts a local peer and loopback Host. Normal launchers disable forwarded-header processing. |
| Authenticated server behind a gateway | Set `JARVIS_REQUIRE_AUTH=true` on the backend, including a loopback bind behind a remote gateway. Set a deployment-managed `JARVIS_SECRET_KEY`. Terminate TLS at the gateway. | Configure exact `JARVIS_BROWSER_ORIGINS` when the UI runs on another origin. The backend trusts the socket peer. WebSocket tickets are one-use, owner- and route-bound, expire after 60 seconds and live in a single process. Use the same worker for issuance and the handshake. Browser sessions, OAuth ownership, individual device keys and hosted tool policy remain required before treating hosted mode as hardened. |
| Opt-in Telegram reminders | Same local backend with its Telegram bridge bound to `127.0.0.1` and a persistent local disk. | Set `JARVIS_TELEGRAM_REMINDERS=true`, the private `TELEGRAM_OWNER_ID`, a separate random `TELEGRAM_REMINDER_BRIDGE_TOKEN` of at least 32 characters, and `JARVIS_REMINDER_DB` if the default path is unsuitable. The existing Telegram bot token belongs in protected configuration. The live bridge adapter is runtime unverified. |

Public readiness is `GET /api/health`. Use authenticated `GET /api/health/details` for subsystem probes. Update the backend and frontend together because browser ticket issuance now requires an audience. Existing HTTP and native shared-key clients retain their credential format. Companion command replies must come from the selected connection, and a missing target no longer falls back to another device type.

CI runs the backend fixture tests and fails on lint errors in the milestone paths. Repository-wide lint remains advisory while the existing diagnostics are addressed. Production deployment is a separate, manually dispatched workflow.

The reminder startup migration creates schema version 1 in `data/reminders.sqlite3` by default. Use a dedicated path on a persistent local filesystem. The existing application database and OAuth records require no migration for this slice. Restrict the reminder file to the server account because it contains reminder text and Telegram identifiers.

For a backup, stop the Jarvis server and save the database file with restricted access, or use SQLite's online backup API. To roll back, disable `JARVIS_TELEGRAM_REMINDERS` and restart. Preserve the SQLite file for inspection or re-enabling. If reverting the code, restore the matching frontend bundle too. Before restoring an older database snapshot, reconcile pending and running jobs against downstream evidence. A snapshot can contain pending jobs that sent later, and resuming them without reconciliation can result in a duplicate.

## Next PR

1. Add owner browser sessions with CSRF protection and migrate away from browser-stored shared keys. Add individual device and bridge credentials, pairing, revocation, and scoped background dispatch. Bind OAuth linking to the initiating owner and migrate legacy tokens into encrypted storage.
2. Add durable per-action approvals and evidence to the executor and direct tool routes. Carry owner, channel, conversation and project through ordinary REST, stream, voice and both bridges. Migrate global memory access and surface authoritative approval and uncertainty states in the dashboard.
3. Add typed plans, dependency outcomes and receipts for more workflows. Keep unauthorized privileged actions disabled. Enforce the configured OpenCode-first profile, a budget covering selector/tool/retry/fallback calls, explicit vision execution, strict offline speech adapters and cited project-scoped retrieval.
4. Expand failing lint coverage past the milestone paths, run frontend behavior tests, exercise integrations with fixtures or controlled hardware, and verify backup and rollback in the supported hosted profile. Capture latency and cost only with a documented sample and environment.
