"""
Jarvis OS — Multi-Agent Team Registry & 48-Logical-Role Capability Directory.

Maps all 48 logical responsibilities (Section 6) cleanly to registered
specialist reasoning agents and deterministic services, preventing duplicate
or bloated LLM processes while supporting dynamic capability discovery.
"""

from __future__ import annotations

from typing import Any

import structlog

from jarvis.team.sub_agent import AgentDefinition, SubAgent, make_agent_id

logger = structlog.get_logger(__name__)

# Complete 48-role mapping (logical responsibilities -> backing agent or deterministic service)
LOGICAL_ROLE_CATALOG: list[dict[str, str]] = [
    # Core intelligence (5)
    {"id": 1, "role": "Master Orchestrator", "category": "Core Intelligence", "kind": "runtime", "mapped_to": "MultiAgentOrchestrator"},
    {"id": 2, "role": "Planning Agent", "category": "Core Intelligence", "kind": "agent", "mapped_to": "Planner"},
    {"id": 3, "role": "Execution Agent", "category": "Core Intelligence", "kind": "deterministic_service", "mapped_to": "Executor"},
    {"id": 4, "role": "Reviewer Agent", "category": "Core Intelligence", "kind": "agent", "mapped_to": "Reviewer Agent"},
    {"id": 5, "role": "Verification Agent", "category": "Core Intelligence", "kind": "deterministic_service", "mapped_to": "Verifier"},
    # Tool intelligence (4)
    {"id": 6, "role": "Tool Router", "category": "Tool Intelligence", "kind": "deterministic_service", "mapped_to": "ToolSelector"},
    {"id": 7, "role": "API Integration Agent", "category": "Tool Intelligence", "kind": "agent", "mapped_to": "API Agent"},
    {"id": 8, "role": "MCP Integration Agent", "category": "Tool Intelligence", "kind": "deterministic_service", "mapped_to": "MCPManager"},
    {"id": 9, "role": "Recovery Agent", "category": "Tool Intelligence", "kind": "hybrid", "mapped_to": "Maintenance Agent"},
    # Research intelligence (5)
    {"id": 10, "role": "Web Research Agent", "category": "Research Intelligence", "kind": "agent", "mapped_to": "Research Agent"},
    {"id": 11, "role": "Document Research Agent", "category": "Research Intelligence", "kind": "hybrid", "mapped_to": "Knowledge Agent"},
    {"id": 12, "role": "Fact-Checking Agent", "category": "Research Intelligence", "kind": "agent", "mapped_to": "Reviewer Agent"},
    {"id": 13, "role": "Knowledge Graph Agent", "category": "Research Intelligence", "kind": "hybrid", "mapped_to": "Knowledge Agent"},
    {"id": 14, "role": "Report Writer Agent", "category": "Research Intelligence", "kind": "agent", "mapped_to": "Writing Agent"},
    # Software engineering (6)
    {"id": 15, "role": "Code Analysis Agent", "category": "Software Engineering", "kind": "agent", "mapped_to": "Coding Agent"},
    {"id": 16, "role": "Debugging Agent", "category": "Software Engineering", "kind": "agent", "mapped_to": "Backend Agent"},
    {"id": 17, "role": "Test Generation Agent", "category": "Software Engineering", "kind": "agent", "mapped_to": "Coding Agent"},
    {"id": 18, "role": "Code Reviewer Agent", "category": "Software Engineering", "kind": "agent", "mapped_to": "Reviewer Agent"},
    {"id": 19, "role": "DevOps Agent", "category": "Software Engineering", "kind": "agent", "mapped_to": "DevOps Agent"},
    {"id": 20, "role": "Security Analysis Agent", "category": "Software Engineering", "kind": "agent", "mapped_to": "Security Agent"},
    # Business automation (4)
    {"id": 21, "role": "Workflow Designer Agent", "category": "Business Automation", "kind": "agent", "mapped_to": "Architecture Agent"},
    {"id": 22, "role": "Business Process Agent", "category": "Business Automation", "kind": "deterministic_service", "mapped_to": "BusinessWorkflowEngine"},
    {"id": 23, "role": "Document Processing Agent", "category": "Business Automation", "kind": "deterministic_service", "mapped_to": "DocumentParserTool"},
    {"id": 24, "role": "Scheduling Agent", "category": "Business Automation", "kind": "deterministic_service", "mapped_to": "SchedulerService"},
    # Personal intelligence (5)
    {"id": 25, "role": "Memory Agent", "category": "Personal Intelligence", "kind": "deterministic_service", "mapped_to": "MemoryManager"},
    {"id": 26, "role": "Calendar Agent", "category": "Personal Intelligence", "kind": "agent", "mapped_to": "Productivity Agent"},
    {"id": 27, "role": "Productivity Agent", "category": "Personal Intelligence", "kind": "agent", "mapped_to": "Productivity Agent"},
    {"id": 28, "role": "Goal Management Agent", "category": "Personal Intelligence", "kind": "deterministic_service", "mapped_to": "PersonalAssistantService"},
    {"id": 29, "role": "Notification Agent", "category": "Personal Intelligence", "kind": "deterministic_service", "mapped_to": "NotificationRouter"},
    # Customer support & sales (6)
    {"id": 30, "role": "Customer Support Agent", "category": "Customer Support & Sales", "kind": "hybrid", "mapped_to": "CustomerSupportService"},
    {"id": 31, "role": "Product Knowledge Agent", "category": "Customer Support & Sales", "kind": "deterministic_service", "mapped_to": "CustomerSupportService"},
    {"id": 32, "role": "Order Management Agent", "category": "Customer Support & Sales", "kind": "deterministic_service", "mapped_to": "CustomerSupportService"},
    {"id": 33, "role": "Sales Agent", "category": "Customer Support & Sales", "kind": "hybrid", "mapped_to": "CustomerSupportService"},
    {"id": 34, "role": "Lead Qualification Agent", "category": "Customer Support & Sales", "kind": "hybrid", "mapped_to": "CustomerSupportService"},
    {"id": 35, "role": "Escalation Agent", "category": "Customer Support & Sales", "kind": "deterministic_service", "mapped_to": "CustomerSupportService"},
    # Data intelligence (5)
    {"id": 36, "role": "Data Processing Agent", "category": "Data Intelligence", "kind": "deterministic_service", "mapped_to": "AnalyticsEngine"},
    {"id": 37, "role": "SQL Agent", "category": "Data Intelligence", "kind": "hybrid", "mapped_to": "Database Agent"},
    {"id": 38, "role": "Statistical Analysis Agent", "category": "Data Intelligence", "kind": "hybrid", "mapped_to": "Analytics Agent"},
    {"id": 39, "role": "Visualization Agent", "category": "Data Intelligence", "kind": "deterministic_service", "mapped_to": "AnalyticsEngine"},
    {"id": 40, "role": "Anomaly Detection Agent", "category": "Data Intelligence", "kind": "deterministic_service", "mapped_to": "AnalyticsEngine"},
    # Safety & governance (4)
    {"id": 41, "role": "Risk Assessment Agent", "category": "Safety & Governance", "kind": "deterministic_service", "mapped_to": "PolicyEngine"},
    {"id": 42, "role": "Policy Enforcement Service", "category": "Safety & Governance", "kind": "deterministic_service", "mapped_to": "PolicyEngine"},
    {"id": 43, "role": "Approval Management Service", "category": "Safety & Governance", "kind": "deterministic_service", "mapped_to": "ApprovalService"},
    {"id": 44, "role": "Audit and Compliance Service", "category": "Safety & Governance", "kind": "deterministic_service", "mapped_to": "AuditService"},
    # Multimodal intelligence (4)
    {"id": 45, "role": "Voice Agent", "category": "Multimodal Intelligence", "kind": "hybrid", "mapped_to": "VoiceAssistant"},
    {"id": 46, "role": "Vision Agent", "category": "Multimodal Intelligence", "kind": "hybrid", "mapped_to": "VisionAnalyzer"},
    {"id": 47, "role": "Document Understanding Agent", "category": "Multimodal Intelligence", "kind": "hybrid", "mapped_to": "MultimodalPipeline"},
    {"id": 48, "role": "Context Fusion Agent", "category": "Multimodal Intelligence", "kind": "hybrid", "mapped_to": "MultimodalPipeline"},
]


class TeamRegistry:
    """Registry for specialized reasoning agents with capability discovery and 48-role mapping."""

    def __init__(self) -> None:
        self._agents: dict[str, type[SubAgent]] = {}
        self._by_id: dict[str, type[SubAgent]] = {}

    def register(self, agent_class: type[SubAgent]) -> None:
        if not hasattr(agent_class, "name"):
            logger.warning("team_registry.missing_name", agent_class=agent_class.__name__)
            return
        name = getattr(agent_class, "name")
        aid = make_agent_id(name)
        self._agents[name] = agent_class
        self._by_id[aid] = agent_class
        logger.info("team_registry.registered", agent=name, agent_id=aid)

    def get_agent(self, name_or_id: str) -> type[SubAgent] | None:
        if name_or_id in self._agents:
            return self._agents[name_or_id]
        if name_or_id in self._by_id:
            return self._by_id[name_or_id]
        lowered = name_or_id.strip().lower()
        for name, cls in self._agents.items():
            agent_id = make_agent_id(name)
            if name.lower() == lowered or agent_id == lowered or agent_id.removeprefix("spec_") == lowered:
                return cls
        return None

    def list_agents(self) -> list[str]:
        return list(self._agents.keys())

    def list_definitions(self) -> list[dict[str, Any]]:
        defs: list[dict[str, Any]] = []
        for cls in self._agents.values():
            inst = cls(router=None)
            d = inst.get_definition().to_dict()
            d["logical_roles"] = [
                r["role"] for r in LOGICAL_ROLE_CATALOG if r["mapped_to"] == cls.name
            ]
            defs.append(d)
        return defs

    def find_by_capability(self, capability: str) -> list[type[SubAgent]]:
        cap_l = capability.lower()
        matches: list[type[SubAgent]] = []
        for cls in self._agents.values():
            inst = cls(router=None)
            defn: AgentDefinition = inst.get_definition()
            if cap_l in [c.lower() for c in defn.capabilities] or cap_l in defn.name.lower() or cap_l in defn.description.lower():
                matches.append(cls)
        return matches

    def list_logical_roles(self) -> list[dict[str, Any]]:
        return list(LOGICAL_ROLE_CATALOG)


team_registry = TeamRegistry()
