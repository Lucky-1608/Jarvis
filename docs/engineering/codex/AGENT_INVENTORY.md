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
