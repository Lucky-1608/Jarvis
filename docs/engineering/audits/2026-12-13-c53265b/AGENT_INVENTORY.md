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
