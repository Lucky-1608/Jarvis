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
