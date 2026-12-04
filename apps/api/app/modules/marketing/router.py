"""Rotas do módulo Marketing (Meta)."""

import json
import logging
import uuid
from datetime import date, timedelta
from typing import Any
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import FileResponse, PlainTextResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.core.config import get_settings
from app.core.crypto import decrypt
from app.core.db import get_db
from app.core.errors import AppError
from app.modules.audit.service import record_audit
from app.modules.auth.deps import get_current_user, require_session_admin
from app.modules.auth.models import User
from app.modules.marketing import accounts as accounts_service
from app.modules.marketing import accounts_router, avatars, service
from app.modules.marketing import audiences as audiences_service
from app.modules.marketing import billing as billing_service
from app.modules.marketing import campaigns as campaigns_service
from app.modules.marketing import capi as capi_service
from app.modules.marketing import media as media_service
from app.modules.marketing import posts as posts_service
from app.modules.marketing.goals import catalog as goals_catalog
from app.modules.marketing.meta import client as meta_client
from app.modules.marketing.models import MediaAsset, MetaConnection, SocialPost
from app.modules.marketing.schemas import (
    AdOut,
    AdSetCopyIn,
    AdSetOut,
    AssetsIn,
    AudienceIn,
    AudienceOut,
    BudgetIn,
    CampaignCreatedOut,
    CampaignDetail,
    CampaignOut,
    CampaignRow,
    CampaignWizardIn,
    ConnectIn,
    ConnectionOut,
    MediaOut,
    OptionsOut,
    Permission,
    PixelCreateIn,
    PixelOut,
    PixelSettingsIn,
    PlacementsIn,
    PlatformDelivery,
    PostIn,
    PostOut,
    PostUpdate,
    PreviewOut,
    StatusIn,
    StatusOut,
    SummaryOut,
    SyncOut,
)

logger = logging.getLogger("app.marketing")


async def account_scope(request: Request, db: AsyncSession = Depends(get_db)) -> None:
    """Conta de marketing da requisição (header `X-Marketing-Account`; padrão: Integradata).

    Fica num ContextVar: os services do módulo leem dali (ver accounts.py).
    """
    # `?account=` serve para <img>/links, que não mandam headers.
    raw = request.headers.get("x-marketing-account") or request.query_params.get("account")
    account = await accounts_service.resolve(db, raw)
    accounts_service.set_current(account.id)


router = APIRouter(prefix="/marketing", tags=["marketing"], dependencies=[Depends(account_scope)])


def webhook_url() -> str:
    return get_settings().public_url.rstrip("/") + "/api/v1/marketing/meta/webhook"


def _connection_out(conn: Any, *, admin: bool) -> ConnectionOut:
    settings = get_settings()
    if conn is None:
        return ConnectionOut(connected=False, graph_version=settings.meta_graph_version)
    granted = set(conn.permissions or [])
    return ConnectionOut(
        connected=True,
        status=conn.status,
        meta_user_name=conn.meta_user_name,
        permissions=[
            Permission(name=name, label=label, granted=name in granted)
            for name, label in service.PERMISSIONS.items()
        ],
        ad_account_id=conn.ad_account_id,
        ad_account_name=conn.ad_account_name,
        currency=conn.currency,
        page_id=conn.page_id,
        page_name=conn.page_name,
        ig_user_id=conn.ig_user_id,
        ig_username=conn.ig_username,
        leadgen_subscribed=conn.leadgen_subscribed,
        pixel_id=conn.pixel_id,
        pixel_name=conn.pixel_name,
        capi_enabled=conn.capi_enabled,
        webhook_url=webhook_url(),
        verify_token=conn.verify_token if admin else None,
        last_sync_at=conn.last_sync_at,
        last_error=conn.last_error,
        graph_version=settings.meta_graph_version,
        usage=dict(meta_client.last_usage),
    )


# --- Conexão (admin) ------------------------------------------------------------------------


@router.get("/meta/connection", response_model=ConnectionOut, summary="Estado da conexão Meta")
async def get_connection(
    db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> ConnectionOut:
    conn = await service.get_connection(db)
    return _connection_out(conn, admin=user.role == "admin")


@router.post("/meta/connect", response_model=OptionsOut, summary="Conectar (token do System User)")
async def connect(
    data: ConnectIn, db: AsyncSession = Depends(get_db), user: User = Depends(require_session_admin)
) -> OptionsOut:
    if data.use_house_token:
        # Cliente cujos ativos foram compartilhados com o Business Manager da Integradata.
        token, secret = await service.house_credentials(db)
    elif data.access_token:
        token, secret = data.access_token.strip(), data.app_secret
    else:
        raise AppError(422, "token_required", "Cole o token do System User.")
    conn, found = await service.connect(db, token, secret)
    await record_audit(
        db,
        action="marketing.meta_connected",
        actor=user,
        entity_type="meta_connection",
        entity_id=conn.id,
        changes={"meta_user": conn.meta_user_name, "permissions": conn.permissions},
    )
    await db.commit()
    return OptionsOut(ad_accounts=found["ad_accounts"], pages=found["pages"])


@router.get("/meta/options", response_model=OptionsOut, summary="Contas e Páginas disponíveis")
async def options(
    db: AsyncSession = Depends(get_db), _: User = Depends(require_session_admin)
) -> OptionsOut:
    found = await service.options(db)
    return OptionsOut(ad_accounts=found["ad_accounts"], pages=found["pages"])


@router.put("/meta/assets", response_model=ConnectionOut, summary="Escolher conta e Página")
async def select_assets(
    data: AssetsIn, db: AsyncSession = Depends(get_db), user: User = Depends(require_session_admin)
) -> ConnectionOut:
    conn = await service.select_assets(db, ad_account_id=data.ad_account_id, page_id=data.page_id)
    await record_audit(
        db,
        action="marketing.meta_assets",
        actor=user,
        entity_type="meta_connection",
        entity_id=conn.id,
        changes=data.model_dump(exclude_none=True),
    )
    await db.commit()
    return _connection_out(conn, admin=True)


@router.get("/meta/billing", summary="A conta de anúncios pode anunciar? (pagamento)")
async def meta_billing(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> dict[str, Any]:
    conn = await service.get_connection(db)
    if conn is None or not conn.ad_account_id:
        return {"ok": True, "message": "", "billing_url": None}
    async with service.client_for(conn) as client:
        return await billing_service.check(client, conn.ad_account_id)


@router.get("/meta/avatar/{kind}", summary="Foto da Página ou do Instagram (para prévias)")
async def meta_avatar(
    kind: avatars.Kind,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> Response:
    content, ctype = await avatars.avatar(db, kind)
    return Response(content, media_type=ctype, headers={"Cache-Control": "private, max-age=3600"})


@router.delete("/meta/connection", status_code=status.HTTP_204_NO_CONTENT, summary="Desconectar")
async def disconnect(
    db: AsyncSession = Depends(get_db), user: User = Depends(require_session_admin)
) -> Response:
    await service.disconnect(db)
    await record_audit(db, action="marketing.meta_disconnected", actor=user)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/meta/sync", response_model=SyncOut, summary="Sincronizar agora")
async def sync_now(
    days: int = Query(7, ge=1, le=90),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> SyncOut:
    try:
        counts = await service.sync(db, days=days)
    finally:
        await db.commit()  # grava também o status de erro da conexão
    return SyncOut(**counts)


# --- Painel ---------------------------------------------------------------------------------


@router.get("/summary", response_model=SummaryOut, summary="Painel de marketing")
async def summary(
    date_from: date | None = None,
    date_to: date | None = None,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> SummaryOut:
    date_to = date_to or today_local()
    date_from = date_from or date_to - timedelta(days=29)
    if date_from > date_to:
        raise AppError(400, "invalid_period", "A data inicial é depois da final.")
    if (date_to - date_from).days > 366:
        raise AppError(400, "invalid_period", "Escolha um período de até 1 ano.")
    return SummaryOut(**await service.summary(db, date_from, date_to))


# --- Webhook da Meta (público) -------------------------------------------------------------


@router.get("/meta/webhook", include_in_schema=False)
async def verify_webhook(request: Request, db: AsyncSession = Depends(get_db)) -> Response:
    """Verificação do webhook: a Meta manda hub.challenge e espera receber de volta."""
    params = request.query_params
    tokens = set((await db.execute(select(MetaConnection.verify_token))).scalars())
    if params.get("hub.mode") != "subscribe" or params.get("hub.verify_token") not in tokens:
        raise AppError(403, "forbidden", "Token de verificação inválido.")
    return PlainTextResponse(params.get("hub.challenge", ""))


@router.post("/meta/webhook", include_in_schema=False)
async def receive_webhook(request: Request, db: AsyncSession = Depends(get_db)) -> Response:
    """Eventos da Meta (hoje: `leadgen`). Assinatura X-Hub-Signature-256 com o App Secret."""
    body = await request.body()
    # Um app da Meta pode servir várias contas (Integradata e clientes): vale qualquer App Secret
    # salvo. O lead vai para a conta dona da Página (service.handle_leadgen).
    secrets_ = {
        decrypt(enc)
        for enc in (await db.execute(select(MetaConnection.app_secret_enc))).scalars()
        if enc
    }
    if not secrets_:
        raise AppError(409, "meta_not_connected", "Meta não conectada (ou sem App Secret).")
    header = request.headers.get("x-hub-signature-256")
    if not any(service.check_signature(secret, body, header) for secret in secrets_):
        raise AppError(401, "invalid_signature", "Assinatura inválida.")
    try:
        payload = json.loads(body)
    except ValueError as exc:
        raise AppError(400, "invalid_json", "JSON inválido.") from exc

    failed = 0
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            if change.get("field") != "leadgen":
                continue
            value = {**(change.get("value") or {})}
            value.setdefault("page_id", entry.get("id"))
            try:
                await service.handle_leadgen(db, value)
            except AppError as exc:
                # Falha ao buscar o lead (token, limite): 5xx faz a Meta tentar de novo (até 36 h).
                failed += 1
                logger.warning("lead da Meta não processado", extra={"error": exc.message})
    if failed:
        return Response(status_code=status.HTTP_503_SERVICE_UNAVAILABLE)
    return Response(status_code=status.HTTP_200_OK)


# --- Mídia ----------------------------------------------------------------------------------


def _media_out(asset: Any) -> MediaOut:
    out = MediaOut.model_validate(asset)
    out.url = media_service.public_url(asset)
    out.instagram_ok = media_service.instagram_ratio_ok(asset)
    return out


@router.post("/media", response_model=MediaOut, status_code=201, summary="Enviar imagem")
async def upload_media(
    request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> MediaOut:
    """Corpo = bytes do arquivo; nome no header `X-Filename`.

    Imagem (Content-Type image/*): vira JPEG. Vídeo (video/mp4 ou video/quicktime): só para
    anúncios, gravado como veio.
    """
    content_type = request.headers.get("content-type", "")
    filename = unquote(request.headers.get("x-filename", ""))
    if content_type in ("video/mp4", "video/quicktime"):
        asset = await media_service.save_video(db, request.stream(), filename, user.id)
        await db.commit()
        return _media_out(asset)
    if not content_type.startswith("image/"):
        raise AppError(
            415, "unsupported_media", "Envie uma imagem (JPG, PNG, WebP) ou um vídeo (MP4, MOV)."
        )
    data = await request.body()
    asset = await media_service.save_upload(db, data, filename or "imagem.jpg", user.id)
    await db.commit()
    return _media_out(asset)


# --- Campanhas ------------------------------------------------------------------------------


@router.get("/campaigns", response_model=list[CampaignRow], summary="Campanhas (espelho local)")
async def list_campaigns(
    days: int = Query(30, ge=1, le=365),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[CampaignRow]:
    rows = await campaigns_service.list_campaigns(db, days)
    return [
        CampaignRow(
            **CampaignOut.model_validate(r["campaign"]).model_dump(),
            **{k: v for k, v in r.items() if k != "campaign"},
        )
        for r in rows
    ]


@router.get("/campaigns/{external_id}", response_model=CampaignDetail, summary="Detalhe")
async def campaign_detail(
    external_id: str, db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> CampaignDetail:
    campaign = await campaigns_service.get_campaign(db, external_id)
    adsets, ads = await campaigns_service.children(db, campaign)
    return CampaignDetail(
        **CampaignOut.model_validate(campaign).model_dump(),
        adsets=[AdSetOut.model_validate(a) for a in adsets],
        ads=[AdOut.model_validate(a) for a in ads],
    )


@router.post(
    "/campaigns/{external_id}/status", response_model=StatusOut, summary="Ativar ou pausar"
)
async def campaign_status(
    external_id: str,
    data: StatusIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_session_admin),
) -> StatusOut:
    campaign = await campaigns_service.get_campaign(db, external_id)
    previous = campaign.status
    issues = await campaigns_service.set_status(db, campaign, data.status)
    await record_audit(
        db,
        action="marketing.campaign_status",
        actor=user,
        entity_type="meta_campaign",
        entity_id=campaign.id,
        changes={"status": {"de": previous, "para": data.status}, "name": campaign.name},
    )
    await db.commit()
    return StatusOut(**CampaignOut.model_validate(campaign).model_dump(), issues=issues)


@router.patch("/adsets/{external_id}/budget", response_model=AdSetOut, summary="Orçamento diário")
async def adset_budget(
    external_id: str,
    data: BudgetIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_session_admin),
) -> AdSetOut:
    adset = await campaigns_service.get_adset(db, external_id)
    previous = adset.daily_budget
    await campaigns_service.set_adset_budget(db, adset, data.daily_budget)
    await record_audit(
        db,
        action="marketing.adset_budget",
        actor=user,
        entity_type="meta_adset",
        entity_id=adset.id,
        changes={"daily_budget": {"de": str(previous), "para": str(data.daily_budget)}},
    )
    await db.commit()
    return AdSetOut.model_validate(adset)


@router.get(
    "/campaigns/{external_id}/platforms",
    response_model=list[PlatformDelivery],
    summary="Investimento por rede (Facebook, Instagram...)",
)
async def campaign_platforms(
    external_id: str, db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> list[PlatformDelivery]:
    campaign = await campaigns_service.get_campaign(db, external_id)
    rows = await campaigns_service.delivery_by_platform(db, campaign)
    return [PlatformDelivery(**r) for r in rows]


@router.put(
    "/adsets/{external_id}/placements", response_model=AdSetOut, summary="Onde o anúncio aparece"
)
async def adset_placements(
    external_id: str,
    data: PlacementsIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_session_admin),
) -> AdSetOut:
    adset = await campaigns_service.get_adset(db, external_id)
    previous = campaigns_service.placements_of(adset.targeting or {})
    platforms: list[str] | None = [str(p) for p in data.platforms] if data.platforms else None
    await campaigns_service.set_adset_placements(db, adset, platforms)
    await record_audit(
        db,
        action="marketing.adset_placements",
        actor=user,
        entity_type="meta_adset",
        entity_id=adset.id,
        changes={"platforms": {"de": previous or "auto", "para": data.platforms or "auto"}},
    )
    await db.commit()
    return AdSetOut.model_validate(adset)


@router.post(
    "/adsets/{external_id}/copy",
    response_model=CampaignDetail,
    summary="Duplicar o conjunto para uma rede só",
)
async def adset_copy(
    external_id: str,
    data: AdSetCopyIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_session_admin),
) -> CampaignDetail:
    adset = await campaigns_service.get_adset(db, external_id)
    new_id = await campaigns_service.copy_adset_for(db, adset, data.platform, data.daily_budget)
    await record_audit(
        db,
        action="marketing.adset_copied",
        actor=user,
        entity_type="meta_adset",
        entity_id=adset.id,
        changes={"copia": new_id, "rede": data.platform, "orcamento": str(data.daily_budget)},
    )
    await db.commit()
    campaign = await campaigns_service.get_campaign(db, adset.campaign_external_id)
    adsets, ads = await campaigns_service.children(db, campaign)
    return CampaignDetail(
        **CampaignOut.model_validate(campaign).model_dump(),
        adsets=[AdSetOut.model_validate(a) for a in adsets],
        ads=[AdOut.model_validate(a) for a in ads],
    )


@router.get("/geo", summary="Buscar cidades para o público")
async def geo_search(
    q: str = Query(min_length=2, max_length=80),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    return await campaigns_service.search_cities(db, q)


@router.get("/lead-forms", summary="Formulários de cadastro (Lead Ads) da Página")
async def lead_forms(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> list[dict[str, Any]]:
    return await campaigns_service.lead_forms(db)


async def _media(db: AsyncSession, media_id: uuid.UUID | None, kind: str | None = None) -> Any:
    asset = await db.get(MediaAsset, media_id) if media_id else None
    if asset is None or (kind and asset.kind != kind):
        return None
    if asset.account_id not in (None, await accounts_service.current_account_id(db)):
        return None  # mídia de outro cliente
    return asset


async def _wizard_media(db: AsyncSession, data: CampaignWizardIn) -> dict[str, Any]:
    """Arquivos do criativo: {"asset": imagem|vídeo, "cover": capa, "carousel": [imagens]}."""
    if data.goal == "post_engagement":
        return {}  # turbinar: o anúncio é a própria publicação
    if data.media_ids:
        carousel = [await _media(db, m, "image") for m in data.media_ids]
        if any(a is None for a in carousel):
            raise AppError(422, "invalid_media", "Uma das imagens do carrossel não foi encontrada.")
        return {"carousel": carousel}
    asset = await _media(db, data.media_id)
    if asset is None:
        raise AppError(422, "invalid_media", "Escolha a imagem ou o vídeo do anúncio.")
    out = {"asset": asset, "cover": await _media(db, data.cover_id, "image")}
    if data.vertical_media_id:
        vertical = await _media(db, data.vertical_media_id, asset.kind)
        if vertical is None:
            raise AppError(
                422,
                "invalid_vertical",
                "A versão vertical precisa ser do mesmo tipo da mídia do feed (imagem com "
                "imagem, vídeo com vídeo).",
            )
        out["vertical"] = vertical
    return out


async def _wizard_spec(
    db: AsyncSession, data: CampaignWizardIn, media: dict[str, Any]
) -> dict[str, Any]:
    spec = data.spec()
    asset = media.get("asset")
    spec["_creative_kind"] = (
        "carousel" if media.get("carousel") else (asset.kind if asset is not None else None)
    )
    if data.goal == "post_engagement":
        post = await _get_post(db, data.post_id) if data.post_id else None
        if post is None or not post.fb_post_id:
            raise AppError(
                422, "post_required", "Escolha uma publicação já feita na Página do Facebook."
            )
        spec["object_story_id"] = post.fb_post_id
    return spec


@router.get("/goals", summary="Catálogo de objetivos, metas de desempenho e posicionamentos")
async def goal_catalog(_: User = Depends(get_current_user)) -> dict[str, Any]:
    return goals_catalog()


@router.get("/interests", summary="Buscar interesses para o público detalhado")
async def interest_search(
    q: str = Query(min_length=2, max_length=80),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    return await campaigns_service.search_interests(db, q)


@router.post("/campaigns/preview", response_model=list[PreviewOut], summary="Prévia do anúncio")
async def campaign_preview(
    data: CampaignWizardIn,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_session_admin),
) -> list[PreviewOut]:
    media = await _wizard_media(db, data)
    spec = await _wizard_spec(db, data, media)
    previews = await campaigns_service.preview(db, spec, media)
    await db.commit()  # guarda o hash da imagem na conta de anúncios
    return [PreviewOut(**p) for p in previews]


@router.post(
    "/campaigns",
    response_model=CampaignCreatedOut,
    status_code=201,
    summary="Criar campanha (pausada)",
)
async def create_campaign(
    data: CampaignWizardIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_session_admin),
) -> CampaignCreatedOut:
    media = await _wizard_media(db, data)
    spec = await _wizard_spec(db, data, media)
    campaign = await campaigns_service.create_from_wizard(db, spec, media)
    await record_audit(
        db,
        action="marketing.campaign_created",
        actor=user,
        entity_type="meta_campaign",
        entity_id=campaign.id,
        changes={
            "name": campaign.name,
            "goal": data.goal,
            "optimization": spec.get("optimization"),
            "budget_type": data.budget_type,
            "daily_budget": spec.get("daily_budget"),
            "lifetime_budget": spec.get("lifetime_budget"),
            "external_id": campaign.external_id,
            "vertical": bool(data.vertical_media_id),
            "cta": data.cta,
        },
    )
    await db.commit()
    return CampaignCreatedOut(
        **CampaignOut.model_validate(campaign).model_dump(),
        warnings=list(spec.get("_warnings") or []),
    )


# --- Pixel e Conversions API ----------------------------------------------------------------


async def _pixel_out(db: AsyncSession) -> PixelOut:
    conn = await service.get_connection(db)
    stats = await capi_service.stats(db)
    if conn is None:
        return PixelOut(**stats)
    return PixelOut(
        pixel_id=conn.pixel_id,
        pixel_name=conn.pixel_name,
        capi_enabled=conn.capi_enabled,
        capi_test_code=conn.capi_test_code,
        snippet=capi_service.snippet(conn.pixel_id) if conn.pixel_id else None,
        **stats,
    )


@router.get("/pixel", response_model=PixelOut, summary="Pixel escolhido e fila da Conversions API")
async def pixel_settings(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> PixelOut:
    return await _pixel_out(db)


@router.get("/pixels", summary="Pixels da conta de anúncios")
async def list_pixels(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> list[dict[str, Any]]:
    return await capi_service.list_pixels(db)


@router.post("/pixels", response_model=PixelOut, status_code=201, summary="Criar pixel")
async def create_pixel(
    data: PixelCreateIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_session_admin),
) -> PixelOut:
    conn = await capi_service.create_pixel(db, data.name)
    await record_audit(
        db,
        action="marketing.pixel_created",
        actor=user,
        entity_type="meta_connection",
        entity_id=conn.id,
        changes={"pixel_id": conn.pixel_id, "name": data.name},
    )
    await db.commit()
    return await _pixel_out(db)


@router.put("/pixel", response_model=PixelOut, summary="Escolher pixel e ligar a Conversions API")
async def update_pixel(
    data: PixelSettingsIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_session_admin),
) -> PixelOut:
    conn = await capi_service.update_settings(
        db,
        pixel_id=data.pixel_id,
        pixel_name=data.pixel_name,
        capi_enabled=data.capi_enabled,
        capi_test_code=data.capi_test_code,
    )
    await record_audit(
        db,
        action="marketing.pixel_updated",
        actor=user,
        entity_type="meta_connection",
        entity_id=conn.id,
        changes={"pixel_id": conn.pixel_id, "capi_enabled": conn.capi_enabled},
    )
    await db.commit()
    return await _pixel_out(db)


@router.post("/pixel/test", summary="Enviar evento de teste para a Conversions API")
async def pixel_test(
    db: AsyncSession = Depends(get_db), _: User = Depends(require_session_admin)
) -> dict[str, Any]:
    return await capi_service.send_test_event(db)


# --- Públicos ----------------------------------------------------------------------------------


@router.get("/audiences", response_model=list[AudienceOut], summary="Públicos (espelho local)")
async def list_audiences(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> list[AudienceOut]:
    return [AudienceOut.model_validate(a) for a in await audiences_service.list_audiences(db)]


@router.get("/audiences/options", summary="Tipos de interação e períodos dos públicos")
async def audience_options(_: User = Depends(get_current_user)) -> dict[str, Any]:
    return audiences_service.options()


@router.post("/audiences/sync", response_model=list[AudienceOut], summary="Sincronizar públicos")
async def sync_audiences(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> list[AudienceOut]:
    rows = await audiences_service.sync(db)
    await db.commit()
    return [AudienceOut.model_validate(a) for a in rows]


@router.post("/audiences", response_model=AudienceOut, status_code=201, summary="Criar público")
async def create_audience(
    data: AudienceIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_session_admin),
) -> AudienceOut:
    if data.kind == "customer_list":
        audience = await audiences_service.create_customer_list(
            db, name=data.name, tag_id=data.tag_id
        )
    elif data.kind == "lookalike":
        if not data.origin_id:
            raise AppError(422, "origin_required", "Escolha o público de origem.")
        audience = await audiences_service.create_lookalike(
            db, name=data.name, origin_id=data.origin_id, ratio_pct=data.ratio_pct
        )
    else:
        audience = await audiences_service.create_engagement(
            db,
            kind=data.kind,
            name=data.name,
            event=data.event or "",
            retention_days=data.retention_days,
            url_contains=data.url_contains,
        )
    await record_audit(
        db,
        action="marketing.audience_created",
        actor=user,
        entity_type="meta_audience",
        entity_id=audience.id,
        changes={"name": audience.name, "kind": audience.kind, "external_id": audience.external_id},
    )
    await db.commit()
    return AudienceOut.model_validate(audience)


@router.post(
    "/audiences/{external_id}/upload",
    response_model=AudienceOut,
    summary="Reenviar os contatos do CRM para a lista",
)
async def upload_audience(
    external_id: str,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_session_admin),
) -> AudienceOut:
    audience = await audiences_service.get_audience(db, external_id)
    if audience.kind != "customer_list" or not audience.created_in_crm:
        raise AppError(422, "not_customer_list", "Só listas de clientes criadas pelo CRM.")
    await audiences_service.upload_customers(db, audience)
    await db.commit()
    return AudienceOut.model_validate(audience)


@router.delete(
    "/audiences/{external_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Excluir público"
)
async def delete_audience(
    external_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_session_admin),
) -> Response:
    audience = await audiences_service.get_audience(db, external_id)
    await record_audit(
        db,
        action="marketing.audience_deleted",
        actor=user,
        entity_type="meta_audience",
        entity_id=audience.id,
        changes={"name": audience.name},
    )
    await audiences_service.delete(db, audience)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Publicações ----------------------------------------------------------------------------


async def _post_out(db: AsyncSession, post: SocialPost) -> PostOut:
    out = PostOut.model_validate(post)
    assets = []
    for raw in post.media_ids or []:
        asset = await db.get(MediaAsset, uuid.UUID(raw))
        if asset is not None:
            assets.append(_media_out(asset))
    out.media = assets
    return out


async def _get_post(db: AsyncSession, post_id: uuid.UUID) -> SocialPost:
    post = await db.get(SocialPost, post_id)
    if post is None or post.account_id not in (
        None,
        await accounts_service.current_account_id(db),
    ):
        raise AppError(404, "not_found", "Publicação não encontrada.")
    return post


async def _apply_action(db: AsyncSession, post: SocialPost, data: PostIn) -> None:
    await posts_service.validate(db, post.caption, post.media_ids, post.channels)
    if data.action == "schedule":
        if not posts_service.scheduled_in_future(data.scheduled_at):
            raise AppError(422, "invalid_schedule", "Escolha um horário no futuro.")
        post.status, post.scheduled_at = "scheduled", data.scheduled_at
    elif data.action == "publish":
        post.scheduled_at = None
        await posts_service.publish(db, post)
    else:
        post.status, post.scheduled_at = "draft", None


@router.get("/posts", response_model=list[PostOut], summary="Publicações")
async def list_posts(
    status_: str | None = Query(None, alias="status"),
    limit: int = Query(100, ge=1, le=300),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[PostOut]:
    stmt = (
        select(SocialPost)
        .where(SocialPost.account_id == await accounts_service.current_account_id(db))
        .order_by(SocialPost.created_at.desc())
        .limit(limit)
    )
    if status_:
        stmt = stmt.where(SocialPost.status == status_)
    return [await _post_out(db, p) for p in (await db.execute(stmt)).scalars()]


@router.post("/posts", response_model=PostOut, status_code=201, summary="Nova publicação")
async def create_post(
    data: PostIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> PostOut:
    post = SocialPost(
        caption=data.caption,
        media_ids=[str(m) for m in data.media_ids],
        channels=list(dict.fromkeys(data.channels)),
        status="draft",
        permalinks={},
        errors={},
        metrics={},
        created_by_id=user.id,
        account_id=await accounts_service.current_account_id(db),
    )
    db.add(post)
    await db.flush()
    await _apply_action(db, post, data)
    await record_audit(
        db,
        action=f"marketing.post_{data.action}",
        actor=user,
        entity_type="social_post",
        entity_id=post.id,
        changes={"channels": post.channels, "status": post.status},
    )
    await db.commit()
    return await _post_out(db, post)


@router.patch("/posts/{post_id}", response_model=PostOut, summary="Editar / agendar / publicar")
async def update_post(
    post_id: uuid.UUID,
    data: PostUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PostOut:
    post = await _get_post(db, post_id)
    if post.status in ("published", "publishing"):
        raise AppError(409, "already_published", "Publicação já enviada não pode ser editada.")
    if post.status in ("draft", "scheduled", "error"):
        post.caption = data.caption
        post.media_ids = [str(m) for m in data.media_ids]
        if data.channels:
            post.channels = list(dict.fromkeys(data.channels))
    await _apply_action(db, post, data)
    await record_audit(
        db,
        action=f"marketing.post_{data.action}",
        actor=user,
        entity_type="social_post",
        entity_id=post.id,
        changes={"status": post.status},
    )
    await db.commit()
    return await _post_out(db, post)


@router.delete("/posts/{post_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Excluir")
async def delete_post(
    post_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> Response:
    post = await _get_post(db, post_id)
    if post.status in ("published", "partial", "publishing"):
        raise AppError(
            409, "already_published", "Já foi publicada: apague direto no Facebook/Instagram."
        )
    await record_audit(
        db,
        action="marketing.post_deleted",
        actor=user,
        entity_type="social_post",
        entity_id=post.id,
    )
    await db.delete(post)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/posts/{post_id}/metrics", response_model=PostOut, summary="Atualizar métricas")
async def post_metrics(
    post_id: uuid.UUID, db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> PostOut:
    post = await _get_post(db, post_id)
    await posts_service.refresh_metrics(db, post)
    await db.commit()
    return await _post_out(db, post)


# --- Imagens públicas (a Meta baixa daqui) ---------------------------------------------------

media_router = APIRouter(prefix="/media", tags=["marketing"])


@media_router.get("/{token}.{ext}", include_in_schema=False)
async def public_media(token: str, ext: str, db: AsyncSession = Depends(get_db)) -> Response:
    asset = await db.scalar(select(MediaAsset).where(MediaAsset.token == token))
    kind = {"jpg": "image", "mp4": "video"}.get(ext)
    path = media_service.file_path(asset) if asset and asset.kind == kind else None
    if asset is None or path is None or not path.exists():
        raise AppError(404, "not_found", "Arquivo não encontrado.")
    return FileResponse(
        path,
        media_type="video/mp4" if kind == "video" else "image/jpeg",
        headers={"Cache-Control": "public, max-age=86400"},
    )


# Contas de marketing (clientes de tráfego), relatório e link público.
router.include_router(accounts_router.router)
