"""
Jarvis OS — Production Relational & Vector Database Models.

Covers identity/tenancy, devices, sessions, agents, conversations, scoped memory,
autonomous plans/steps, handoffs, tool calls, durable approvals, verification receipts,
business workflows, scheduled jobs, notifications, research, customer support/sales,
analytics artifacts, audit logs, and provider usage metrics.
"""

from __future__ import annotations

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from jarvis.database.core import Base

try:
    from pgvector.sqlalchemy import Vector as _PgVector
except ImportError:  # pragma: no cover - optional fallback when pgvector absent
    _PgVector = None


def _embedding_column():
    if _PgVector is not None:
        return Column(_PgVector(384), nullable=True)
    return Column(JSON, nullable=True)


# ---------------------------------------------------------------------------
# Identity, Organizations, RBAC, Sessions & Devices
# ---------------------------------------------------------------------------
class Organization(Base):
    __tablename__ = "organizations"

    id = Column(Integer, primary_key=True, index=True)
    slug = Column(String(80), unique=True, index=True, nullable=False)
    name = Column(String(120), nullable=False)
    settings = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    users = relationship("User", back_populates="organization")
    projects = relationship("Project", back_populates="organization")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(80), unique=True, index=True, nullable=False)
    email = Column(String(160), unique=True, index=True, nullable=True)
    password_hash = Column(String(256), nullable=True)
    role = Column(
        String(32), default="user", nullable=False
    )  # admin|manager|employee|user|customer|demo|viewer
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    is_active = Column(Boolean, default=True, nullable=False)
    memory_retention_enabled = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    organization = relationship("Organization", back_populates="users")
    projects = relationship("Project", back_populates="owner")
    api_keys = relationship("APIKey", back_populates="user")
    oauth_accounts = relationship("OAuthAccount", back_populates="user")
    devices = relationship("Device", back_populates="user")
    sessions = relationship("UserSession", back_populates="user")


class Project(Base):
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), index=True, nullable=False)
    description = Column(Text, default="")
    owner_id = Column(Integer, ForeignKey("users.id"), index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    settings = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    owner = relationship("User", back_populates="projects")
    organization = relationship("Organization", back_populates="projects")


class Device(Base):
    __tablename__ = "devices"

    id = Column(Integer, primary_key=True, index=True)
    device_id = Column(String(80), unique=True, index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    name = Column(String(120), nullable=False)
    device_type = Column(String(32), nullable=False)  # pc | mobile | web | bridge
    token_hash = Column(String(128), nullable=False)
    scopes = Column(JSON, default=list)
    is_revoked = Column(Boolean, default=False, nullable=False)
    last_seen_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="devices")


class UserSession(Base):
    __tablename__ = "sessions"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(80), unique=True, index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    refresh_token_hash = Column(String(128), nullable=False, index=True)
    user_agent = Column(String(255), default="")
    ip_address = Column(String(64), default="")
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="sessions")


class APIKey(Base):
    __tablename__ = "api_keys"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True)
    encrypted_key = Column(String, nullable=False)
    provider = Column(String(50), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="api_keys")


class OAuthAccount(Base):
    __tablename__ = "oauth_accounts"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "provider", "account_id", name="uq_oauth_user_provider_account"
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    provider = Column(String(50), nullable=False)
    account_id = Column(String(120), nullable=False)
    access_token = Column(Text, nullable=False)
    refresh_token = Column(Text, nullable=True)
    token_expires_at = Column(DateTime(timezone=True), nullable=True)
    label = Column(String(50), nullable=True)
    scopes = Column(Text, nullable=True)
    metadata_ = Column("metadata", JSON, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="oauth_accounts")


# ---------------------------------------------------------------------------
# Agents, Conversations & Scoped Memory
# ---------------------------------------------------------------------------
class AgentDefinitionRecord(Base):
    __tablename__ = "agent_definitions"

    id = Column(String(80), primary_key=True)
    name = Column(String(120), unique=True, nullable=False, index=True)
    description = Column(Text, default="")
    responsibility = Column(Text, default="")
    role_category = Column(String(64), default="specialist", index=True)
    logical_roles = Column(JSON, default=list)
    capabilities = Column(JSON, default=list)
    allowed_tools = Column(JSON, default=list)
    required_permissions = Column(JSON, default=list)
    model_tier = Column(String(32), default="reasoning")
    timeout_s = Column(Integer, default=60)
    token_budget = Column(Integer, default=4096)
    max_iterations = Column(Integer, default=5)
    memory_scope = Column(String(32), default="user")
    enabled = Column(Boolean, default=True, nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    project_id = Column(String(80), nullable=True, index=True)
    channel = Column(String(32), default="web", nullable=False)
    title = Column(String(200), default="New Conversation")
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    messages = relationship(
        "ConversationMessage", back_populates="conversation", cascade="all, delete-orphan"
    )


class ConversationMessage(Base):
    __tablename__ = "conversation_messages"

    id = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(String(64), ForeignKey("conversations.id"), nullable=False, index=True)
    role = Column(String(32), nullable=False)
    content = Column(Text, nullable=False)
    metadata_ = Column("metadata", JSON, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)

    conversation = relationship("Conversation", back_populates="messages")


class MemoryNode(Base):
    __tablename__ = "memory_nodes"
    __table_args__ = (Index("ix_memory_scope", "organization_id", "user_id", "category"),)

    id = Column(String(64), primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    project_id = Column(String(80), nullable=True, index=True)
    content = Column(Text, nullable=False)
    memory_type = Column(String(50), index=True, nullable=False)
    category = Column(String(50), default="semantic", index=True)
    source_trust = Column(String(32), default="trusted_user", nullable=False)
    content_hash = Column(String(64), nullable=True, index=True)
    metadata_ = Column("metadata", JSON, default=dict)
    timestamp = Column(Float, nullable=False, index=True)
    importance = Column(Float, default=0.5)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    embedding = _embedding_column()


# ---------------------------------------------------------------------------
# Goals, Autonomous Execution Plans, Handoffs & Tool Calls
# ---------------------------------------------------------------------------
class Goal(Base):
    __tablename__ = "goals"

    id = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    project_id = Column(String(80), nullable=True, index=True)
    title = Column(String(240), nullable=False)
    description = Column(Text, default="")
    status = Column(
        String(32), default="active", index=True
    )  # active|in_progress|completed|paused|cancelled
    priority = Column(String(16), default="medium")
    progress_pct = Column(Float, default=0.0)
    due_at = Column(DateTime(timezone=True), nullable=True, index=True)
    metadata_ = Column("metadata", JSON, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class ExecutionPlanRecord(Base):
    __tablename__ = "plans"

    id = Column(String(64), primary_key=True)
    goal_id = Column(String(64), ForeignKey("goals.id"), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    correlation_id = Column(String(64), nullable=True, index=True)
    goal_text = Column(Text, nullable=False)
    reasoning = Column(Text, default="")
    status = Column(
        String(32), default="pending", index=True
    )  # pending|running|awaiting_approval|completed|failed|cancelled
    requires_confirmation = Column(Boolean, default=False, nullable=False)
    summary = Column(Text, default="")
    version = Column(Integer, default=1, nullable=False)
    metadata_ = Column("metadata", JSON, default=dict)
    lease_token = Column(String(40), nullable=True)
    lease_until = Column(DateTime(timezone=True), nullable=True)
    cancelled_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    steps = relationship("ExecutionStepRecord", back_populates="plan", cascade="all, delete-orphan")


class ExecutionStepRecord(Base):
    __tablename__ = "plan_steps"

    id = Column(String(80), primary_key=True)
    plan_id = Column(String(64), ForeignKey("plans.id"), nullable=False, index=True)
    step_order = Column(Integer, nullable=False)
    description = Column(Text, nullable=False)
    agent_id = Column(String(80), default="master_orchestrator")
    tool_name = Column(String(120), nullable=True)
    tool_params = Column(JSON, default=dict)
    dependencies = Column(JSON, default=list)
    expected_output = Column(Text, default="")
    risk_level = Column(String(16), default="low")  # low|medium|high|prohibited
    status = Column(
        String(32), default="pending", index=True
    )  # pending|running|awaiting_approval|completed|failed|skipped|cancelled
    timeout_s = Column(Integer, default=60)
    max_retries = Column(Integer, default=1)
    attempts = Column(Integer, default=0)
    idempotency_key = Column(String(128), nullable=True, index=True)
    result = Column(JSON, nullable=True)
    error = Column(Text, nullable=True)
    verification_status = Column(String(32), default="unverified")
    started_at = Column(DateTime(timezone=True), nullable=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)

    plan = relationship("ExecutionPlanRecord", back_populates="steps")


class AgentHandoffRecord(Base):
    __tablename__ = "agent_handoffs"

    id = Column(String(64), primary_key=True)
    plan_id = Column(String(64), ForeignKey("plans.id"), nullable=True, index=True)
    correlation_id = Column(String(64), nullable=True, index=True)
    from_agent = Column(String(80), nullable=False)
    to_agent = Column(String(80), nullable=False)
    turn_number = Column(Integer, default=1, nullable=False)
    task_summary = Column(Text, nullable=False)
    artifact = Column(JSON, default=dict)
    critique = Column(Text, default="")
    status = Column(String(32), default="completed")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


class WorkflowEvent(Base):
    __tablename__ = "workflow_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_key = Column(String(120), nullable=False, unique=True)
    workflow_id = Column(String(64), nullable=False, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    organization_id = Column(Integer, nullable=True)
    correlation_id = Column(String(64), nullable=True)
    type = Column(String(100), nullable=False)
    payload = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ToolCallRecord(Base):
    __tablename__ = "tool_calls"

    id = Column(String(64), primary_key=True)
    plan_id = Column(String(64), ForeignKey("plans.id"), nullable=True, index=True)
    step_id = Column(String(80), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    correlation_id = Column(String(64), nullable=True, index=True)
    agent_id = Column(String(80), nullable=True)
    tool_name = Column(String(120), nullable=False, index=True)
    redacted_args = Column(JSON, default=dict)
    output_summary = Column(JSON, nullable=True)
    status = Column(
        String(32), nullable=False, index=True
    )  # success|failed|blocked|awaiting_approval|cancelled
    risk_level = Column(String(16), default="low")
    duration_ms = Column(Float, default=0.0)
    retries = Column(Integer, default=0)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


# ---------------------------------------------------------------------------
# Safety, Durable Approvals, Verification Receipts & Audit Logs
# ---------------------------------------------------------------------------
class ApprovalRecord(Base):
    __tablename__ = "approvals"

    id = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    plan_id = Column(String(64), ForeignKey("plans.id"), nullable=True, index=True)
    step_id = Column(String(80), nullable=True)
    tool_name = Column(String(120), nullable=False, index=True)
    args_sha256 = Column(String(64), nullable=False, index=True)
    redacted_args = Column(JSON, default=dict)
    target_resource = Column(String(255), default="")
    risk_level = Column(String(16), nullable=False)  # medium|high
    reason = Column(Text, default="")
    status = Column(
        String(32), default="pending", index=True
    )  # pending|approved|rejected|consumed|expired|cancelled
    decided_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    decided_at = Column(DateTime(timezone=True), nullable=True)
    consumed_at = Column(DateTime(timezone=True), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


class VerificationReceipt(Base):
    __tablename__ = "verification_receipts"

    id = Column(String(64), primary_key=True)
    plan_id = Column(String(64), ForeignKey("plans.id"), nullable=True, index=True)
    tool_call_id = Column(String(64), ForeignKey("tool_calls.id"), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    correlation_id = Column(String(64), nullable=True, index=True)
    action_type = Column(String(120), nullable=False)
    status = Column(
        String(32), nullable=False, index=True
    )  # verified|failed_verification|unverified|partially_verified
    independent_check = Column(Boolean, default=False, nullable=False)
    evidence = Column(JSON, default=dict)
    integrity_hash = Column(String(64), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    actor_role = Column(String(32), nullable=True)
    action = Column(String(120), nullable=False, index=True)
    resource_type = Column(String(64), nullable=True)
    resource_id = Column(String(120), nullable=True)
    correlation_id = Column(String(64), nullable=True, index=True)
    outcome = Column(String(32), default="success")
    details = Column(JSON, default=dict)
    timestamp = Column(DateTime(timezone=True), server_default=func.now(), index=True)


# ---------------------------------------------------------------------------
# Business Workflows, Scheduled Jobs & Notifications
# ---------------------------------------------------------------------------
class BusinessWorkflow(Base):
    __tablename__ = "business_workflows"

    id = Column(String(64), primary_key=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    name = Column(String(160), nullable=False, index=True)
    description = Column(Text, default="")
    template_key = Column(String(64), nullable=True)
    trigger_type = Column(String(32), default="manual")  # manual|webhook|scheduled|event
    version = Column(Integer, default=1, nullable=False)
    definition = Column(JSON, default=dict)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class BusinessWorkflowRun(Base):
    __tablename__ = "workflow_runs"

    id = Column(String(64), primary_key=True)
    workflow_id = Column(
        String(64), ForeignKey("business_workflows.id"), nullable=False, index=True
    )
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    triggered_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    trigger_source = Column(String(64), default="manual")
    status = Column(
        String(32), default="pending", index=True
    )  # pending|running|awaiting_approval|processed|failed|escalated
    input_payload = Column(JSON, default=dict)
    decision_output = Column(JSON, default=dict)
    step_logs = Column(JSON, default=list)
    approval_id = Column(String(64), ForeignKey("approvals.id"), nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    finished_at = Column(DateTime(timezone=True), nullable=True)


class ScheduledJob(Base):
    __tablename__ = "scheduled_jobs"

    id = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    job_type = Column(
        String(64), nullable=False, index=True
    )  # reminder|goal_check|workflow|briefing
    title = Column(String(200), nullable=False)
    payload = Column(JSON, default=dict)
    timezone = Column(String(64), default="UTC")
    cron_expr = Column(String(64), nullable=True)
    next_run_at = Column(DateTime(timezone=True), nullable=False, index=True)
    last_run_at = Column(DateTime(timezone=True), nullable=True)
    status = Column(
        String(32), default="scheduled", index=True
    )  # scheduled|running|completed|failed|paused|cancelled
    idempotency_key = Column(String(128), unique=True, nullable=True)
    attempts = Column(Integer, default=0)
    last_error = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class NotificationRecord(Base):
    __tablename__ = "notifications"

    id = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    channel = Column(String(32), default="web_ui")
    priority = Column(String(16), default="medium")
    title = Column(String(200), default="Notification")
    content = Column(Text, nullable=False)
    dedup_key = Column(String(128), nullable=True, index=True)
    status = Column(String(32), default="pending", index=True)
    read_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


class ProactiveSubscription(Base):
    __tablename__ = "proactive_subscriptions"

    id = Column(String(120), primary_key=True)
    user_id = Column(Integer, nullable=False, index=True)
    organization_id = Column(Integer, nullable=True)
    event_type = Column(String(60), nullable=False)
    enabled = Column(Boolean, nullable=False, default=True)


# ---------------------------------------------------------------------------
# Deep Research & Knowledge
# ---------------------------------------------------------------------------
class ResearchSession(Base):
    __tablename__ = "research_sessions"

    id = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    query = Column(Text, nullable=False)
    subquestions = Column(JSON, default=list)
    report_markdown = Column(Text, default="")
    claims = Column(JSON, default=list)
    contradictions = Column(JSON, default=list)
    status = Column(String(32), default="completed", index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


class ResearchSource(Base):
    __tablename__ = "research_sources"

    id = Column(String(64), primary_key=True)
    session_id = Column(String(64), ForeignKey("research_sessions.id"), nullable=False, index=True)
    source_type = Column(String(32), nullable=False)  # web|document|knowledge_graph|memory
    title = Column(String(255), default="")
    url_or_ref = Column(String(512), default="")
    excerpt = Column(Text, default="")
    relevance_score = Column(Float, default=0.0)
    retrieved_at = Column(DateTime(timezone=True), server_default=func.now())


# ---------------------------------------------------------------------------
# Customer Support & Sales (Theme 8)
# ---------------------------------------------------------------------------
class CustomerProfile(Base):
    __tablename__ = "customers"

    id = Column(String(64), primary_key=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    full_name = Column(String(160), nullable=False)
    email = Column(String(160), nullable=False, index=True)
    tier = Column(String(32), default="standard")
    metadata_ = Column("metadata", JSON, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class ProductItem(Base):
    __tablename__ = "products"

    id = Column(String(64), primary_key=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    sku = Column(String(64), unique=True, index=True, nullable=False)
    name = Column(String(200), nullable=False)
    category = Column(String(80), default="general", index=True)
    description = Column(Text, default="")
    price_usd = Column(Float, nullable=False)
    in_stock = Column(Boolean, default=True, nullable=False)
    specs = Column(JSON, default=dict)


class OrderRecord(Base):
    __tablename__ = "orders"

    id = Column(String(64), primary_key=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    customer_id = Column(String(64), ForeignKey("customers.id"), nullable=False, index=True)
    status = Column(String(32), default="processing", index=True)
    items = Column(JSON, default=list)
    total_usd = Column(Float, default=0.0)
    tracking_number = Column(String(120), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


class PolicyArticle(Base):
    __tablename__ = "policy_articles"

    id = Column(String(64), primary_key=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    category = Column(String(64), default="policy", index=True)
    title = Column(String(200), nullable=False)
    content = Column(Text, nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class SupportTicket(Base):
    __tablename__ = "support_tickets"

    id = Column(String(64), primary_key=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    customer_id = Column(String(64), ForeignKey("customers.id"), nullable=False, index=True)
    assigned_to = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    subject = Column(String(240), nullable=False)
    status = Column(
        String(32), default="open", index=True
    )  # open|pending|resolved|unresolved|escalated
    priority = Column(String(16), default="medium")
    messages = Column(JSON, default=list)
    escalation_summary = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class SalesLead(Base):
    __tablename__ = "leads"

    id = Column(String(64), primary_key=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    contact_name = Column(String(160), nullable=False)
    contact_email = Column(String(160), nullable=False, index=True)
    company = Column(String(160), default="")
    enquiry = Column(Text, nullable=False)
    qualification = Column(
        String(32), default="unqualified", index=True
    )  # hot|warm|cold|disqualified|escalated
    score = Column(Float, default=0.0)
    recommended_products = Column(JSON, default=list)
    follow_up_draft = Column(Text, default="")
    status = Column(String(32), default="new", index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


# ---------------------------------------------------------------------------
# Data Analytics & Provider Telemetry
# ---------------------------------------------------------------------------
class AnalyticsArtifact(Base):
    __tablename__ = "analytics_artifacts"

    id = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    dataset_name = Column(String(200), nullable=False)
    schema_info = Column(JSON, default=dict)
    question = Column(Text, default="")
    executed_sql = Column(Text, default="")
    result_rows = Column(JSON, default=list)
    stats_summary = Column(JSON, default=dict)
    anomalies = Column(JSON, default=list)
    chart_spec = Column(JSON, default=dict)
    explanation = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


class ProviderUsageRecord(Base):
    __tablename__ = "provider_usage"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    correlation_id = Column(String(64), nullable=True, index=True)
    provider = Column(String(64), nullable=False, index=True)
    model = Column(String(120), nullable=False)
    capability = Column(String(32), default="chat")
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    latency_ms = Column(Float, default=0.0)
    estimated_cost_usd = Column(Float, default=0.0)
    success = Column(Boolean, default=True, nullable=False)
    error_code = Column(String(64), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


# ---------------------------------------------------------------------------
# Experience Engine, Time-Travel Snapshots & Personal Digital Twin
# ---------------------------------------------------------------------------
class ExperienceRecord(Base):
    __tablename__ = "experience_records"

    id = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    project_id = Column(String(80), nullable=True, index=True)
    kind = Column(
        String(48), nullable=False, index=True
    )  # outcome|correction|decision|error_pattern|convention
    subject = Column(String(240), nullable=False)
    summary = Column(Text, nullable=False)
    outcome = Column(String(32), default="success", index=True)  # success|failed|partial|corrected
    agent_id = Column(String(80), nullable=True, index=True)
    tool_name = Column(String(120), nullable=True, index=True)
    duration_ms = Column(Float, default=0.0)
    metadata_ = Column("metadata", JSON, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


class MemorySnapshotRecord(Base):
    __tablename__ = "memory_snapshots"

    id = Column(String(64), primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    project_id = Column(String(80), nullable=True, index=True)
    label = Column(String(200), nullable=False)
    version = Column(Integer, default=1, nullable=False)
    node_count = Column(Integer, default=0, nullable=False)
    state_payload = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


class DigitalTwinProfile(Base):
    __tablename__ = "digital_twin_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False, index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    opt_in_enabled = Column(Boolean, default=False, nullable=False)
    display_name = Column(String(120), default="")
    working_hours = Column(JSON, default=dict)
    communication_preferences = Column(JSON, default=dict)
    coding_conventions = Column(JSON, default=dict)
    routines = Column(JSON, default=list)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
