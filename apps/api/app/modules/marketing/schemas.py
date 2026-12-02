from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field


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
