import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# --- O que a IA devolve (structured outputs: tipos simples, sem limites no schema) ---


class Filters(BaseModel):
    sem_site: bool = False
    min_avaliacoes: int | None = None
    nota_minima: float | None = None
    tem_telefone: bool = False
    tem_instagram: bool = False


class Criteria(BaseModel):
    """Interpretação do pedido."""

    nicho: str
    cidade: str | None = None
    uf: str | None = None
    raio_km: int | None = None
    filtros: Filters = Field(default_factory=Filters)
    limite: int = 20
    # Texto para o Google Places, ex.: "clínica de estética em Patos de Minas, MG"
    consulta: str
    # Se faltar algo essencial (ex.: cidade), a pergunta para o usuário. Vazio = ok.
    pergunta: str | None = None


class Qualification(BaseModel):
    place_id: str
    score: int
    motivo: str
    primeira_mensagem: str


class QualificationList(BaseModel):
    leads: list[Qualification]


# --- API ---


class SearchIn(BaseModel):
    prompt: str = Field(min_length=5, max_length=500)
    qualify: bool = True


class ResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    place_id: str
    name: str
    address: str | None
    city: str | None
    state: str | None
    phone: str | None
    is_mobile: bool
    website: str | None
    has_own_site: bool
    instagram: str | None
    rating: float | None
    reviews: int | None
    maps_url: str | None
    score: int | None
    reason: str | None
    first_message: str | None
    status: str
    existing_contact_id: uuid.UUID | None
    contact_id: uuid.UUID | None


class SearchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    prompt: str
    criteria: dict
    status: str
    error: str | None
    found: int
    results_count: int
    places_calls: int
    cost_usd: Decimal
    qualified: bool
    created_at: datetime


class SearchDetail(SearchOut):
    results: list[ResultOut] = []


class ImportIn(BaseModel):
    result_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)
    create_opportunity: bool = False


class ImportOut(BaseModel):
    imported: int
    skipped: int
    contact_ids: list[uuid.UUID]


class StatusOut(BaseModel):
    ai_configured: bool
    places_configured: bool
    month_cost_usd: Decimal
    monthly_budget_usd: float
    model: str


class ResultUpdate(BaseModel):
    status: Literal["new", "discarded"]
