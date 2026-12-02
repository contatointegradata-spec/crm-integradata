import uuid
from typing import Any

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.errors import AppError
from app.modules.audit.service import record_audit
from app.modules.auth.deps import get_current_user, require_session_admin
from app.modules.auth.models import User
from app.modules.capture.router import _client_ip, _get_limiter
from app.modules.forms import service
from app.modules.forms.models import Form
from app.modules.forms.schemas import FormIn, FormOut, FormUpdate, SubmitOut

router = APIRouter(prefix="/forms", tags=["forms"])


def _out(form: Form) -> FormOut:
    out = FormOut.model_validate(form)
    out.page_url = service.page_url(form.slug)
    out.script_url = service.script_url(form.slug)
    out.embed_html = service.embed_html(form.slug)
    return out


# --- Público (sem login) -----------------------------------------------------------------

# A página do formulário precisa poder ser exibida dentro de outros sites (iframe).
FRAME_HEADERS = {
    "Content-Security-Policy": "frame-ancestors *",
    "Cache-Control": "public, max-age=60",
}


@router.get("/public/{slug}", response_class=HTMLResponse, include_in_schema=False)
async def public_page(slug: str, db: AsyncSession = Depends(get_db)) -> HTMLResponse:
    form = await service.get_public_form(db, slug)
    return HTMLResponse(service.render_page(form), headers=FRAME_HEADERS)


@router.get("/public/{slug}/embed.js", include_in_schema=False)
async def public_script(slug: str, db: AsyncSession = Depends(get_db)) -> Response:
    form = await service.get_public_form(db, slug)
    return Response(
        service.render_script(form),
        media_type="application/javascript; charset=utf-8",
        headers={"Cache-Control": "public, max-age=300", "Access-Control-Allow-Origin": "*"},
    )


@router.post("/public/{slug}/submit", response_model=SubmitOut, summary="Enviar formulário")
async def public_submit(
    slug: str, request: Request, db: AsyncSession = Depends(get_db)
) -> SubmitOut:
    ip = _client_ip(request)
    limiter, key = _get_limiter(), f"form:{slug}:{ip}"
    if limiter.is_blocked(key):
        raise AppError(429, "rate_limited", "Muitos envios em pouco tempo. Tente em instantes.")
    limiter.hit(key)
    try:
        data: Any = await request.json()
    except ValueError as exc:
        raise AppError(400, "invalid_json", "Envio inválido.") from exc
    if not isinstance(data, dict):
        raise AppError(400, "invalid_json", "Envio inválido.")
    form = await service.get_public_form(db, slug)
    return SubmitOut(**await service.submit(db, form, data, ip=ip))


# --- Cadastro (login) ----------------------------------------------------------------------


@router.get("", response_model=list[FormOut], summary="Listar formulários")
async def list_forms(
    db: AsyncSession = Depends(get_db), _: User = Depends(get_current_user)
) -> list[FormOut]:
    return [_out(f) for f in await service.list_forms(db)]


@router.post("", response_model=FormOut, status_code=201, summary="Criar formulário")
async def create_form(
    data: FormIn, db: AsyncSession = Depends(get_db), user: User = Depends(require_session_admin)
) -> FormOut:
    form = await service.create_form(db, data)
    await record_audit(db, action="form.created", actor=user, entity_type="form", entity_id=form.id)
    await db.commit()
    return _out(form)


@router.patch("/{form_id}", response_model=FormOut, summary="Editar formulário")
async def update_form(
    form_id: uuid.UUID,
    data: FormUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_session_admin),
) -> FormOut:
    form = await service.get_form(db, form_id)
    await service.update_form(db, form, data)
    await record_audit(
        db,
        action="form.updated",
        actor=user,
        entity_type="form",
        entity_id=form.id,
        changes={"fields": sorted(data.model_dump(exclude_unset=True))},
    )
    await db.commit()
    return _out(form)


@router.delete("/{form_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Excluir")
async def delete_form(
    form_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_session_admin),
) -> Response:
    form = await service.get_form(db, form_id)
    await record_audit(
        db,
        action="form.deleted",
        actor=user,
        entity_type="form",
        entity_id=form.id,
        changes={"slug": form.slug},
    )
    await db.delete(form)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
