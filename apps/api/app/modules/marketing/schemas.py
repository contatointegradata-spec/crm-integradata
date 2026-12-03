import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field


class ConnectIn(BaseModel):
    access_token: str = Field(min_length=20, max_length=1000)
    app_secret: str | None = Field(default=None, min_length=8, max_length=200)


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

Goal = Literal[
    "whatsapp",
    "leads",
    "traffic",
    "awareness",
    "page_likes",
    "messenger",
    "instagram_direct",
    "instagram_profile",
    "post_engagement",
]
Platform = Literal["facebook", "instagram"]
BOTH_PLATFORMS: tuple[Platform, Platform] = ("facebook", "instagram")
Cta = Literal["LEARN_MORE", "SIGN_UP", "CONTACT_US", "GET_QUOTE", "SHOP_NOW", "BOOK_TRAVEL"]


class MediaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    width: int
    height: int
    url: str = ""
    instagram_ok: bool = True


class CityIn(BaseModel):
    key: str = Field(min_length=1, max_length=40)
    name: str = Field(max_length=200)
    radius_km: int = Field(default=15, ge=1, le=80)


class CampaignWizardIn(BaseModel):
    name: str = Field(min_length=3, max_length=200)
    goal: Goal
    daily_budget: Decimal = Field(gt=0, le=Decimal("100000"), decimal_places=2)
    cities: list[CityIn] = Field(default_factory=list, max_length=20)
    age_min: int = Field(default=18, ge=18, le=65)
    age_max: int = Field(default=65, ge=18, le=65)
    platforms: list[Platform] = Field(default_factory=lambda: list(BOTH_PLATFORMS), min_length=1)
    start_time: datetime | None = None
    end_time: datetime | None = None
    # Imagem e texto: obrigatórios, exceto ao turbinar (usa a publicação existente, `post_id`).
    media_id: uuid.UUID | None = None
    post_id: uuid.UUID | None = None
    primary_text: str = Field(default="", max_length=2000)
    headline: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=255)
    link: AnyHttpUrl | None = None
    cta: Cta | None = None
    lead_form_id: str | None = Field(default=None, pattern=r"^\d+$")

    def spec(self) -> dict[str, Any]:
        data = self.model_dump(mode="json", exclude={"media_id", "post_id"})
        for key in ("start_time", "end_time"):
            if data.get(key) is None:
                data.pop(key, None)
        data["daily_budget"] = str(self.daily_budget)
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


class CampaignRow(CampaignOut):
    adsets: int = 0
    ads: int = 0
    spend: Decimal = Decimal(0)
    impressions: int = 0
    link_clicks: int = 0
    leads: int = 0
    messages: int = 0


class CampaignDetail(CampaignOut):
    adsets: list[AdSetOut]
    ads: list[AdOut]


class PreviewOut(BaseModel):
    format: str
    label: str
    html: str | None = None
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
