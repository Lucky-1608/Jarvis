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
