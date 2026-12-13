"""Deterministic specialist-domain workflow tools.

These tools perform bounded, auditable transformations for regulated and
operational domains. They deliberately do not submit medical, legal,
financial, personnel, or customer decisions as autonomous actions.
"""

from __future__ import annotations

from typing import Any

from jarvis.tools.base import (
    RiskLevel,
    Tool,
    ToolCategory,
    ToolMetadata,
    ToolParameter,
    ToolResult,
)


class DomainWorkflowTool(Tool):
    """Schema-validated domain workflow with deterministic structured output."""

    tool_name = "domain_workflow"
    tool_description = "Run a bounded specialist workflow."
    category = ToolCategory.CUSTOM
    required_permissions: list[str] = []
    notice = ""

    @property
    def metadata(self) -> ToolMetadata:
        return ToolMetadata(
            name=self.tool_name,
            description=self.tool_description,
            category=self.category,
            parameters=[
                ToolParameter(
                    name="input",
                    type="object",
                    description="Validated structured payload for the domain workflow.",
                ),
            ],
            output_schema={
                "type": "object",
                "properties": {
                    "workflow": {"type": "string"},
                    "result": {"type": "object"},
                    "disclaimer": {"type": "string"},
                },
                "required": ["workflow", "result"],
            },
            risk_level=RiskLevel.LOW,
            required_permissions=list(self.required_permissions),
            timeout_s=10.0,
            side_effects="none",
            idempotent=True,
            verification_strategy="deterministic_schema_and_result_check",
        )

    async def execute(self, **params: Any) -> ToolResult:
        validated = self.metadata.validate_params(params)
        payload = validated["input"]
        try:
            result = self.run(payload)
        except (KeyError, TypeError, ValueError) as exc:
            return ToolResult(success=False, error=f"Invalid {self.tool_name} payload: {exc}")
        output: dict[str, Any] = {"workflow": self.tool_name, "result": result}
        if self.notice:
            output["disclaimer"] = self.notice
        return ToolResult(success=True, output=output, untrusted_data=False)

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError


class DataScienceTool(DomainWorkflowTool):
    tool_name = "analyze_dataset"
    tool_description = "Summarize numeric dataset values and validate a deterministic report."
    category = ToolCategory.ANALYTICS

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        values = payload["values"]
        if not isinstance(values, list) or not values:
            raise ValueError("'values' must be a non-empty array")
        numbers = [float(value) for value in values]
        count = len(numbers)
        mean = sum(numbers) / count
        ordered = sorted(numbers)
        median = (
            ordered[count // 2]
            if count % 2
            else (ordered[count // 2 - 1] + ordered[count // 2]) / 2
        )
        variance = sum((value - mean) ** 2 for value in numbers) / count
        return {
            "count": count,
            "minimum": min(numbers),
            "maximum": max(numbers),
            "mean": round(mean, 6),
            "median": round(median, 6),
            "population_stddev": round(variance**0.5, 6),
        }


class MachineLearningTool(DomainWorkflowTool):
    tool_name = "evaluate_classifier"
    tool_description = "Calculate deterministic binary classification metrics."
    category = ToolCategory.ANALYTICS

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        labels = payload["labels"]
        predictions = payload["predictions"]
        if not isinstance(labels, list) or not isinstance(predictions, list):
            raise ValueError("'labels' and 'predictions' must be arrays")
        if len(labels) != len(predictions) or not labels:
            raise ValueError("labels and predictions must be non-empty arrays of equal length")
        tp = fp = tn = fn = 0
        for label, prediction in zip(labels, predictions):
            label_flag = int(label) == 1
            prediction_flag = int(prediction) == 1
            tp += int(label_flag and prediction_flag)
            fp += int(not label_flag and prediction_flag)
            tn += int(not label_flag and not prediction_flag)
            fn += int(label_flag and not prediction_flag)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        return {
            "accuracy": round((tp + tn) / len(labels), 6),
            "precision": round(precision, 6),
            "recall": round(recall, 6),
            "f1": round(f1, 6),
            "confusion_matrix": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        }


class MeetingTool(DomainWorkflowTool):
    tool_name = "structure_meeting"
    tool_description = "Convert meeting notes into decisions, action items and open questions."

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        notes = str(payload["notes"]).strip()
        if len(notes) > 20_000:
            raise ValueError("'notes' exceeds 20,000 characters")
        lines = [line.strip("- \t") for line in notes.splitlines() if line.strip()]
        action_items = [
            line for line in lines if line.lower().startswith(("action:", "todo:", "follow up:"))
        ]
        decisions = [line for line in lines if line.lower().startswith("decision:")]
        questions = [line for line in lines if line.endswith("?")]
        return {
            "summary": notes[:500],
            "decisions": decisions,
            "action_items": action_items,
            "open_questions": questions,
        }


class MarketResearchTool(DomainWorkflowTool):
    tool_name = "build_market_brief"
    tool_description = "Create a structured market research brief from supplied evidence."
    category = ToolCategory.RESEARCH

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        topic = str(payload["topic"]).strip()
        evidence = payload.get("evidence", [])
        if not topic:
            raise ValueError("'topic' is required")
        if not isinstance(evidence, list):
            raise ValueError("'evidence' must be an array")
        return {
            "topic": topic,
            "segments": payload.get("segments", []),
            "evidence": evidence[:20],
            "verification_needed": ["source provenance", "sample size", "recency"],
        }


class ProductManagerTool(DomainWorkflowTool):
    tool_name = "draft_prd_outline"
    tool_description = "Create a requirements outline with goals, risks and acceptance criteria."

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        problem = str(payload["problem"]).strip()
        users = payload.get("users", [])
        if not problem:
            raise ValueError("'problem' is required")
        return {
            "problem": problem,
            "users": users,
            "goals": [],
            "non_goals": [],
            "requirements": [],
            "acceptance_criteria": [],
            "risks": [],
            "open_questions": [
                "What evidence validates this problem?",
                "What are the measurable success targets?",
            ],
        }


class ProjectManagerTool(DomainWorkflowTool):
    tool_name = "build_project_plan"
    tool_description = "Create a dependency-aware project work plan from structured tasks."

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        tasks = payload["tasks"]
        if not isinstance(tasks, list) or not tasks:
            raise ValueError("'tasks' must be a non-empty array")
        seen: set[str] = set()
        normalized: list[dict[str, Any]] = []
        for task in tasks:
            if not isinstance(task, dict) or not str(task.get("name", "")).strip():
                raise ValueError("Each task requires a non-empty 'name'")
            name = str(task["name"]).strip()
            if name in seen:
                raise ValueError(f"Duplicate task name: {name}")
            seen.add(name)
            normalized.append(
                {
                    "name": name,
                    "owner": task.get("owner", ""),
                    "depends_on": task.get("depends_on", []),
                }
            )
        missing = sorted(
            {dep for task in normalized for dep in task["depends_on"] if dep not in seen}
        )
        if missing:
            raise ValueError(f"Unknown dependencies: {missing}")
        return {
            "tasks": normalized,
            "critical_path": [task["name"] for task in normalized],
            "status": "draft",
        }


class CustomerSupportTool(DomainWorkflowTool):
    tool_name = "triage_support_ticket"
    tool_description = "Classify a support ticket and produce a safe response checklist."
    category = ToolCategory.SUPPORT

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        text = str(payload["text"]).strip()
        if not text:
            raise ValueError("'text' is required")
        lowered = text.lower()
        category = (
            "billing"
            if any(word in lowered for word in ("invoice", "charge", "refund"))
            else "technical"
        )
        urgent = any(word in lowered for word in ("urgent", "outage", "data loss", "security"))
        return {
            "category": category,
            "priority": "high" if urgent else "normal",
            "checklist": [
                "verify customer identity",
                "reproduce issue",
                "document steps",
                "offer escalation",
            ],
            "response": "Acknowledge the report and request only the minimum diagnostic details.",
        }


class SalesTool(DomainWorkflowTool):
    tool_name = "qualify_sales_lead"
    tool_description = "Score a lead only from explicit structured qualification facts."
    category = ToolCategory.BUSINESS

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        return {
            "budget": bool(payload.get("budget")),
            "authority": bool(payload.get("authority")),
            "need": bool(payload.get("need")),
            "timeline": str(payload.get("timeline", "")),
            "score": sum(bool(payload.get(key)) for key in ("budget", "authority", "need")),
        }


class CRMTool(DomainWorkflowTool):
    tool_name = "normalize_crm_contact"
    tool_description = "Validate and normalize a CRM contact record without external writes."
    category = ToolCategory.BUSINESS

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        name = str(payload["name"]).strip()
        email = str(payload.get("email", "")).strip()
        if not name:
            raise ValueError("'name' is required")
        if email and ("@" not in email or "." not in email.rsplit("@", 1)[-1]):
            raise ValueError("'email' is malformed")
        return {
            "name": name,
            "email": email,
            "company": str(payload.get("company", "")).strip(),
            "status": "unverified",
        }


class InventoryTool(DomainWorkflowTool):
    tool_name = "check_inventory"
    tool_description = "Calculate reorder needs from stock and reorder thresholds."
    category = ToolCategory.BUSINESS

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        quantity = int(payload["quantity"])
        reorder_level = int(payload["reorder_level"])
        if quantity < 0 or reorder_level < 0:
            raise ValueError("Stock quantities must be non-negative")
        return {
            "quantity": quantity,
            "reorder_needed": quantity <= reorder_level,
            "target_quantity": max(0, reorder_level * 2 - quantity),
        }


class HRTool(DomainWorkflowTool):
    tool_name = "prepare_hr_review"
    tool_description = "Create a structured, human-reviewed role assessment plan."
    category = ToolCategory.BUSINESS
    notice = "Use only job-related criteria. Human review is required for employment decisions."

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        role = str(payload["role"]).strip()
        criteria = payload.get("criteria", [])
        if not role or not isinstance(criteria, list):
            raise ValueError("'role' and a 'criteria' array are required")
        return {
            "role": role,
            "criteria": criteria,
            "decision": "pending_human_review",
            "protected_attributes_requested": False,
        }


class TravelTool(DomainWorkflowTool):
    tool_name = "draft_travel_itinerary"
    tool_description = "Draft a travel itinerary for human confirmation before booking."
    category = ToolCategory.BUSINESS
    notice = (
        "Draft only. Prices and availability require confirmation; purchases require "
        "explicit approval."
    )

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        destination = str(payload["destination"]).strip()
        dates = str(payload["dates"]).strip()
        if not destination or not dates:
            raise ValueError("'destination' and 'dates' are required")
        return {
            "destination": destination,
            "dates": dates,
            "booking_status": "not_booked",
            "sections": ["arrival", "activities", "departure"],
            "approval_required": True,
        }


class HealthTool(DomainWorkflowTool):
    tool_name = "build_wellness_plan"
    tool_description = "Build a general wellness planning checklist."
    notice = "General wellness information only; not medical advice or diagnosis."

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        goals = payload.get("goals", [])
        if not isinstance(goals, list):
            raise ValueError("'goals' must be an array")
        return {
            "goals": goals,
            "habits": [
                "regular sleep schedule",
                "hydration",
                "general physical activity",
                "clinician follow-up if symptomatic",
            ],
            "decision_status": "non_clinical",
        }


class LegalResearchTool(DomainWorkflowTool):
    tool_name = "outline_legal_research"
    tool_description = "Build a source-tracked legal research outline."
    category = ToolCategory.RESEARCH
    notice = "Legal research summary only; not legal advice or representation."

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        issue = str(payload["issue"]).strip()
        jurisdiction = str(payload.get("jurisdiction", "")).strip()
        sources = payload.get("sources", [])
        if not issue:
            raise ValueError("'issue' is required")
        if not isinstance(sources, list):
            raise ValueError("'sources' must be an array")
        return {
            "issue": issue,
            "jurisdiction": jurisdiction,
            "sources": sources,
            "sections": [
                "governing law",
                "controlling authority",
                "facts",
                "analysis",
                "limitations",
            ],
            "verification_required": True,
        }


class MedicalResearchTool(DomainWorkflowTool):
    tool_name = "outline_medical_research"
    tool_description = "Structure medical literature findings with evidence limitations."
    category = ToolCategory.RESEARCH
    notice = "Educational literature synthesis only; not diagnosis or medical advice."

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        topic = str(payload["topic"]).strip()
        sources = payload.get("sources", [])
        if not topic:
            raise ValueError("'topic' is required")
        if not isinstance(sources, list):
            raise ValueError("'sources' must be an array")
        return {
            "topic": topic,
            "sources": sources,
            "sections": ["study evidence", "confidence", "limitations", "knowledge gaps"],
            "clinical_action": "defer_to_qualified_professional",
        }


class DocumentationTool(DomainWorkflowTool):
    tool_name = "build_document_outline"
    tool_description = "Build a structured technical documentation outline."

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        subject = str(payload["subject"]).strip()
        if not subject:
            raise ValueError("'subject' is required")
        audience = str(payload.get("audience", "developer"))
        return {
            "subject": subject,
            "audience": audience,
            "sections": [
                "overview",
                "prerequisites",
                "configuration",
                "usage",
                "examples",
                "troubleshooting",
                "security",
            ],
            "format": "markdown",
        }


class WritingTool(DomainWorkflowTool):
    tool_name = "review_writing"
    tool_description = "Check a draft for length, required tone and basic structure."

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        text = str(payload["text"]).strip()
        if not text:
            raise ValueError("'text' is required")
        words = text.split()
        return {
            "word_count": len(words),
            "sentence_count": max(1, text.count(".") + text.count("!") + text.count("?")),
            "tone": str(payload.get("tone", "professional")),
            "review_checks": ["clarity", "grammar", "audience fit", "call to action"],
        }


class LearningTool(DomainWorkflowTool):
    tool_name = "build_learning_plan"
    tool_description = "Build a bounded learning plan with milestones."

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        goal = str(payload["goal"]).strip()
        if not goal:
            raise ValueError("'goal' is required")
        return {
            "goal": goal,
            "milestones": [
                {"title": "Foundations"},
                {"title": "Guided practice"},
                {"title": "Independent project"},
                {"title": "Review"},
            ],
            "retention": ["active recall", "spaced review", "explanation"],
        }


class KnowledgeTool(DomainWorkflowTool):
    tool_name = "extract_knowledge_cards"
    tool_description = "Extract concise knowledge cards from supplied evidence."

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        facts = payload["facts"]
        if not isinstance(facts, list) or not facts:
            raise ValueError("'facts' must be a non-empty array")
        cards = [
            {"claim": str(fact).strip(), "source": "", "confidence": "unverified"}
            for fact in facts[:50]
            if str(fact).strip()
        ]
        return {"cards": cards, "verification_required": True}


class ProductivityTool(DomainWorkflowTool):
    tool_name = "prioritize_tasks"
    tool_description = "Prioritize tasks with impact and urgency scores."

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        tasks = payload["tasks"]
        if not isinstance(tasks, list):
            raise ValueError("'tasks' must be an array")
        ranked = sorted(
            [
                {
                    "name": str(task["name"]),
                    "impact": int(task.get("impact", 1)),
                    "urgency": int(task.get("urgency", 1)),
                }
                for task in tasks
                if isinstance(task, dict) and str(task.get("name", "")).strip()
            ],
            key=lambda item: (item["impact"] + item["urgency"], item["urgency"]),
            reverse=True,
        )
        return {"ranked": ranked}


DOMAIN_WORKFLOW_TOOLS: dict[str, type[DomainWorkflowTool]] = {
    "data_science": DataScienceTool,
    "machine_learning": MachineLearningTool,
    "meeting": MeetingTool,
    "market_research": MarketResearchTool,
    "product_manager": ProductManagerTool,
    "project_manager": ProjectManagerTool,
    "customer_support": CustomerSupportTool,
    "sales": SalesTool,
    "crm": CRMTool,
    "inventory": InventoryTool,
    "hr": HRTool,
    "travel": TravelTool,
    "health": HealthTool,
    "legal_research": LegalResearchTool,
    "medical_research": MedicalResearchTool,
    "documentation": DocumentationTool,
    "writing": WritingTool,
    "learning": LearningTool,
    "knowledge": KnowledgeTool,
    "productivity": ProductivityTool,
}


def get_domain_workflow_tools(*names: str) -> list[DomainWorkflowTool]:
    """Instantiate exactly the requested domain tools, preserving registry uniqueness."""
    if not names:
        names = tuple(DOMAIN_WORKFLOW_TOOLS)
    unknown = [name for name in names if name not in DOMAIN_WORKFLOW_TOOLS]
    if unknown:
        raise KeyError(f"Unknown domain workflow tools: {unknown}")
    return [DOMAIN_WORKFLOW_TOOLS[name]() for name in names]
