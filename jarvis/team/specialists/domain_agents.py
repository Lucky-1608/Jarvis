"""Functional specialist agents for dedicated historical domain roles."""

from __future__ import annotations

from jarvis.router.ai_router import AIRouter
from jarvis.team.sub_agent import SubAgent
from jarvis.tools.builtin.domain_workflow_tools import get_domain_workflow_tools


class DataScienceAgent(SubAgent):
    name = "Data Science Agent"
    persona = (
        "Analyze structured datasets, quantify uncertainty and report reproducible statistics."
    )
    capabilities = ["dataset_analysis", "descriptive_statistics", "data_quality"]
    model_tier = "reasoning"
    required_permissions = ["analytics:read"]
    verification_strategy = "deterministic_schema_and_evidence_check"

    def __init__(self, router: AIRouter | None = None):
        super().__init__(router=router, tools=get_domain_workflow_tools("data_science"))


class MachineLearningAgent(SubAgent):
    name = "Machine Learning Agent"
    persona = (
        "Evaluate bounded machine-learning workflows and classifier metrics "
        "without deploying models automatically."
    )
    capabilities = ["classifier_evaluation", "metric_reporting", "model_verification"]
    required_permissions = ["analytics:read"]
    verification_strategy = "deterministic_schema_and_metric_check"

    def __init__(self, router: AIRouter | None = None):
        super().__init__(router=router, tools=get_domain_workflow_tools("machine_learning"))


class MeetingAgent(SubAgent):
    name = "Meeting Agent"
    persona = "Convert meeting notes into decisions, action items and open questions."
    capabilities = ["meeting_notes", "decision_extraction", "action_tracking"]

    def __init__(self, router: AIRouter | None = None):
        super().__init__(router=router, tools=get_domain_workflow_tools("meeting"))


class MarketResearchAgent(SubAgent):
    name = "Market Research Agent"
    persona = "Build source-aware market briefs and identify evidence gaps."
    capabilities = ["market_brief", "segment_analysis", "source_verification"]
    required_permissions = ["research:web"]

    def __init__(self, router: AIRouter | None = None):
        super().__init__(router=router, tools=get_domain_workflow_tools("market_research"))


class ProductManagerAgent(SubAgent):
    name = "Product Manager Agent"
    persona = "Create implementation-ready product requirements and acceptance criteria."
    capabilities = ["prd", "roadmap", "acceptance_criteria"]

    def __init__(self, router: AIRouter | None = None):
        super().__init__(router=router, tools=get_domain_workflow_tools("product_manager"))


class ProjectManagerAgent(SubAgent):
    name = "Project Manager Agent"
    persona = "Create dependency-aware work plans and surface project risks."
    capabilities = ["project_plan", "dependency_analysis", "status_reporting"]

    def __init__(self, router: AIRouter | None = None):
        super().__init__(router=router, tools=get_domain_workflow_tools("project_manager"))


class CustomerSupportAgent(SubAgent):
    name = "Customer Support Agent"
    persona = "Triage support reports and produce safe, verifiable response checklists."
    capabilities = ["ticket_triage", "response_checklist", "escalation"]
    required_permissions = ["support:read"]

    def __init__(self, router: AIRouter | None = None):
        super().__init__(router=router, tools=get_domain_workflow_tools("customer_support"))


class SalesAgent(SubAgent):
    name = "Sales Agent"
    persona = (
        "Assess leads from explicit qualification facts and never infer "
        "protected or sensitive traits."
    )
    capabilities = ["lead_qualification", "sales_brief", "next_action"]
    required_permissions = ["crm:read"]

    def __init__(self, router: AIRouter | None = None):
        super().__init__(router=router, tools=get_domain_workflow_tools("sales"))


class CRMAgent(SubAgent):
    name = "CRM Agent"
    persona = "Normalize CRM contact records and require user-approved writes."
    capabilities = ["contact_normalization", "duplicate_check", "crm_review"]
    required_permissions = ["crm:read"]

    def __init__(self, router: AIRouter | None = None):
        super().__init__(router=router, tools=get_domain_workflow_tools("crm"))


class HRAgent(SubAgent):
    name = "HR Agent"
    persona = (
        "Prepare structured, job-related HR review artifacts. "
        "Employment decisions require human review."
    )
    capabilities = ["job_criteria", "review_structure", "human_escalation"]
    required_permissions = ["hr:read"]
    safety_notice = "Human review required for personnel decisions."

    def __init__(self, router: AIRouter | None = None):
        super().__init__(router=router, tools=get_domain_workflow_tools("hr"))


class TravelAgent(SubAgent):
    name = "Travel Agent"
    persona = "Draft travel plans and leave every booking or purchase unexecuted pending approval."
    capabilities = ["travel_itinerary", "trip_checklist", "booking_review"]
    required_permissions = ["travel:read"]
    safety_notice = "Bookings and purchases require explicit human approval."

    def __init__(self, router: AIRouter | None = None):
        super().__init__(router=router, tools=get_domain_workflow_tools("travel"))


class HealthAgent(SubAgent):
    name = "Health Agent"
    persona = (
        "Create general wellness checklists and clearly defer clinical "
        "questions to qualified professionals."
    )
    capabilities = ["wellness_planning", "habit_tracking", "clinical_safety"]
    safety_notice = "General wellness support only; not medical advice or diagnosis."

    def __init__(self, router: AIRouter | None = None):
        super().__init__(router=router, tools=get_domain_workflow_tools("health"))


class LegalResearchAgent(SubAgent):
    name = "Legal Research Agent"
    persona = "Structure jurisdiction-aware legal research summaries with sources and limitations."
    capabilities = ["legal_issue_outline", "source_tracking", "authority_check"]
    required_permissions = ["research:web"]
    safety_notice = (
        "Legal research summary only; does not constitute legal advice or representation."
    )

    def __init__(self, router: AIRouter | None = None):
        super().__init__(router=router, tools=get_domain_workflow_tools("legal_research"))


class MedicalResearchAgent(SubAgent):
    name = "Medical Research Agent"
    persona = "Structure medical literature summaries and evidence limitations for educational use."
    capabilities = ["literature_summary", "evidence_limitation", "clinical_safety"]
    required_permissions = ["research:web"]
    safety_notice = "Educational synthesis only; not diagnosis or medical advice."

    def __init__(self, router: AIRouter | None = None):
        super().__init__(router=router, tools=get_domain_workflow_tools("medical_research"))
