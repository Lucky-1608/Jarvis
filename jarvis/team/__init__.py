"""
Jarvis OS - Team Sub-Agents
"""

# Import Core Agents
from .core import (
    ArchitectureAgent,
    CodingAgent,
    DesktopAgent,
    DevOpsAgent,
    ResearchAgent,
    SecurityAgent,
)
from .core.reviewer_agent import ReviewerAgent
from .registry import team_registry

# Import Specialist Agents
from .specialists import (
    AnalyticsAgent,
    ApiAgent,
    BackendAgent,
    BrowserAgent,
    CRMAgent,
    CustomerSupportAgent,
    DatabaseAgent,
    DataScienceAgent,
    DistillationAgent,
    DocumentationAgent,
    FinanceAgent,
    FrontendAgent,
    HealthAgent,
    HRAgent,
    InventoryAgent,
    KnowledgeAgent,
    LearningAgent,
    LegalResearchAgent,
    MachineLearningAgent,
    MaintenanceAgent,
    MarketResearchAgent,
    MedicalResearchAgent,
    MeetingAgent,
    MultimediaAgent,
    PluginAgent,
    ProductivityAgent,
    ProductManagerAgent,
    ProjectManagerAgent,
    SalesAgent,
    TravelAgent,
    UiUxAgent,
    WritingAgent,
)

# Register Core Agents
team_registry.register(CodingAgent)
team_registry.register(ResearchAgent)
team_registry.register(ArchitectureAgent)
team_registry.register(DevOpsAgent)
team_registry.register(SecurityAgent)
team_registry.register(ReviewerAgent)
team_registry.register(DesktopAgent)

# Register Specialist Agents
team_registry.register(FrontendAgent)
team_registry.register(DatabaseAgent)

# Register Auto-generated Specialists
team_registry.register(UiUxAgent)
team_registry.register(BackendAgent)
team_registry.register(ApiAgent)
team_registry.register(AnalyticsAgent)
team_registry.register(DocumentationAgent)
team_registry.register(WritingAgent)
team_registry.register(MultimediaAgent)
team_registry.register(ProductivityAgent)
team_registry.register(FinanceAgent)
team_registry.register(BrowserAgent)
team_registry.register(InventoryAgent)
team_registry.register(LearningAgent)
team_registry.register(KnowledgeAgent)
team_registry.register(PluginAgent)
team_registry.register(MaintenanceAgent)
team_registry.register(DistillationAgent)
team_registry.register(DataScienceAgent)
team_registry.register(MachineLearningAgent)
team_registry.register(MeetingAgent)
team_registry.register(MarketResearchAgent)
team_registry.register(ProductManagerAgent)
team_registry.register(ProjectManagerAgent)
team_registry.register(CustomerSupportAgent)
team_registry.register(SalesAgent)
team_registry.register(CRMAgent)
team_registry.register(HRAgent)
team_registry.register(TravelAgent)
team_registry.register(HealthAgent)
team_registry.register(LegalResearchAgent)
team_registry.register(MedicalResearchAgent)
