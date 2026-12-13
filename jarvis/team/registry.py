"""
Jarvis OS — Multi-Agent Team Registry & 56-Role Capability Directory.

Maps all 56 historical target roles (A01–A56) plus the Desktop Agent cleanly to
registered reasoning agents, specialist agents, deterministic services, tool
collections, workflows, and external connectors without creating bloated or
duplicate LLM processes.
"""

from __future__ import annotations

from typing import Any

import structlog

from jarvis.team.sub_agent import AgentDefinition, SubAgent, make_agent_id

logger = structlog.get_logger(__name__)

# Complete 56-role historical target mapping (A01–A56) + Desktop Agent
# Classification kinds:
# reasoning_agent | specialist_agent | deterministic_service | tool_collection | workflow |
# external_connector
LOGICAL_ROLE_CATALOG: list[dict[str, Any]] = [
    # Master intelligence (1)
    {
        "id": 1,
        "code": "A01",
        "role": "Jarvis Orchestrator",
        "category": "Master Intelligence",
        "kind": "reasoning_agent",
        "mapped_to": "JarvisBrain",
        "safety_notice": "",
    },
    # Core system agents (12: A02-A13)
    {
        "id": 2,
        "code": "A02",
        "role": "Planner Agent",
        "category": "Core System",
        "kind": "reasoning_agent",
        "mapped_to": "Planner",
        "safety_notice": "",
    },
    {
        "id": 3,
        "code": "A03",
        "role": "Memory Agent",
        "category": "Core System",
        "kind": "deterministic_service",
        "mapped_to": "MemoryManager",
        "safety_notice": "",
    },
    {
        "id": 4,
        "code": "A04",
        "role": "Research Agent",
        "category": "Core System",
        "kind": "specialist_agent",
        "mapped_to": "Research Agent",
        "safety_notice": "",
    },
    {
        "id": 5,
        "code": "A05",
        "role": "Coding Agent",
        "category": "Core System",
        "kind": "specialist_agent",
        "mapped_to": "Coding Agent",
        "safety_notice": "",
    },
    {
        "id": 6,
        "code": "A06",
        "role": "Architecture Agent",
        "category": "Core System",
        "kind": "specialist_agent",
        "mapped_to": "Architecture Agent",
        "safety_notice": "",
    },
    {
        "id": 7,
        "code": "A07",
        "role": "Testing Agent",
        "category": "Core System",
        "kind": "specialist_agent",
        "mapped_to": "Coding Agent",
        "safety_notice": "",
    },
    {
        "id": 8,
        "code": "A08",
        "role": "DevOps Agent",
        "category": "Core System",
        "kind": "specialist_agent",
        "mapped_to": "DevOps Agent",
        "safety_notice": "",
    },
    {
        "id": 9,
        "code": "A09",
        "role": "Vision Agent",
        "category": "Core System",
        "kind": "deterministic_service",
        "mapped_to": "VisionAnalyzer",
        "safety_notice": "Screen/webcam capture requires explicit authorization.",
    },
    {
        "id": 10,
        "code": "A10",
        "role": "Voice Agent",
        "category": "Core System",
        "kind": "deterministic_service",
        "mapped_to": "VoiceAssistant",
        "safety_notice": "Disclose when cloud STT/TTS is used instead of offline engines.",
    },
    {
        "id": 11,
        "code": "A11",
        "role": "Automation Agent",
        "category": "Core System",
        "kind": "workflow",
        "mapped_to": "BusinessWorkflowEngine",
        "safety_notice": "",
    },
    {
        "id": 12,
        "code": "A12",
        "role": "File Agent",
        "category": "Core System",
        "kind": "tool_collection",
        "mapped_to": "FileManagerTools",
        "safety_notice": "Enforces workspace jail and path traversal checks.",
    },
    {
        "id": 13,
        "code": "A13",
        "role": "Security Agent",
        "category": "Core System",
        "kind": "specialist_agent",
        "mapped_to": "Security Agent",
        "safety_notice": "",
    },
    # Specialized agents (20: A14-A33)
    {
        "id": 14,
        "code": "A14",
        "role": "UI/UX Agent",
        "category": "Specialized",
        "kind": "specialist_agent",
        "mapped_to": "UI/UX Agent",
        "safety_notice": "",
    },
    {
        "id": 15,
        "code": "A15",
        "role": "Frontend Agent",
        "category": "Specialized",
        "kind": "specialist_agent",
        "mapped_to": "Frontend Agent",
        "safety_notice": "",
    },
    {
        "id": 16,
        "code": "A16",
        "role": "Backend Agent",
        "category": "Specialized",
        "kind": "specialist_agent",
        "mapped_to": "Backend Agent",
        "safety_notice": "",
    },
    {
        "id": 17,
        "code": "A17",
        "role": "Database Agent",
        "category": "Specialized",
        "kind": "specialist_agent",
        "mapped_to": "Database Agent",
        "safety_notice": "",
    },
    {
        "id": 18,
        "code": "A18",
        "role": "API Agent",
        "category": "Specialized",
        "kind": "specialist_agent",
        "mapped_to": "API Agent",
        "safety_notice": "",
    },
    {
        "id": 19,
        "code": "A19",
        "role": "AI Engineering Agent",
        "category": "Specialized",
        "kind": "specialist_agent",
        "mapped_to": "Distillation Agent",
        "safety_notice": "",
    },
    {
        "id": 20,
        "code": "A20",
        "role": "Analytics Agent",
        "category": "Specialized",
        "kind": "specialist_agent",
        "mapped_to": "Analytics Agent",
        "safety_notice": "",
    },
    {
        "id": 21,
        "code": "A21",
        "role": "Documentation Agent",
        "category": "Specialized",
        "kind": "specialist_agent",
        "mapped_to": "Documentation Agent",
        "safety_notice": "",
    },
    {
        "id": 22,
        "code": "A22",
        "role": "Writing Agent",
        "category": "Specialized",
        "kind": "specialist_agent",
        "mapped_to": "Writing Agent",
        "safety_notice": "",
    },
    {
        "id": 23,
        "code": "A23",
        "role": "Multimedia Agent",
        "category": "Specialized",
        "kind": "specialist_agent",
        "mapped_to": "Multimedia Agent",
        "safety_notice": "",
    },
    {
        "id": 24,
        "code": "A24",
        "role": "Productivity Agent",
        "category": "Specialized",
        "kind": "specialist_agent",
        "mapped_to": "Productivity Agent",
        "safety_notice": "",
    },
    {
        "id": 25,
        "code": "A25",
        "role": "Finance Agent",
        "category": "Specialized",
        "kind": "specialist_agent",
        "mapped_to": "Finance Agent",
        "safety_notice": (
            "Informational financial analysis only; not licensed financial or tax advice."
        ),
    },
    {
        "id": 26,
        "code": "A26",
        "role": "Browser Agent",
        "category": "Specialized",
        "kind": "specialist_agent",
        "mapped_to": "Browser Agent",
        "safety_notice": "",
    },
    {
        "id": 27,
        "code": "A27",
        "role": "Communication Agent",
        "category": "Specialized",
        "kind": "external_connector",
        "mapped_to": "NotificationRouter",
        "safety_notice": (
            "External messaging actions require human approval unless explicitly configured."
        ),
    },
    {
        "id": 28,
        "code": "A28",
        "role": "Inventory Agent",
        "category": "Specialized",
        "kind": "specialist_agent",
        "mapped_to": "Inventory Agent",
        "safety_notice": "",
    },
    {
        "id": 29,
        "code": "A29",
        "role": "Health Agent",
        "category": "Specialized",
        "kind": "specialist_agent",
        "mapped_to": "Health Agent",
        "safety_notice": "Habit and wellness tracking only; not medical advice.",
    },
    {
        "id": 30,
        "code": "A30",
        "role": "Learning Agent",
        "category": "Specialized",
        "kind": "specialist_agent",
        "mapped_to": "Learning Agent",
        "safety_notice": "",
    },
    {
        "id": 31,
        "code": "A31",
        "role": "Knowledge Agent",
        "category": "Specialized",
        "kind": "specialist_agent",
        "mapped_to": "Knowledge Agent",
        "safety_notice": "",
    },
    {
        "id": 32,
        "code": "A32",
        "role": "Plugin Agent",
        "category": "Specialized",
        "kind": "specialist_agent",
        "mapped_to": "Plugin Agent",
        "safety_notice": "",
    },
    {
        "id": 33,
        "code": "A33",
        "role": "Maintenance Agent",
        "category": "Specialized",
        "kind": "specialist_agent",
        "mapped_to": "Maintenance Agent",
        "safety_notice": "",
    },
    # Advanced agents (23: A34-A56)
    {
        "id": 34,
        "code": "A34",
        "role": "Reviewer Agent",
        "category": "Advanced",
        "kind": "reasoning_agent",
        "mapped_to": "Reviewer Agent",
        "safety_notice": "",
    },
    {
        "id": 35,
        "code": "A35",
        "role": "Verification Agent",
        "category": "Advanced",
        "kind": "deterministic_service",
        "mapped_to": "Verifier",
        "safety_notice": "",
    },
    {
        "id": 36,
        "code": "A36",
        "role": "Cybersecurity Agent",
        "category": "Advanced",
        "kind": "specialist_agent",
        "mapped_to": "Security Agent",
        "safety_notice": (
            "Defensive security assessment only; unauthorized exploitation is prohibited."
        ),
    },
    {
        "id": 37,
        "code": "A37",
        "role": "Data Science Agent",
        "category": "Advanced",
        "kind": "specialist_agent",
        "mapped_to": "Data Science Agent",
        "safety_notice": "",
    },
    {
        "id": 38,
        "code": "A38",
        "role": "Machine Learning Agent",
        "category": "Advanced",
        "kind": "specialist_agent",
        "mapped_to": "Machine Learning Agent",
        "safety_notice": "",
    },
    {
        "id": 39,
        "code": "A39",
        "role": "Product Manager Agent",
        "category": "Advanced",
        "kind": "specialist_agent",
        "mapped_to": "Product Manager Agent",
        "safety_notice": "",
    },
    {
        "id": 40,
        "code": "A40",
        "role": "Project Manager Agent",
        "category": "Advanced",
        "kind": "specialist_agent",
        "mapped_to": "Project Manager Agent",
        "safety_notice": "",
    },
    {
        "id": 41,
        "code": "A41",
        "role": "Meeting Agent",
        "category": "Advanced",
        "kind": "specialist_agent",
        "mapped_to": "Meeting Agent",
        "safety_notice": "",
    },
    {
        "id": 42,
        "code": "A42",
        "role": "Goal Management Agent",
        "category": "Advanced",
        "kind": "deterministic_service",
        "mapped_to": "PersonalAssistantService",
        "safety_notice": "",
    },
    {
        "id": 43,
        "code": "A43",
        "role": "Predictive Agent",
        "category": "Advanced",
        "kind": "deterministic_service",
        "mapped_to": "AnalyticsEngine",
        "safety_notice": "",
    },
    {
        "id": 44,
        "code": "A44",
        "role": "Simulation Agent",
        "category": "Advanced",
        "kind": "workflow",
        "mapped_to": "MultiAgentOrchestrator",
        "safety_notice": "",
    },
    {
        "id": 45,
        "code": "A45",
        "role": "IoT Agent",
        "category": "Advanced",
        "kind": "external_connector",
        "mapped_to": "HomeAssistantConnector",
        "safety_notice": "",
    },
    {
        "id": 46,
        "code": "A46",
        "role": "Customer Support Agent",
        "category": "Advanced",
        "kind": "specialist_agent",
        "mapped_to": "Customer Support Agent",
        "safety_notice": "",
    },
    {
        "id": 47,
        "code": "A47",
        "role": "Sales Agent",
        "category": "Advanced",
        "kind": "specialist_agent",
        "mapped_to": "Sales Agent",
        "safety_notice": "",
    },
    {
        "id": 48,
        "code": "A48",
        "role": "CRM Agent",
        "category": "Advanced",
        "kind": "specialist_agent",
        "mapped_to": "CRM Agent",
        "safety_notice": "",
    },
    {
        "id": 49,
        "code": "A49",
        "role": "HR Agent",
        "category": "Advanced",
        "kind": "specialist_agent",
        "mapped_to": "HR Agent",
        "safety_notice": "Human review required for personnel decisions.",
    },
    {
        "id": 50,
        "code": "A50",
        "role": "Legal Research Agent",
        "category": "Advanced",
        "kind": "specialist_agent",
        "mapped_to": "Legal Research Agent",
        "safety_notice": (
            "Legal research summary only; does not constitute legal advice or representation."
        ),
    },
    {
        "id": 51,
        "code": "A51",
        "role": "Medical Research Agent",
        "category": "Advanced",
        "kind": "specialist_agent",
        "mapped_to": "Medical Research Agent",
        "safety_notice": (
            "Educational medical literature synthesis only; not clinical diagnosis or "
            "medical advice."
        ),
    },
    {
        "id": 52,
        "code": "A52",
        "role": "Travel Agent",
        "category": "Advanced",
        "kind": "specialist_agent",
        "mapped_to": "Travel Agent",
        "safety_notice": "Bookings and purchases require explicit human approval.",
    },
    {
        "id": 53,
        "code": "A53",
        "role": "Robotics Agent",
        "category": "Advanced",
        "kind": "external_connector",
        "mapped_to": "CompanionManager",
        "safety_notice": (
            "Physical actuation requires hardware safety interlocks and explicit approval."
        ),
    },
    {
        "id": 54,
        "code": "A54",
        "role": "Market Research Agent",
        "category": "Advanced",
        "kind": "specialist_agent",
        "mapped_to": "Market Research Agent",
        "safety_notice": "",
    },
    {
        "id": 55,
        "code": "A55",
        "role": "Experience Agent",
        "category": "Advanced",
        "kind": "deterministic_service",
        "mapped_to": "ExperienceEngine",
        "safety_notice": "",
    },
    {
        "id": 56,
        "code": "A56",
        "role": "Self-Evaluation Agent",
        "category": "Advanced",
        "kind": "deterministic_service",
        "mapped_to": "SelfEvaluationEngine",
        "safety_notice": (
            "Self-improvement proposals require tests and human review before code application."
        ),
    },
    # Native desktop capability (57)
    {
        "id": 57,
        "code": "DESKTOP",
        "role": "Desktop Agent",
        "category": "Desktop Execution",
        "kind": "specialist_agent",
        "mapped_to": "Desktop Agent",
        "safety_notice": (
            "Policy-gated Win32 interaction; respects UIPI, focus protection, and password "
            "field blocking."
        ),
    },
]


class TeamRegistry:
    """Registry for specialized reasoning agents with capability discovery and 56-role mapping."""

    def __init__(self) -> None:
        self._agents: dict[str, type[SubAgent]] = {}
        self._by_id: dict[str, type[SubAgent]] = {}

    def register(self, agent_class: type[SubAgent]) -> None:
        if not isinstance(agent_class, type) or not issubclass(agent_class, SubAgent):
            raise TypeError("Expected a SubAgent class")
        definition = agent_class(router=None).get_definition()
        name = definition.name
        aid = definition.agent_id
        if (
            name != agent_class.name
            or name != name.strip()
            or not name
            or aid != make_agent_id(name)
            or aid == "spec_"
            or len(aid) > 80
            or not definition.responsibility.strip()
            or not definition.model_tier.strip()
            or not definition.capabilities
            or not all(c.strip() for c in definition.capabilities)
            or not 0 < definition.timeout_s <= 3600
            or not 0 < definition.token_budget <= 1_000_000
            or not 0 < definition.max_iterations <= 32
            or definition.memory_scope not in {"user", "project", "org", "session", "none"}
            or not definition.verification_strategy
            or not definition.supports_cancellation
            or len(set(definition.allowed_tools)) != len(definition.allowed_tools)
        ):
            raise ValueError(f"Invalid agent definition for {name!r}")
        for schema, fields in (
            (definition.input_schema, {"task"}),
            (definition.output_schema, {"status", "content"}),
        ):
            if (
                schema.get("type") != "object"
                or not fields.issubset(schema.get("required", []))
                or any(
                    schema.get("properties", {}).get(k, {}).get("type") != "string" for k in fields
                )
            ):
                raise ValueError(f"Invalid agent schema for {name}")
        if aid in self._by_id and self._by_id[aid] is not agent_class:
            raise ValueError(f"Agent identifier collision for {aid}")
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
            if (
                name.lower() == lowered
                or agent_id == lowered
                or agent_id.removeprefix("spec_") == lowered
            ):
                return cls
        # Check logical role catalog mapping
        role_entry = self.resolve_role(name_or_id)
        if role_entry and role_entry["mapped_to"] in self._agents:
            return self._agents[role_entry["mapped_to"]]
        return None

    def resolve_role(self, role_ref: str) -> dict[str, Any] | None:
        ref = (role_ref or "").strip().lower()
        for entry in LOGICAL_ROLE_CATALOG:
            if (
                entry["code"].lower() == ref
                or entry["role"].lower() == ref
                or str(entry["id"]) == ref
            ):
                return dict(entry)
        return None

    def list_agents(self) -> list[str]:
        return list(self._agents.keys())

    def list_definitions(self) -> list[dict[str, Any]]:
        defs: list[dict[str, Any]] = []
        for cls in self._agents.values():
            inst = cls(router=None)
            defn = inst.get_definition()
            d = defn.to_dict()
            d["contract_version"] = "1.0"
            d["history_url"] = f"/api/agents/{defn.agent_id}/history"
            matched_roles = [r for r in LOGICAL_ROLE_CATALOG if r["mapped_to"] == cls.name]
            d["logical_roles"] = [f"{r['code']}: {r['role']}" for r in matched_roles]
            d["role_codes"] = [r["code"] for r in matched_roles]
            notices = [r["safety_notice"] for r in matched_roles if r.get("safety_notice")]
            if notices and not d.get("safety_notice"):
                d["safety_notice"] = " | ".join(notices)
            defs.append(d)
        return defs

    def find_by_capability(self, capability: str) -> list[type[SubAgent]]:
        cap_l = capability.strip().lower()
        if not cap_l:
            return []
        matches: list[type[SubAgent]] = []
        for cls in self._agents.values():
            inst = cls(router=None)
            defn: AgentDefinition = inst.get_definition()
            if (
                cap_l in [c.lower() for c in defn.capabilities]
                or cap_l in defn.name.lower()
                or cap_l in defn.description.lower()
            ):
                matches.append(cls)
        return matches

    def list_logical_roles(self) -> list[dict[str, Any]]:
        return [dict(r) for r in LOGICAL_ROLE_CATALOG]


team_registry = TeamRegistry()
