"""Conexão com o Google (Configurações > Integrações) e a agenda usada pelo agente do WhatsApp."""

import logging
from datetime import date

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.errors import AppError
from app.modules.audit.service import record_audit
from app.modules.auth.deps import get_current_user, require_session_admin
from app.modules.auth.models import User
from app.modules.google import client, service
from app.modules.google.schemas import ClientIn, EventOut, MeetingIn, MeetingOut, Slot, StatusOut

logger = logging.getLogger("app.google")
router = APIRouter(tags=["google"])
SETTINGS_PAGE = "/configuracoes?secao=integracoes"


@router.get("/google/status", response_model=StatusOut, summary="Conexão com o Google")
async def google_status(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> StatusOut:
    conn = await service.get_connection(db)
    connected = service.is_connected(conn)
    creds, source = await service.oauth_client(db)
    return StatusOut(
        configured=creds is not None,
        client_source=source,
        client_id=creds[0] if creds else None,
        connected=connected,
        email=conn.email if conn and connected else None,
        status=conn.status if conn and connected else None,
        last_error=conn.last_error if conn and connected else None,
        connected_at=conn.connected_at if conn and connected else None,
        redirect_uri=client.redirect_uri(),
    )


@router.put("/google/client", response_model=StatusOut, summary="Salvar o cliente OAuth do Google")
async def save_client(
    data: ClientIn, db: AsyncSession = Depends(get_db), user: User = Depends(require_session_admin)
) -> StatusOut:
    conn = await service.save_client(db, data.client_id, data.client_secret)
    await record_audit(
        db, action="google.client_saved", actor=user, entity_type="google", entity_id=conn.id
    )
    await db.commit()
    return await google_status(db, user)


@router.post("/google/oauth/start", summary="Começar a conexão (devolve a URL do Google)")
async def oauth_start(
    db: AsyncSession = Depends(get_db), user: User = Depends(require_session_admin)
) -> dict[str, str]:
    creds = await service.require_client(db)
    return {"url": client.authorize_url(service.make_state(user), creds)}


@router.get("/google/oauth/callback", include_in_schema=False)
async def oauth_callback(
    state: str = "",
    code: str = "",
    error: str = "",
    db: AsyncSession = Depends(get_db),
) -> RedirectResponse:
    """O Google redireciona o navegador para cá; voltamos para a tela com o resultado."""
    if error or not code:
        return RedirectResponse(f"{SETTINGS_PAGE}&google=cancelado", status_code=303)
    try:
        user_id = service.check_state(state)
        conn = await service.connect(db, code, user_id)
        await record_audit(db, action="google.connected", entity_type="google", entity_id=conn.id)
        await db.commit()
    except AppError as exc:
        logger.warning("conexão com o Google falhou", extra={"error": exc.message})
        return RedirectResponse(f"{SETTINGS_PAGE}&google=erro", status_code=303)
    return RedirectResponse(f"{SETTINGS_PAGE}&google=ok", status_code=303)


@router.delete(
    "/google/connection", status_code=status.HTTP_204_NO_CONTENT, summary="Desconectar o Google"
)
async def disconnect(
    db: AsyncSession = Depends(get_db), user: User = Depends(require_session_admin)
) -> Response:
    await service.disconnect(db)
    await record_audit(db, action="google.disconnected", actor=user, entity_type="google")
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/calendar/availability", response_model=list[Slot], summary="Horários livres")
async def availability(
    day: date | None = Query(default=None, alias="date"),
    duration: int | None = Query(default=None, ge=15, le=240),
    days: int = Query(default=3, ge=1, le=10),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[Slot]:
    slots = await service.availability(db, day=day, duration_min=duration, days=days)
    await db.commit()  # guarda o status da conexão, se mudou
    return [Slot(**s) for s in slots]


@router.post("/calendar/meetings", response_model=MeetingOut, status_code=201, summary="Agendar")
async def create_meeting(
    data: MeetingIn, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> MeetingOut:
    result = await service.create_meeting(
        db,
        phone=data.phone,
        start=data.start,
        actor=user,
        duration_min=data.duration_min,
        topic=data.topic,
        email=data.email,
        name=data.name,
    )
    await record_audit(
        db,
        action="meeting.created",
        actor=user,
        entity_type="opportunity",
        entity_id=result["opportunity_id"],
        changes={"start": result["start"]},
    )
    await db.commit()
    return MeetingOut(**result)


@router.get("/calendar/today", response_model=list[EventOut], summary="Agenda de hoje")
async def today(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> list[EventOut]:
    try:
        events = await service.today_events(db)
    except AppError:
        events = []  # a tela Hoje não pode quebrar por causa do Google
    await db.commit()
    return [EventOut(**e) for e in events]
