import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, model_validator


class ConnectIn(BaseModel):
    access_token: str | None = Field(default=None, min_length=20, max_length=1000)
    app_secret: str | None = Field(default=None, min_length=8, max_length=200)
    # Cliente: usar o mesmo System User da Integradata (ativos compartilhados com o BM dela).
    use_house_token: bool = False


class AssetsIn(BaseModel):
    ad_account_id: str | None = Field(default=None, pattern=r"^act_\d+$")
    page_id: str | None = Field(default=None, pattern=r"^\d+$")


class Permission(BaseModel):
    name: str
    label: str
    granted: bool


class ConnectionOut(BaseModel):
    connected: bool
    status: str | None = None
    meta_user_name: str | None = None
    permissions: list[Permission] = []
    ad_account_id: str | None = None
    ad_account_name: str | None = None
    currency: str | None = None
    page_id: str | None = None
    page_name: str | None = None
    ig_user_id: str | None = None
    ig_username: str | None = None
    leadgen_subscribed: bool = False
    pixel_id: str | None = None
    pixel_name: str | None = None
    capi_enabled: bool = False
    webhook_url: str | None = None
    verify_token: str | None = None  # só para admin (configuração do webhook no app da Meta)
    last_sync_at: datetime | None = None
    last_error: str | None = None
    graph_version: str
    usage: dict[str, Any] = {}


class OptionsOut(BaseModel):
    ad_accounts: list[dict[str, Any]]
    pages: list[dict[str, Any]]


class SyncOut(BaseModel):
    campaigns: int
    adsets: int
    ads: int
    insight_days: int


class CrmAttribution(BaseModel):
    leads: int
    opportunities: int
    won: int
    revenue: Decimal
    cpl: Decimal | None
    cac: Decimal | None
    roas: Decimal | None


class Metrics(BaseModel):
    spend: Decimal
    impressions: int
    reach: int
    clicks: int
    link_clicks: int
    leads: int
    messages: int
    ctr: float | None
    cpc: Decimal | None
    cpm: Decimal | None
    cost_per_lead: Decimal | None


class CampaignMetrics(Metrics):
    external_id: str
    name: str
    status: str | None
    objective: str | None
    crm: CrmAttribution


class DayPoint(BaseModel):
    day: date
    spend: Decimal
    leads: int
    clicks: int


class SummaryOut(BaseModel):
    date_from: date
    date_to: date
    totals: Metrics
    crm: CrmAttribution
    days: list[DayPoint]
    campaigns: list[CampaignMetrics]


# --- M2: mídia, campanhas e publicações ---------------------------------------------------

# Chaves de `goals.GOALS` (o catálogo completo vem em GET /marketing/goals).
Goal = str
Placement = Literal["facebook", "instagram", "messenger", "audience_network", "threads"]
Platform = Placement  # nome antigo
BOTH_PLATFORMS: tuple[Placement, Placement] = ("facebook", "instagram")


class MediaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    width: int
    height: int
    kind: str = "image"
    url: str = ""
    instagram_ok: bool = True


class CityIn(BaseModel):
    key: str = Field(min_length=1, max_length=40)
    name: str = Field(max_length=200)
    radius_km: int = Field(default=15, ge=1, le=80)


class InterestIn(BaseModel):
    id: str = Field(pattern=r"^\d+$", max_length=30)
    name: str = Field(default="", max_length=200)


class CampaignWizardIn(BaseModel):
    """O que o assistente envia. Campos extras dependem do objetivo (ver goals.py)."""

    name: str = Field(min_length=3, max_length=200)
    goal: Goal
    optimization: str | None = Field(default=None, max_length=60)  # meta de desempenho
    pixel_event: str | None = Field(default=None, max_length=40)
    # Orçamento: diário (padrão) ou total do período (precisa de end_time).
    budget_type: Literal["daily", "lifetime"] = "daily"
    daily_budget: Decimal | None = Field(default=None, gt=0, le=Decimal("100000"), decimal_places=2)
    lifetime_budget: Decimal | None = Field(
        default=None, gt=0, le=Decimal("10000000"), decimal_places=2
    )
    cost_cap: Decimal | None = Field(default=None, gt=0, le=Decimal("100000"), decimal_places=2)
    # Público
    cities: list[CityIn] = Field(default_factory=list, max_length=20)
    age_min: int = Field(default=18, ge=18, le=65)
    age_max: int = Field(default=65, ge=18, le=65)
    genders: list[Literal[1, 2]] = Field(default_factory=list)  # 1 = homens, 2 = mulheres
    interests: list[InterestIn] = Field(default_factory=list, max_length=25)
    custom_audiences: list[str] = Field(default_factory=list, max_length=20)
    excluded_audiences: list[str] = Field(default_factory=list, max_length=20)
    advantage_audience: bool = True
    # Posicionamentos: auto = Advantage+ (a Meta escolhe); manual = só os marcados.
    placement_mode: Literal["auto", "manual"] | None = None
    platforms: list[Placement] = Field(default_factory=lambda: list(BOTH_PLATFORMS), min_length=1)
    start_time: datetime | None = None
    end_time: datetime | None = None
    # Criativo: imagem ou vídeo (media_id), carrossel (media_ids, 2 a 10), capa do vídeo
    # (cover_id) ou publicação existente (post_id, ao turbinar).
    media_id: uuid.UUID | None = None
    media_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    cover_id: uuid.UUID | None = None
    # Versão vertical (9:16) para Stories, opcional; mesmo tipo da mídia do feed.
    vertical_media_id: uuid.UUID | None = None
    post_id: uuid.UUID | None = None
    primary_text: str = Field(default="", max_length=2000)
    headline: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=255)
    link: AnyHttpUrl | None = None
    cta: str | None = Field(default=None, max_length=40)
    lead_form_id: str | None = Field(default=None, pattern=r"^\d+$")
    phone: str | None = Field(default=None, max_length=20)
    app_id: str | None = Field(default=None, max_length=30)
    app_store_url: AnyHttpUrl | None = None

    @model_validator(mode="after")
    def _check(self) -> "CampaignWizardIn":
        from app.modules.marketing.goals import GOALS

        if self.goal not in GOALS:
            raise ValueError("Objetivo inválido.")
        if self.budget_type == "daily" and self.daily_budget is None:
            raise ValueError("Informe o orçamento diário.")
        if self.budget_type == "lifetime" and self.lifetime_budget is None:
            raise ValueError("Informe o orçamento total.")
        if self.media_ids and len(self.media_ids) < 2:
            raise ValueError("O carrossel precisa de 2 a 10 imagens.")
        return self

    def spec(self) -> dict[str, Any]:
        data = self.model_dump(
            mode="json",
            exclude={"media_id", "media_ids", "cover_id", "vertical_media_id", "post_id"},
        )
        for key in ("start_time", "end_time"):
            if data.get(key) is None:
                data.pop(key, None)
        for key in ("daily_budget", "lifetime_budget", "cost_cap"):
            value = getattr(self, key)
            data[key] = str(value) if value is not None else None
        if data.get("phone"):
            from app.core.text import normalize_phone

            data["phone"] = normalize_phone(data["phone"]) or data["phone"]
        return data


class StatusIn(BaseModel):
    status: Literal["ACTIVE", "PAUSED"]


class BudgetIn(BaseModel):
    daily_budget: Decimal = Field(gt=0, le=Decimal("100000"), decimal_places=2)


class AdSetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    external_id: str
    name: str
    status: str | None
    effective_status: str | None
    daily_budget: Decimal | None
    lifetime_budget: Decimal | None
    optimization_goal: str | None
    targeting: dict[str, Any]


class AdOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    external_id: str
    adset_external_id: str
    name: str
    status: str | None
    effective_status: str | None
    thumbnail_url: str | None


class CampaignOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    external_id: str
    name: str
    objective: str | None
    status: str | None
    effective_status: str | None
    daily_budget: Decimal | None
    lifetime_budget: Decimal | None
    start_time: datetime | None
    stop_time: datetime | None
    created_time: datetime | None
    created_in_crm: bool
    synced_at: datetime | None


class StatusOut(CampaignOut):
    """Resposta do ativar/pausar: inclui os problemas que a Meta apontou (se houver)."""

    issues: list[str] = []


class CampaignRow(CampaignOut):
    adsets: int = 0
    ads: int = 0
    spend: Decimal = Decimal(0)
    impressions: int = 0
    link_clicks: int = 0
    leads: int = 0
    messages: int = 0


class PlacementsIn(BaseModel):
    # None = automático (Advantage+); lista = só essas redes.
    platforms: (
        list[Literal["facebook", "instagram", "messenger", "audience_network", "threads"]] | None
    ) = Field(default=None, min_length=1)


class AdSetCopyIn(BaseModel):
    platform: Literal["facebook", "instagram"]
    # Vazio: a cópia fica com o mesmo orçamento do original.
    daily_budget: Decimal | None = None


class PlatformDelivery(BaseModel):
    platform: str
    label: str
    spend: Decimal
    impressions: int
    reach: int
    clicks: int


class CampaignCreatedOut(CampaignOut):
    # Ajustes que o CRM fez para a Meta aceitar o anúncio (ex.: sem a versão vertical).
    warnings: list[str] = []


class CampaignDetail(CampaignOut):
    adsets: list[AdSetOut]
    ads: list[AdOut]


class PreviewOut(BaseModel):
    format: str
    label: str
    url: str | None = None  # iframe oficial da Meta (facebook.com)
    error: str | None = None


class PostIn(BaseModel):
    caption: str = Field(default="", max_length=5000)
    media_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    channels: list[Platform] = Field(min_length=1)
    # draft: só salva · schedule: publica em `scheduled_at` · publish: publica agora
    action: Literal["draft", "schedule", "publish"] = "draft"
    scheduled_at: datetime | None = None


class PostUpdate(PostIn):
    channels: list[Platform] = Field(default_factory=list)


class PostOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    caption: str
    media_ids: list[str]
    channels: list[str]
    status: str
    scheduled_at: datetime | None
    published_at: datetime | None
    permalinks: dict[str, str]
    errors: dict[str, str]
    metrics: dict[str, Any]
    metrics_at: datetime | None
    created_at: datetime
    media: list[MediaOut] = []
    studio: dict[str, Any] | None = None  # posts do Estúdio: pilar, formato e textos das artes


# --- Pixel e Conversions API ------------------------------------------------------------------


class PixelSettingsIn(BaseModel):
    pixel_id: str | None = Field(default=None, pattern=r"^\d+$", max_length=40)
    pixel_name: str | None = Field(default=None, max_length=200)
    capi_enabled: bool = False
    capi_test_code: str | None = Field(default=None, max_length=40)


class PixelCreateIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)


class CapiEventOut(BaseModel):
    event_name: str
    status: str
    created_at: datetime
    sent_at: datetime | None = None
    last_error: str | None = None
    contact_id: uuid.UUID | None = None


class PixelOut(BaseModel):
    pixel_id: str | None = None
    pixel_name: str | None = None
    capi_enabled: bool = False
    capi_test_code: str | None = None
    snippet: str | None = None
    pending: int = 0
    sent: int = 0
    failed: int = 0
    last_sent_at: datetime | None = None
    recent: list[CapiEventOut] = []


# --- Públicos ---------------------------------------------------------------------------------


class AudienceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    external_id: str
    name: str
    kind: str
    subtype: str | None = None
    description: str | None = None
    size_lower: int | None = None
    size_upper: int | None = None
    delivery_status: str | None = None
    source: dict[str, Any] = {}
    created_in_crm: bool = False
    last_upload_at: datetime | None = None
    last_upload_count: int | None = None
    synced_at: datetime | None = None


class AudienceIn(BaseModel):
    """Criar público. `kind` define quais campos valem:
    page/instagram/website: event + retention_days (+ url_contains no site);
    customer_list: tag_id (vazio = todos os contatos); lookalike: origin_id + ratio_pct."""

    kind: Literal["page", "instagram", "website", "customer_list", "lookalike"]
    name: str = Field(min_length=3, max_length=200)
    event: str | None = Field(default=None, max_length=60)
    retention_days: int = Field(default=60, ge=1, le=365)
    url_contains: str = Field(default="", max_length=200)
    tag_id: uuid.UUID | None = None
    origin_id: str | None = Field(default=None, pattern=r"^\d+$", max_length=40)
    ratio_pct: int = Field(default=1, ge=1, le=10)


# --- Contas de marketing (clientes de tráfego) -------------------------------------------


class AccountAlert(BaseModel):
    code: str
    message: str


class AccountOut(BaseModel):
    id: uuid.UUID
    name: str
    is_house: bool
    company_id: uuid.UUID | None = None
    notes: str | None = None
    archived: bool = False
    report_link: bool = False
    connected: bool = False
    ad_account_name: str | None = None
    page_name: str | None = None
    ig_username: str | None = None
    last_sync_at: datetime | None = None
    spend: Decimal = Decimal(0)
    impressions: int = 0
    link_clicks: int = 0
    leads: int = 0
    messages: int = 0
    cost_per_lead: Decimal | None = None
    cost_per_message: Decimal | None = None
    active_campaigns: int = 0
    client_leads: int = 0
    monthly_fee: Decimal | None = None  # MRR dos contratos ativos da empresa (gestão)
    alerts: list[AccountAlert] = []


class AccountIn(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    company_id: uuid.UUID | None = None


class AccountUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    archived: bool | None = None


class ReportLinkOut(BaseModel):
    url: str


class ClientLeadOut(BaseModel):
    id: str
    created_at: datetime
    campaign_id: str | None = None
    name: str | None = None
    email: str | None = None
    phone: str | None = None
    city: str | None = None
    message: str | None = None
    utm_campaign: str | None = None
    utm_source: str | None = None


# --- Estúdio de conteúdo ---------------------------------------------------------------------

HexColor = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]
TimeHHMM = Annotated[str, Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]
PostChannel = Literal["facebook", "instagram"]


class ContentProfileIn(BaseModel):
    brand_name: str = Field(default="", max_length=120)
    handle: str = Field(default="", max_length=60)
    about: str = Field(default="", max_length=3000)
    audience: str = Field(default="", max_length=2000)
    offer: str = Field(default="", max_length=2000)
    pillars: list[Annotated[str, Field(min_length=1, max_length=120)]] = Field(
        default_factory=list, max_length=12
    )
    tone: str = Field(default="", max_length=300)
    cta: str = Field(default="", max_length=300)
    instructions: str = Field(default="", max_length=3000)
    color_bg: HexColor = "#FFFFFF"
    color_fg: HexColor = "#111827"
    color_accent: HexColor = "#2563EB"
    channels: list[PostChannel] = Field(default_factory=lambda: ["facebook", "instagram"])  # type: ignore[arg-type]
    post_times: list[TimeHHMM] = Field(default_factory=lambda: ["09:00", "18:30"], max_length=8)


class ContentProfileOut(ContentProfileIn):
    saved: bool = False
    ai_configured: bool = False


class StudioSlide(BaseModel):
    title: str = Field(default="", max_length=200)
    body: str = Field(default="", max_length=600)


class StudioGenerateIn(BaseModel):
    count: int = Field(default=6, ge=1, le=12)
    format: Literal["mix", "card", "carousel"] = "mix"
    pillar: str | None = Field(default=None, max_length=120)
    theme: str | None = Field(default=None, max_length=500)


class StudioPostUpdate(BaseModel):
    caption: str = Field(default="", max_length=5000)
    slides: list[StudioSlide] = Field(min_length=1, max_length=8)
    channels: list[PostChannel] = Field(default_factory=list)


class StudioScheduleIn(BaseModel):
    post_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)
    start_date: date | None = None
    times: list[TimeHHMM] = Field(default_factory=list, max_length=8)
    weekdays: list[int] = Field(default_factory=list, max_length=7)  # 0 = segunda
