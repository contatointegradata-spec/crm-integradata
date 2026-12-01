import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.crud import UserRef
from app.core.validators import Name, OptStr
from app.modules.companies.schemas import CompanyRef
from app.modules.contacts.schemas import ContactRef

ContractType = Literal["fixed_project", "recurring", "consulting", "maintenance"]
ContractStatus = Literal["draft", "sent", "signed", "active", "renewing", "ended", "canceled"]
PaymentMethod = Literal["pix", "boleto", "transfer", "card", "other"]
ReadjustmentIndex = Literal["none", "ipca", "igpm", "inpc", "fixed"]
InstallmentStatus = Literal["pending", "paid", "canceled"]
ContractSort = Literal["-created_at", "created_at", "end_date", "-end_date", "number", "-number"]
MoneyField = Field(default=None, ge=0, max_digits=14, decimal_places=2)


# --- Templates e cláusulas -------------------------------------------------------------


class TemplateIn(BaseModel):
    name: Name
    description: OptStr = Field(default=None, max_length=300)
    contract_type: ContractType | None = None
    body_html: str = Field(default="", max_length=500_000)


class TemplateUpdate(BaseModel):
    name: Name | None = None
    description: OptStr = Field(default=None, max_length=300)
    contract_type: ContractType | None = None
    body_html: str | None = Field(default=None, max_length=500_000)


class TemplateOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None
    contract_type: str | None
    body_html: str
    updated_at: datetime


class ClauseIn(BaseModel):
    title: Name
    body_html: str = Field(default="", max_length=100_000)


class ClauseUpdate(BaseModel):
    title: Name | None = None
    body_html: str | None = Field(default=None, max_length=100_000)


class ClauseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    body_html: str


class VariableOut(BaseModel):
    key: str
    label: str


# --- Contratos -------------------------------------------------------------------------


class ContractFields(BaseModel):
    contract_type: ContractType | None = None
    contact_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None
    owner_id: uuid.UUID | None = None
    value: Decimal | None = MoneyField
    monthly_value: Decimal | None = MoneyField
    payment_method: PaymentMethod | None = None
    payment_terms: OptStr = Field(default=None, max_length=300)
    installments_count: int | None = Field(default=None, ge=1, le=120)
    first_due_date: date | None = None
    start_date: date | None = None
    end_date: date | None = None
    auto_renew: bool | None = None
    renewal_months: int | None = Field(default=None, ge=1, le=60)
    readjustment_index: ReadjustmentIndex | None = None
    readjustment_rate: Decimal | None = Field(default=None, ge=0, le=100, decimal_places=2)
    next_readjustment_date: date | None = None
    notes: OptStr = Field(default=None, max_length=10000)
    custom_fields: dict[str, Any] | None = None


class ContractIn(ContractFields):
    # Sem título: "Contrato de <tipo> — <cliente>"
    title: OptStr = Field(default=None, max_length=200)
    template_id: uuid.UUID | None = None
    opportunity_id: uuid.UUID | None = None


class ContractUpdate(ContractFields):
    title: Name | None = None
    body_html: str | None = Field(default=None, max_length=500_000)


class StatusIn(BaseModel):
    status: ContractStatus
    reason: OptStr = Field(default=None, max_length=300)


class InstallmentIn(BaseModel):
    due_date: date
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    notes: OptStr = Field(default=None, max_length=300)


class InstallmentUpdate(BaseModel):
    due_date: date | None = None
    amount: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    status: InstallmentStatus | None = None
    paid_at: date | None = None
    paid_amount: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    notes: OptStr = Field(default=None, max_length=300)


class InstallmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    number: int
    due_date: date
    amount: Decimal
    status: str
    paid_at: date | None
    paid_amount: Decimal | None
    notes: str | None
    is_overdue: bool = False


class OpportunityRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str


class ContractListOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    number: str
    title: str
    contract_type: str
    status: str
    contact: ContactRef | None
    company: CompanyRef | None
    value: Decimal | None
    monthly_value: Decimal | None
    start_date: date | None
    end_date: date | None
    auto_renew: bool
    created_at: datetime
    days_to_end: int | None = None


class ContractOut(ContractListOut):
    opportunity: OpportunityRef | None
    template_id: uuid.UUID | None
    owner: UserRef | None
    payment_method: str | None
    payment_terms: str | None
    installments_count: int | None
    first_due_date: date | None
    renewal_months: int
    readjustment_index: str
    readjustment_rate: Decimal | None
    next_readjustment_date: date | None
    signed_at: datetime | None
    activated_at: datetime | None
    ended_at: datetime | None
    cancel_reason: str | None
    body_html: str
    version: int
    notes: str | None
    custom_fields: dict[str, Any]
    updated_at: datetime
    installments: list[InstallmentOut]
    missing_variables: int = 0
    allowed_status: list[str] = []


class VersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    version: int
    body_html: str
    created_at: datetime
    author_id: uuid.UUID | None


class AlertsRunOut(BaseModel):
    tasks_created: int
    renewing: int
    renewed: int
    ended: int
