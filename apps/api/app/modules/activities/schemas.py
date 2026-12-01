import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.crud import UserRef
from app.core.validators import OptStr

ManualKind = Literal["note", "call", "meeting", "email", "whatsapp"]


class ActivityIn(BaseModel):
    kind: ManualKind = "note"
    subject: OptStr = Field(default=None, max_length=200)
    body: OptStr = Field(default=None, max_length=20000)
    # Quando aconteceu (padrão: agora). Permite registrar uma ligação de ontem.
    occurred_at: datetime | None = None
    contact_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    opportunity_id: uuid.UUID | None = None
    contract_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _check(self) -> "ActivityIn":
        if not (self.contact_id or self.company_id or self.opportunity_id or self.contract_id):
            raise ValueError("Vincule a um contato, empresa, oportunidade ou contrato.")
        if not self.subject and not self.body:
            raise ValueError("Escreva algo na anotação.")
        return self


class ActivityUpdate(BaseModel):
    subject: OptStr = Field(default=None, max_length=200)
    body: OptStr = Field(default=None, max_length=20000)
    occurred_at: datetime | None = None


class ActivityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    subject: str | None
    body: str | None
    occurred_at: datetime
    contact_id: uuid.UUID | None
    company_id: uuid.UUID | None
    opportunity_id: uuid.UUID | None = None
    contract_id: uuid.UUID | None = None
    task_id: uuid.UUID | None
    author: UserRef | None
    meta: dict[str, Any] | None
    # Preenchidos na timeline da empresa (atividade de um contato dela)
    contact_name: str | None = None
