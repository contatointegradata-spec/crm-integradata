"""Importa todos os modelos para registrá-los no `Base.metadata`.

O Alembic (alembic/env.py) e os testes importam este módulo. Ao criar um módulo
novo com `models.py`, adicione o import aqui.
"""

from app.core.db import Base
from app.modules.activities.models import Activity
from app.modules.audit.models import AuditLog
from app.modules.auth.models import User, UserSession
from app.modules.companies.models import Company
from app.modules.contacts.models import Contact, ContactEmail, ContactPhone
from app.modules.custom_fields.models import CustomFieldDefinition
from app.modules.tags.models import Tag, company_tags, contact_tags
from app.modules.tasks.models import Task

__all__ = [
    "Activity",
    "AuditLog",
    "Base",
    "Company",
    "Contact",
    "ContactEmail",
    "ContactPhone",
    "CustomFieldDefinition",
    "Tag",
    "Task",
    "User",
    "UserSession",
    "company_tags",
    "contact_tags",
]
