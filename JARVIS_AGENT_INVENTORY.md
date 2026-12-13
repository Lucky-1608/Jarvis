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
