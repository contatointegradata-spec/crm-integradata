"""Pequenos utilitários reaproveitados pelos módulos de domínio."""

import uuid
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict


class UserRef(BaseModel):
    """Usuário resumido (responsável, autor) dentro de outras respostas."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str


def _json_safe(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime | date | time):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


def apply_changes(obj: Any, values: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Aplica `values` em `obj` e devolve só o que mudou, no formato da auditoria:
    {"campo": {"de": antigo, "para": novo}}."""
    changes: dict[str, dict[str, Any]] = {}
    for key, new in values.items():
        old = getattr(obj, key)
        if old != new:
            changes[key] = {"de": _json_safe(old), "para": _json_safe(new)}
            setattr(obj, key, new)
    return changes
