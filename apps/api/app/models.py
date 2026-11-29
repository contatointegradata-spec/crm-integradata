"""Importa todos os modelos para registrá-los no `Base.metadata`.

O Alembic (alembic/env.py) e os testes importam este módulo. Ao criar um módulo
novo com `models.py`, adicione o import aqui.
"""

from app.core.db import Base
from app.modules.audit.models import AuditLog
from app.modules.auth.models import User, UserSession

__all__ = ["AuditLog", "Base", "User", "UserSession"]
