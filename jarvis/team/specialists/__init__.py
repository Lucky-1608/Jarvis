from .analytics_agent import AnalyticsAgent
from .api_agent import ApiAgent
from .backend_agent import BackendAgent
from .browser_agent import BrowserAgent
from .database_agent import DatabaseAgent
from .distillation_agent import DistillationAgent
from .documentation_agent import DocumentationAgent
from .domain_agents import (
    CRMAgent,
    CustomerSupportAgent,
    DataScienceAgent,
    HealthAgent,
    HRAgent,
    LegalResearchAgent,
    MachineLearningAgent,
    MarketResearchAgent,
    MedicalResearchAgent,
    MeetingAgent,
    ProductManagerAgent,
    ProjectManagerAgent,
    SalesAgent,
    TravelAgent,
)
from .finance_agent import FinanceAgent
from .frontend_agent import FrontendAgent
from .inventory_agent import InventoryAgent
from .knowledge_agent import KnowledgeAgent
from .learning_agent import LearningAgent
from .maintenance_agent import MaintenanceAgent
from .multimedia_agent import MultimediaAgent
from .plugin_agent import PluginAgent
from .productivity_agent import ProductivityAgent
from .ui_ux_agent import UiUxAgent
from .writing_agent import WritingAgent

__all__ = [
    "UiUxAgent",
    "BackendAgent",
    "ApiAgent",
    "AnalyticsAgent",
    "DocumentationAgent",
    "WritingAgent",
    "MultimediaAgent",
    "ProductivityAgent",
    "FinanceAgent",
    "BrowserAgent",
    "InventoryAgent",
    "LearningAgent",
    "KnowledgeAgent",
    "PluginAgent",
    "MaintenanceAgent",
    "FrontendAgent",
    "DatabaseAgent",
    "DistillationAgent",
    "DataScienceAgent",
    "MachineLearningAgent",
    "MeetingAgent",
    "MarketResearchAgent",
    "ProductManagerAgent",
    "ProjectManagerAgent",
    "CustomerSupportAgent",
    "SalesAgent",
    "CRMAgent",
    "HRAgent",
    "TravelAgent",
    "HealthAgent",
    "LegalResearchAgent",
    "MedicalResearchAgent",
]
