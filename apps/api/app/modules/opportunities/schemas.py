import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.crud import UserRef
from app.core.validators import Name, OptStr
from app.modules.companies.schemas import CompanyRef
from app.modules.contacts.schemas import ContactRef

OppStatus = Literal["open", "won", "lost"]
OppSort = Literal[
    "position",
    "-created_at",
    "created_at",
    "-value",
    "value",
    "expected_close_date",
    "-expected_close_date",
    "title",
]
MoneyIn = Decimal


class OpportunityFields(BaseModel):
    contact_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    owner_id: uuid.UUID | None = None
    value: MoneyIn | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    mrr: MoneyIn | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    expected_close_date: date | None = None
    source: OptStr = Field(default=None, max_length=100)
    products: list[str] | None = Field(default=None, max_length=30)
    notes: OptStr = Field(default=None, max_length=10000)
    custom_fields: dict[str, Any] | None = None


class OpportunityIn(OpportunityFields):
    title: Name
    # Sem pipeline: o primeiro. Sem etapa: a primeira etapa aberta do pipeline.
    pipeline_id: uuid.UUID | None = None
    stage_id: uuid.UUID | None = None


class OpportunityUpdate(OpportunityFields):
    title: Name | None = None
    stage_id: uuid.UUID | None = None
    lost_reason: OptStr = Field(default=None, max_length=300)


class MoveIn(BaseModel):
    stage_id: uuid.UUID
    # Coloca antes deste card (na coluna de destino); sem ele, vai para o fim.
    before_id: uuid.UUID | None = None
    lost_reason: OptStr = Field(default=None, max_length=300)


class StageRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    color: str
    kind: str
    probability: int


class PipelineRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str


class OpportunityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    pipeline: PipelineRef
    stage: StageRef
    status: str
    contact: ContactRef | None
    company: CompanyRef | None
    owner: UserRef | None
    value: Decimal | None
    mrr: Decimal | None
    expected_close_date: date | None
    source: str | None
    products: list[str]
    lost_reason: str | None
    closed_at: datetime | None
    stage_entered_at: datetime | None
    position: float
    notes: str | None
    custom_fields: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    contracts_count: int = 0


class MoveOut(BaseModel):
    opportunity: OpportunityOut
    # Ganhou: o front oferece "Gerar contrato"
    suggest_contract: bool = False


class ForecastMonth(BaseModel):
    month: str  # "2026-12"
    count: int
    value: Decimal
    weighted_value: Decimal
    mrr: Decimal
    weighted_mrr: Decimal


class ForecastStage(BaseModel):
    stage_id: uuid.UUID
    name: str
    color: str
    probability: int
    count: int
    value: Decimal
    weighted_value: Decimal
    mrr: Decimal


class ForecastOut(BaseModel):
    open_count: int
    open_value: Decimal
    weighted_value: Decimal
    open_mrr: Decimal
    weighted_mrr: Decimal
    won_this_month_value: Decimal
    won_this_month_mrr: Decimal
    no_date_count: int
    by_month: list[ForecastMonth]
    by_stage: list[ForecastStage]
