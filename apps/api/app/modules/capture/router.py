import logging
import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import AppError
from app.core.pagination import Page
from app.core.rate_limit import SlidingWindowLimiter
from app.modules.audit.service import record_audit
from app.modules.auth.deps import get_current_user, require_session_admin
from app.modules.auth.models import User
from app.modules.capture import service
from app.modules.capture.models import CaptureEvent, CaptureSource
from app.modules.capture.schemas import (
    CaptureResult,
    EventOut,
    RefOut,
    SourceIn,
    SourceOut,
    SourceUpdate,
    SourceWithToken,
)
from app.modules.contacts.models import Contact
from app.modules.webhooks.service import kick_if_needed

logger = logging.getLogger("app.capture")
router = APIRouter(prefix="/capture", tags=["capture"])

_limiter: SlidingWindowLimiter | None = None


def _get_limiter() -> SlidingWindowLimiter:
    global _limiter
    if _limiter is None:
        _limiter = SlidingWindowLimiter(get_settings().capture_rate_limit, 60)
    return _limiter


def _source_out(source: CaptureSource) -> SourceOut:
    out = SourceOut.model_validate(source)
    out.webhook_url = service.webhook_url(source.slug)
    return out


def _result(event: CaptureEvent, replayed: bool = False) -> CaptureResult:
    return CaptureResult(
        ok=event.status != "error",
        event_id=event.id,
        status=event.status,
        replayed=replayed,
        contact_id=event.contact_id,
        opportunity_id=event.opportunity_id,
        task_id=event.task_id,
    )


def _client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for", "")
    return forwarded.split(",")[0].strip() or (request.client.host if request.client else None)


# --- Webhook público -------------------------------------------------------------------


@router.post(
    "/webhook/{slug}",
    response_model=CaptureResult,
    status_code=201,
    summary="Receber um lead (n8n, site, formulários)",
    description=(
        "Autenticação: header `X-Capture-Token: <token da fonte>` (ou `Authorization: Bearer`). "
        "Idempotência: header `Idempotency-Key` ou campo `external_id`. "
        "Campos: `name`/`nome`, `email`, `phone`/`whatsapp`/`telefone`, `company`/`empresa`, "
        "`business_type`, `message`/`mensagem`, `utm_*`, `page`, `referrer`."
    ),
)
async def receive_lead(
    slug: str, request: Request, response: Response, db: AsyncSession = Depends(get_db)
) -> CaptureResult:
    ip = _client_ip(request)
    limiter, key = _get_limiter(), f"{slug}:{ip}"
    if limiter.is_blocked(key):
        raise AppError(
            429,
            "rate_limited",
            "Muitos envios em pouco tempo. Tente de novo em instantes.",
            details={"retry_after": limiter.retry_after(key)},
        )
    limiter.hit(key)

    token = request.headers.get("x-capture-token")
    if not token:
        scheme, _, value = request.headers.get("authorization", "").partition(" ")
        token = value.strip() if scheme.lower() == "bearer" else None
    source = await service.authenticate_source(db, slug, token)

    try:
        payload: Any = await request.json()
    except ValueError as exc:
        raise AppError(400, "invalid_json", "Envie um objeto JSON.") from exc
    if not isinstance(payload, dict):
        raise AppError(400, "invalid_json", "Envie um objeto JSON.")

    key_value = request.headers.get("idempotency-key") or payload.get("external_id")
    idem = str(key_value).strip()[:200] if key_value else None

    existing = await service.find_event(db, source.slug, idem)
    if existing is not None and existing.status != "error":
        response.status_code = status.HTTP_200_OK
        return _result(existing, replayed=True)

    source_id, existing_id = source.id, existing.id if existing else None
    try:
        event = await service.process(
            db, source, payload, idempotency_key=idem, ip=ip, event=existing
        )
        await db.commit()
    except IntegrityError:
        # Dois envios simultâneos com a mesma chave: o outro venceu, devolve o dele.
        await db.rollback()
        winner = await service.find_event(db, slug, idem)
        if winner is None:
            raise
        response.status_code = status.HTTP_200_OK
        return _result(winner, replayed=True)
    except Exception as exc:
        await db.rollback()
        message = exc.message if isinstance(exc, AppError) else "Erro inesperado ao processar."
        if not isinstance(exc, AppError):
            logger.exception("falha na captura", extra={"source": slug})
        source = await service.get_source(db, source_id)
        event = await service.record_error(
            db,
            source=source,
            payload=payload,
            idempotency_key=idem,
            ip=ip,
            message=message,
            event_id=existing_id,
        )
        await db.commit()
        raise AppError(
            exc.status_code if isinstance(exc, AppError) and exc.status_code < 500 else 422,
            "capture_failed",
            message,
            details={"event_id": str(event.id)},
        ) from exc

    await kick_if_needed(db)
    return _result(event)


# --- Fontes (admin) ---------------------------------------------------------------------


@router.get("/sources", response_model=list[SourceOut], summary="Listar fontes de captura")
async def list_sources(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> list[SourceOut]:
    return [_source_out(s) for s in await service.list_sources(db)]


@router.post("/sources", response_model=SourceWithToken, status_code=201, summary="Criar fonte")
async def create_source(
    data: SourceIn, db: AsyncSession = Depends(get_db), user: User = Depends(require_session_admin)
) -> SourceWithToken:
    source, token = await service.create_source(db, data)
    await record_audit(
        db,
        action="capture_source.created",
        actor=user,
        entity_type="capture_source",
        entity_id=source.id,
    )
    await db.commit()
    return SourceWithToken.model_validate({**_source_out(source).model_dump(), "token": token})


@router.patch("/sources/{source_id}", response_model=SourceOut, summary="Editar regras da fonte")
async def update_source(
    source_id: uuid.UUID,
    data: SourceUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_session_admin),
) -> SourceOut:
    source = await service.get_source(db, source_id)
    await service.update_source(db, source, data)
    await record_audit(
        db,
        action="capture_source.updated",
        actor=user,
        entity_type="capture_source",
        entity_id=source.id,
    )
    await db.commit()
    return _source_out(source)


@router.post(
    "/sources/{source_id}/rotate-token", response_model=SourceWithToken, summary="Gerar novo token"
)
async def rotate_token(
    source_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_session_admin),
) -> SourceWithToken:
    source = await service.get_source(db, source_id)
    token = await service.rotate_token(db, source)
    await record_audit(
        db,
        action="capture_source.token_rotated",
        actor=user,
        entity_type="capture_source",
        entity_id=source.id,
    )
    await db.commit()
    return SourceWithToken.model_validate({**_source_out(source).model_dump(), "token": token})


@router.delete(
    "/sources/{source_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Excluir fonte"
)
async def delete_source(
    source_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_session_admin),
) -> Response:
    source = await service.get_source(db, source_id)
    await db.delete(source)  # o log de capturas fica (source_id vira NULL, o slug continua)
    await record_audit(
        db,
        action="capture_source.deleted",
        actor=user,
        entity_type="capture_source",
        entity_id=source_id,
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --- Log de capturas --------------------------------------------------------------------


async def _with_contacts(db: AsyncSession, events: list[CaptureEvent]) -> list[EventOut]:
    ids = {e.contact_id for e in events if e.contact_id}
    names: dict[uuid.UUID, str] = {}
    if ids:
        rows = await db.execute(select(Contact.id, Contact.name).where(Contact.id.in_(ids)))
        names = {row.id: row.name for row in rows}
    result = []
    for e in events:
        out = EventOut.model_validate(e)
        if e.contact_id and e.contact_id in names:
            out.contact = RefOut(id=e.contact_id, name=names[e.contact_id])
        result.append(out)
    return result


@router.get("/events", response_model=Page[EventOut], summary="Log de capturas")
async def list_events(
    source_id: uuid.UUID | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    cursor: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    _: User = Depends(get_current_user),
) -> Page[EventOut]:
    rows, next_cursor = await service.list_events(
        db, source_id=source_id, status=status_filter, cursor=cursor, limit=limit
    )
    return Page[EventOut](items=await _with_contacts(db, rows), next_cursor=next_cursor)


@router.post(
    "/events/{event_id}/reprocess", response_model=EventOut, summary="Reprocessar captura com erro"
)
async def reprocess_event(
    event_id: uuid.UUID, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)
) -> EventOut:
    event = await service.get_event(db, event_id)
    if event.status != "error":
        raise AppError(409, "already_processed", "Esta captura já foi processada.")
    if event.source_id is None:
        raise AppError(409, "source_deleted", "A fonte desta captura foi excluída.")
    source = await service.get_source(db, event.source_id)
    try:
        await service.process(
            db,
            source,
            event.payload,
            idempotency_key=event.idempotency_key,
            ip=event.ip,
            event=event,
        )
        await db.commit()
    except AppError as exc:
        await db.rollback()
        event = await service.get_event(db, event_id)
        event.error = exc.message
        await db.commit()
        raise
    await kick_if_needed(db)
    return (await _with_contacts(db, [event]))[0]
