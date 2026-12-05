"""Marketing (Meta): conexão, espelho local das campanhas e métricas diárias.

O CRM guarda uma cópia (espelho) do que existe na Meta. A tela lê do banco (rápido e sem
gastar limite da API); o worker sincroniza a cada hora e o botão "Sincronizar agora" força.
IDs da Meta são strings numéricas grandes: ficam em `external_id` (texto).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, JSONType, TimestampMixin, UUIDPkMixin
from app.modules.opportunities.models import Money


class MarketingAccount(UUIDPkMixin, TimestampMixin, Base):
    """Conta de marketing: a da Integradata ("casa") ou a de um cliente de tráfego.

    Cada conta tem a própria conexão com a Meta (conta de anúncios, Página, Instagram, pixel).
    Só vira conta quem a equipe escolher ("Gerenciar marketing" na empresa): não é automático.
    Integrações com o funil do CRM (Conversions API, lista de contatos, ROAS) só valem na casa.
    """

    __tablename__ = "marketing_accounts"

    name: Mapped[str] = mapped_column(String(200))
    is_house: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="SET NULL"), unique=True
    )
    # Link de relatório só leitura para o cliente (/api/v1/marketing/report/{token}).
    report_token: Mapped[str | None] = mapped_column(String(64), unique=True)
    notes: Mapped[str | None] = mapped_column(Text)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MetaConnection(UUIDPkMixin, TimestampMixin, Base):
    """Conexão com a Meta de uma conta de marketing (uma por conta)."""

    __tablename__ = "meta_connections"

    account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("marketing_accounts.id", ondelete="CASCADE"), unique=True
    )

    # Token do System User e App Secret, criptografados (app/core/crypto.py).
    access_token_enc: Mapped[str] = mapped_column(Text)
    app_secret_enc: Mapped[str | None] = mapped_column(Text)
    # Token que a Meta envia na verificação do webhook (Lead Ads). Gerado pelo CRM.
    verify_token: Mapped[str] = mapped_column(String(64))
    meta_user_id: Mapped[str | None] = mapped_column(String(40))
    meta_user_name: Mapped[str | None] = mapped_column(String(200))
    permissions: Mapped[list[str]] = mapped_column(JSONType, default=list)

    ad_account_id: Mapped[str | None] = mapped_column(String(40))  # "act_123..."
    ad_account_name: Mapped[str | None] = mapped_column(String(200))
    currency: Mapped[str | None] = mapped_column(String(3))
    timezone_name: Mapped[str | None] = mapped_column(String(60))
    page_id: Mapped[str | None] = mapped_column(String(40))
    page_name: Mapped[str | None] = mapped_column(String(200))
    page_token_enc: Mapped[str | None] = mapped_column(Text)
    ig_user_id: Mapped[str | None] = mapped_column(String(40))
    ig_username: Mapped[str | None] = mapped_column(String(100))
    leadgen_subscribed: Mapped[bool] = mapped_column(Boolean, default=False)
    # Pixel da conta de anúncios (metas de conversão no site e Conversions API).
    pixel_id: Mapped[str | None] = mapped_column(String(40))
    pixel_name: Mapped[str | None] = mapped_column(String(200))
    # Conversions API: o CRM envia Lead / Lead qualificado / Compra para o pixel.
    capi_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Código de teste da aba "Testar eventos" do Gerenciador de Eventos (não é segredo).
    capi_test_code: Mapped[str | None] = mapped_column(String(40))

    status: Mapped[str] = mapped_column(String(20), default="connected")  # connected | error
    last_error: Mapped[str | None] = mapped_column(Text)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MetaCampaign(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "meta_campaigns"

    external_id: Mapped[str] = mapped_column(String(40), unique=True)
    ad_account_id: Mapped[str] = mapped_column(String(40), index=True)
    name: Mapped[str] = mapped_column(String(400))
    objective: Mapped[str | None] = mapped_column(String(40))
    status: Mapped[str | None] = mapped_column(String(20))  # ACTIVE | PAUSED | ARCHIVED...
    effective_status: Mapped[str | None] = mapped_column(String(40))
    daily_budget: Mapped[Decimal | None] = mapped_column(Money)
    lifetime_budget: Mapped[Decimal | None] = mapped_column(Money)
    start_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    stop_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Criada pelo CRM (assistente) ou importada da Meta.
    created_in_crm: Mapped[bool] = mapped_column(Boolean, default=False)
    raw: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MetaAdSet(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "meta_adsets"

    external_id: Mapped[str] = mapped_column(String(40), unique=True)
    campaign_external_id: Mapped[str] = mapped_column(String(40), index=True)
    name: Mapped[str] = mapped_column(String(400))
    status: Mapped[str | None] = mapped_column(String(20))
    effective_status: Mapped[str | None] = mapped_column(String(40))
    daily_budget: Mapped[Decimal | None] = mapped_column(Money)
    lifetime_budget: Mapped[Decimal | None] = mapped_column(Money)
    optimization_goal: Mapped[str | None] = mapped_column(String(60))
    targeting: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    start_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    end_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    raw: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MetaAd(UUIDPkMixin, TimestampMixin, Base):
    __tablename__ = "meta_ads"

    external_id: Mapped[str] = mapped_column(String(40), unique=True)
    adset_external_id: Mapped[str] = mapped_column(String(40), index=True)
    campaign_external_id: Mapped[str] = mapped_column(String(40), index=True)
    name: Mapped[str] = mapped_column(String(400))
    status: Mapped[str | None] = mapped_column(String(20))
    effective_status: Mapped[str | None] = mapped_column(String(40))
    creative_id: Mapped[str | None] = mapped_column(String(40))
    thumbnail_url: Mapped[str | None] = mapped_column(Text)
    raw: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MetaInsightDaily(UUIDPkMixin, TimestampMixin, Base):
    """Métricas de um dia de uma campanha (nível campanha). Base do dashboard."""

    __tablename__ = "meta_insights_daily"
    __table_args__ = (UniqueConstraint("day", "campaign_external_id"),)

    day: Mapped[date] = mapped_column(Date, index=True)
    campaign_external_id: Mapped[str] = mapped_column(String(40), index=True)
    spend: Mapped[Decimal] = mapped_column(Money, default=Decimal(0))
    impressions: Mapped[int] = mapped_column(Integer, default=0)
    reach: Mapped[int] = mapped_column(Integer, default=0)
    clicks: Mapped[int] = mapped_column(Integer, default=0)
    link_clicks: Mapped[int] = mapped_column(Integer, default=0)
    leads: Mapped[int] = mapped_column(Integer, default=0)
    messages: Mapped[int] = mapped_column(Integer, default=0)
    frequency: Mapped[float | None] = mapped_column(Float)
    actions: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)


class MetaLeadEvent(UUIDPkMixin, TimestampMixin, Base):
    """Lead recebido pelo webhook do Lead Ads (dedup do `leadgen_id`; a Meta retenta 36 h)."""

    __tablename__ = "meta_lead_events"

    account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("marketing_accounts.id", ondelete="CASCADE"), index=True
    )

    leadgen_id: Mapped[str] = mapped_column(String(40), unique=True)
    form_id: Mapped[str | None] = mapped_column(String(40))
    ad_id: Mapped[str | None] = mapped_column(String(40))
    campaign_external_id: Mapped[str | None] = mapped_column(String(40), index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | done | error
    error: Mapped[str | None] = mapped_column(Text)
    capture_event_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("capture_events.id", ondelete="SET NULL")
    )
    # Lead de conta de cliente: não entra nos contatos da Integradata; fica aqui (nome, e-mail...).
    data: Mapped[dict[str, Any] | None] = mapped_column(JSONType)


class MediaAsset(UUIDPkMixin, TimestampMixin, Base):
    """Imagem enviada pelo CRM (sempre convertida para JPEG, que é o que o Instagram aceita).

    Fica em `MEDIA_DIR` e é servida por uma URL pública com token aleatório
    (`/api/v1/media/{token}.jpg`): a Meta baixa a imagem dessa URL ao publicar.
    """

    __tablename__ = "media_assets"

    account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("marketing_accounts.id", ondelete="CASCADE"), index=True
    )

    token: Mapped[str] = mapped_column(String(64), unique=True)
    filename: Mapped[str] = mapped_column(String(200))  # nome original (só para exibir)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    size_bytes: Mapped[int] = mapped_column(Integer)
    # Hash da imagem na conta de anúncios (adimages), quando já foi usada num anúncio.
    ad_image_hash: Mapped[str | None] = mapped_column(String(64))
    # "image" (JPEG) ou "video" (MP4, só para anúncios). Vídeo fica como {token}.mp4.
    kind: Mapped[str] = mapped_column(String(10), default="image", server_default="image")
    # ID do vídeo na conta de anúncios (advideos), quando já foi enviado à Meta.
    meta_video_id: Mapped[str | None] = mapped_column(String(40))
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL")
    )


POST_STATUSES = ("draft", "scheduled", "publishing", "published", "partial", "error")


class SocialPost(UUIDPkMixin, TimestampMixin, Base):
    """Publicação orgânica para a Página do Facebook e/ou o Instagram (agora ou agendada)."""

    __tablename__ = "social_posts"

    account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("marketing_accounts.id", ondelete="CASCADE"), index=True
    )

    caption: Mapped[str] = mapped_column(Text, default="")
    # Ordem das imagens (1 = foto; 2 a 10 = carrossel). IDs de MediaAsset.
    media_ids: Mapped[list[str]] = mapped_column(JSONType, default=list)
    channels: Mapped[list[str]] = mapped_column(JSONType, default=list)  # facebook, instagram
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fb_post_id: Mapped[str | None] = mapped_column(String(80))
    ig_media_id: Mapped[str | None] = mapped_column(String(40))
    permalinks: Mapped[dict[str, str]] = mapped_column(JSONType, default=dict)
    # Erro por canal, ex.: {"instagram": "A imagem precisa ser JPEG"}
    errors: Mapped[dict[str, str]] = mapped_column(JSONType, default=dict)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    metrics_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL")
    )
    # Posts do Estúdio de conteúdo: {"pillar", "format", "slides": [{"title", "body"}]}.
    # Guardar os textos das artes permite editar e gerar a imagem de novo.
    studio: Mapped[dict[str, Any] | None] = mapped_column(JSONType)


class ContentProfile(UUIDPkMixin, TimestampMixin, Base):
    """Perfil de marca do Estúdio de conteúdo (um por conta de marketing).

    É o "briefing" que a IA usa para escrever os posts e as cores das artes geradas.
    """

    __tablename__ = "marketing_content_profiles"

    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("marketing_accounts.id", ondelete="CASCADE"), unique=True
    )
    brand_name: Mapped[str] = mapped_column(String(120), default="")
    handle: Mapped[str] = mapped_column(String(60), default="")  # @perfil no rodapé da arte
    about: Mapped[str] = mapped_column(Text, default="")  # quem é / o que faz
    audience: Mapped[str] = mapped_column(Text, default="")  # para quem fala
    offer: Mapped[str] = mapped_column(Text, default="")  # o que vende (oferta de entrada)
    pillars: Mapped[list[str]] = mapped_column(JSONType, default=list)  # temas fixos
    tone: Mapped[str] = mapped_column(String(300), default="")
    cta: Mapped[str] = mapped_column(String(300), default="")  # chamada no fim da legenda
    instructions: Mapped[str] = mapped_column(Text, default="")  # regras extras para a IA
    color_bg: Mapped[str] = mapped_column(String(7), default="#FFFFFF")
    color_fg: Mapped[str] = mapped_column(String(7), default="#111827")
    color_accent: Mapped[str] = mapped_column(String(7), default="#2563EB")
    channels: Mapped[list[str]] = mapped_column(JSONType, default=list)
    post_times: Mapped[list[str]] = mapped_column(JSONType, default=list)  # ["09:00", "18:30"]


AUDIENCE_KINDS = ("page", "instagram", "website", "video", "customer_list", "lookalike", "other")


class MetaAudience(UUIDPkMixin, TimestampMixin, Base):
    """Público personalizado / semelhante da conta de anúncios (espelho + como foi criado).

    `source` guarda os parâmetros usados pelo CRM (ex.: {"tag_id": ..., "retention_days": 30}),
    para "Atualizar" a lista de clientes ou recriar. Públicos criados no Gerenciador aparecem
    com kind "other" depois da sincronização.
    """

    __tablename__ = "meta_audiences"

    external_id: Mapped[str] = mapped_column(String(40), unique=True)
    ad_account_id: Mapped[str] = mapped_column(String(40), index=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20), default="other")
    subtype: Mapped[str | None] = mapped_column(String(40))
    description: Mapped[str | None] = mapped_column(Text)
    size_lower: Mapped[int | None] = mapped_column(Integer)
    size_upper: Mapped[int | None] = mapped_column(Integer)
    delivery_status: Mapped[str | None] = mapped_column(String(200))
    source: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    created_in_crm: Mapped[bool] = mapped_column(Boolean, default=False)
    last_upload_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_upload_count: Mapped[int | None] = mapped_column(Integer)
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MetaCapiEvent(UUIDPkMixin, TimestampMixin, Base):
    """Fila de saída da Conversions API (mesmo padrão dos webhooks: nada se perde).

    `payload` já vai no formato da Meta, com os dados pessoais em SHA-256. `event_id` permite
    à Meta descartar duplicados (mesmo evento enviado pelo pixel do site e pelo CRM).
    """

    __tablename__ = "meta_capi_events"

    event_name: Mapped[str] = mapped_column(String(60))
    event_id: Mapped[str] = mapped_column(String(80), unique=True)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("contacts.id", ondelete="SET NULL"), index=True
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict)
    status: Mapped[str] = mapped_column(String(10), default="pending", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
