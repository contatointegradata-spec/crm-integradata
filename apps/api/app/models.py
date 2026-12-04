"""Importa todos os modelos para registrá-los no `Base.metadata`.

O Alembic (alembic/env.py) e os testes importam este módulo. Ao criar um módulo
novo com `models.py`, adicione o import aqui.
"""

from app.core.db import Base
from app.modules.activities.models import Activity
from app.modules.api_keys.models import ApiKey
from app.modules.audit.models import AuditLog
from app.modules.auth.models import User, UserSession
from app.modules.automations.models import Automation, AutomationRun
from app.modules.capture.models import CaptureEvent, CaptureSource
from app.modules.catalog.models import Service
from app.modules.companies.models import Company
from app.modules.contacts.models import Contact, ContactEmail, ContactPhone
from app.modules.contracts.models import (
    Contract,
    ContractAlert,
    ContractClause,
    ContractCounter,
    ContractTemplate,
    ContractVersion,
    Installment,
)
from app.modules.custom_fields.models import CustomFieldDefinition
from app.modules.followups.models import Cadence, FollowupMessage, FollowupRun
from app.modules.forms.models import Form
from app.modules.google.models import GoogleConnection
from app.modules.leads.models import LeadPlaceCache, LeadResult, LeadSearch
from app.modules.marketing.models import (
    MarketingAccount,
    MediaAsset,
    MetaAd,
    MetaAdSet,
    MetaAudience,
    MetaCampaign,
    MetaCapiEvent,
    MetaConnection,
    MetaInsightDaily,
    MetaLeadEvent,
    SocialPost,
)
from app.modules.opportunities.models import Opportunity, OpportunityStageHistory
from app.modules.pipelines.models import Pipeline, Stage
from app.modules.sales.models import SalesChannel, SalesOrder
from app.modules.tags.models import Tag, company_tags, contact_tags
from app.modules.tasks.models import Task
from app.modules.webhooks.models import WebhookDelivery, WebhookEndpoint

__all__ = [
    "Activity",
    "ApiKey",
    "AuditLog",
    "Automation",
    "AutomationRun",
    "Base",
    "Cadence",
    "CaptureEvent",
    "CaptureSource",
    "Company",
    "Contact",
    "ContactEmail",
    "ContactPhone",
    "Contract",
    "ContractAlert",
    "ContractClause",
    "ContractCounter",
    "ContractTemplate",
    "ContractVersion",
    "CustomFieldDefinition",
    "FollowupMessage",
    "FollowupRun",
    "Form",
    "GoogleConnection",
    "Installment",
    "LeadPlaceCache",
    "LeadResult",
    "LeadSearch",
    "MarketingAccount",
    "MediaAsset",
    "MetaAd",
    "MetaAdSet",
    "MetaAudience",
    "MetaCampaign",
    "MetaCapiEvent",
    "MetaConnection",
    "MetaInsightDaily",
    "MetaLeadEvent",
    "Opportunity",
    "OpportunityStageHistory",
    "Pipeline",
    "SalesChannel",
    "SalesOrder",
    "Service",
    "SocialPost",
    "Stage",
    "Tag",
    "Task",
    "User",
    "UserSession",
    "WebhookDelivery",
    "WebhookEndpoint",
    "company_tags",
    "contact_tags",
]
