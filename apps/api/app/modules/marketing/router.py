"""Rotas do módulo Marketing (Meta)."""

import json
import logging
from datetime import date, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response, status
from fastapi.responses import PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.core.config import get_settings
from app.core.crypto import decrypt
from app.core.db import get_db
from app.core.errors import AppError
from app.modules.audit.service import record_audit
from app.modules.auth.deps import get_current_user, require_session_admin
from app.modules.auth.models import User
from app.modules.marketing import service
from app.modules.marketing.meta import client as meta_client
from app.modules.marketing.schemas import (
    AssetsIn,
    ConnectIn,
    ConnectionOut,
    OptionsOut,
    Permission,
    SummaryOut,
    SyncOut,
)

logger = logging.getLogger("app.marketing")
router = APIRouter(prefix="/marketing", tags=["marketing"])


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
    conn, found = await service.connect(db, data.access_token.strip(), data.app_secret)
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
    conn = await service.get_connection(db)
    if (
        conn is None
        or params.get("hub.mode") != "subscribe"
        or params.get("hub.verify_token") != conn.verify_token
    ):
        raise AppError(403, "forbidden", "Token de verificação inválido.")
    return PlainTextResponse(params.get("hub.challenge", ""))


@router.post("/meta/webhook", include_in_schema=False)
async def receive_webhook(request: Request, db: AsyncSession = Depends(get_db)) -> Response:
    """Eventos da Meta (hoje: `leadgen`). Assinatura X-Hub-Signature-256 com o App Secret."""
    conn = await service.get_connection(db)
    body = await request.body()
    if conn is None or not conn.app_secret_enc:
        raise AppError(409, "meta_not_connected", "Meta não conectada (ou sem App Secret).")
    if not service.check_signature(
        decrypt(conn.app_secret_enc), body, request.headers.get("x-hub-signature-256")
    ):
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
            try:
                await service.handle_leadgen(db, change.get("value") or {})
            except AppError as exc:
                # Falha ao buscar o lead (token, limite): 5xx faz a Meta tentar de novo (até 36 h).
                failed += 1
                logger.warning("lead da Meta não processado", extra={"error": exc.message})
    if failed:
        return Response(status_code=status.HTTP_503_SERVICE_UNAVAILABLE)
    return Response(status_code=status.HTTP_200_OK)
