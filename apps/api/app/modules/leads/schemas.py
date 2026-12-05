import uuid
from datetime import date, datetime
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


class CnpjFilters(BaseModel):
    com_telefone: bool = False
    com_celular: bool = False  # "com WhatsApp"
    com_email: bool = False
    # Só empresas com algum contato que NÃO pareça do contador.
    sem_contador: bool = False
    # mei | me | epp | demais (vazio = todos)
    portes: list[str] = Field(default_factory=list)
    aberta_desde: str | None = None  # AAAA-MM-DD
    aberta_ate: str | None = None
    bairro: str | None = None
    nome_contem: str | None = None
    incluir_cnae_secundario: bool = False


class CnpjCriteria(BaseModel):
    """Interpretação do pedido para a base de CNPJ da Receita (ADR-063)."""

    nicho: str
    cidade: str | None = None
    uf: str | None = None
    # Códigos (7 dígitos) ou prefixos (4-5 dígitos) de CNAE da atividade principal.
    cnaes: list[str] = Field(default_factory=list)
    filtros: CnpjFilters = Field(default_factory=CnpjFilters)
    limite: int = 300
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
    # "cnpj": base da Receita (grátis) · "places": Google Maps (pago) ·
    # "auto": Google se a chave estiver configurada, senão CNPJ.
    source: Literal["auto", "places", "cnpj"] = "auto"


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
    # Base de CNPJ (vazios nas buscas do Google)
    cnpj: str | None = None
    legal_name: str | None = None
    email: str | None = None
    phone2: str | None = None
    cnae: str | None = None
    cnae_label: str | None = None
    size: str | None = None
    opened_on: date | None = None
    signals: list[str] | None = None
    existing_company_id: uuid.UUID | None = None
    company_id: uuid.UUID | None = None


class SearchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    prompt: str
    source: str = "places"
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


class ImportCompaniesIn(BaseModel):
    result_ids: list[uuid.UUID] = Field(min_length=1, max_length=1000)


class ImportCompaniesOut(BaseModel):
    imported: int  # empresas criadas
    existing: int  # já estavam em Empresas (mesmo CNPJ): só vinculadas
    skipped: int  # já importadas, descartadas ou não são da base de CNPJ
    company_ids: list[uuid.UUID]


class CnpjBaseStatus(BaseModel):
    ready: bool
    competencia: str | None = None
    rows: int | None = None
    built_at: str | None = None
    # idle | running | ready | error (andamento da atualização no worker)
    sync_status: str = "idle"
    step: str | None = None
    progress: int | None = None
    error: str | None = None
    auto_update: bool = True


class StatusOut(BaseModel):
    ai_configured: bool
    places_configured: bool
    month_cost_usd: Decimal
    monthly_budget_usd: float
    model: str
    cnpj: CnpjBaseStatus | None = None


class ResultUpdate(BaseModel):
    status: Literal["new", "discarded"]
