import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.validators import Name, OptStr, PhoneBR


class NicheFields(BaseModel):
    pains: OptStr = Field(default=None, max_length=4000)
    offer: OptStr = Field(default=None, max_length=4000)
    tone: OptStr = Field(default=None, max_length=200)
    instructions: OptStr = Field(default=None, max_length=4000)
    is_active: bool | None = None


class NicheIn(NicheFields):
    tag_id: uuid.UUID
    name: Name = Field(max_length=100)


class NicheUpdate(NicheFields):
    name: Name | None = Field(default=None, max_length=100)


class NicheOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    tag_id: uuid.UUID
    tag_name: str
    name: str
    pains: str | None
    offer: str | None
    tone: str | None
    instructions: str | None
    is_active: bool
    automation_id: uuid.UUID | None
    counts: dict[str, int] = Field(default_factory=dict)  # itens da fila por status
    created_at: datetime


class ItemOut(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID
    company_name: str
    company_phone: str | None
    niche_id: uuid.UUID
    niche_name: str
    status: str
    reason: str | None
    test_mode: bool
    phone: str | None
    message: str | None
    contact_id: uuid.UUID | None
    attempts: int
    dispatched_at: datetime | None
    sent_at: datetime | None
    created_at: datetime


class ItemPage(BaseModel):
    items: list[ItemOut]
    next_cursor: str | None


class SettingsBase(BaseModel):
    test_mode: bool
    test_phone: PhoneBR = None
    paused: bool = False
    daily_limit: int = Field(ge=1, le=200)
    start_hour: int = Field(ge=0, le=23)
    end_hour: int = Field(ge=1, le=24)
    weekdays_only: bool = True
    min_gap_minutes: int = Field(ge=1, le=240)
    max_gap_minutes: int = Field(ge=1, le=240)


class SettingsIn(SettingsBase):
    @model_validator(mode="after")
    def _check(self) -> "SettingsIn":
        if self.end_hour <= self.start_hour:
            raise ValueError("O horário final precisa ser depois do inicial.")
        if self.max_gap_minutes < self.min_gap_minutes:
            raise ValueError("O intervalo máximo precisa ser maior ou igual ao mínimo.")
        if self.test_mode and not self.test_phone:
            raise ValueError("Informe o número de teste para usar o modo teste.")
        return self


class SettingsOut(SettingsBase):
    model_config = ConfigDict(from_attributes=True)

    # Calculados: ajudam a tela a avisar o que está faltando.
    has_endpoint: bool = False  # algum webhook ativo assina `prospect.due`
    sent_today: int = 0
    queued: int = 0


class SentIn(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    phone: str | None = Field(default=None, max_length=30)  # número que recebeu (jid limpo)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=1, max_length=300)


class EnqueueIn(BaseModel):
    company_ids: list[uuid.UUID] = Field(min_length=1, max_length=1000)
    niche_id: uuid.UUID


class EnqueueOut(BaseModel):
    queued: int
    skipped: int
    already: int
