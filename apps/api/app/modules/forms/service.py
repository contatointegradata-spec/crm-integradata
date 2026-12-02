"""Formulários embutíveis: cadastro, página pública (iframe), script de embed e envio."""

import html
import json
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.modules.capture import service as capture_service
from app.modules.capture.models import CaptureSource
from app.modules.capture.service import SLUG_RE
from app.modules.forms.models import Form
from app.modules.forms.schemas import FormIn, FormUpdate

DEFAULT_FIELDS: list[dict[str, Any]] = [
    {"key": "name", "label": "Nome", "required": True},
    {"key": "phone", "label": "WhatsApp", "required": True, "placeholder": "(34) 99999-0000"},
    {"key": "email", "label": "E-mail", "required": False},
    {"key": "message", "label": "Como podemos ajudar?", "required": False},
]
HONEYPOT = "website"  # campo invisível: robôs preenchem, pessoas não
TRACKING_KEYS = ("utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content")

# CSS/JS da página e do embed ficam em arquivos próprios (assets/), lidos uma vez.
_ASSETS = {
    name: (Path(__file__).parent / "assets" / name).read_text(encoding="utf-8")
    for name in ("form.css", "form.js", "embed.js")
}


def _base() -> str:
    return get_settings().public_url.rstrip("/") + "/api/v1/forms/public"


def page_url(slug: str) -> str:
    return f"{_base()}/{slug}"


def script_url(slug: str) -> str:
    return f"{_base()}/{slug}/embed.js"


def embed_html(slug: str) -> str:
    return f'<div data-crm-form="{slug}"></div>\n<script src="{script_url(slug)}" async></script>'


# --- Cadastro ------------------------------------------------------------------------------


async def list_forms(db: AsyncSession) -> list[Form]:
    return list((await db.execute(select(Form).order_by(Form.name))).scalars())


async def get_form(db: AsyncSession, form_id: uuid.UUID) -> Form:
    form = await db.get(Form, form_id)
    if not form:
        raise AppError(404, "not_found", "Formulário não encontrado.")
    return form


async def get_public_form(db: AsyncSession, slug: str) -> Form:
    form = await db.scalar(select(Form).where(Form.slug == slug))
    if not form or not form.is_active or form.source_id is None:
        raise AppError(404, "not_found", "Formulário não encontrado ou desativado.")
    return form


async def _check_source(db: AsyncSession, source_id: uuid.UUID | None) -> None:
    if source_id and not await db.get(CaptureSource, source_id):
        raise AppError(422, "invalid_source", "Fonte de captura não encontrada.")


def _check_fields(fields: list[dict[str, Any]]) -> None:
    keys = [f["key"] for f in fields]
    if len(keys) != len(set(keys)):
        raise AppError(422, "invalid_fields", "Cada campo só pode aparecer uma vez.")
    if "name" not in keys:
        raise AppError(422, "invalid_fields", "O formulário precisa do campo Nome.")
    if "email" not in keys and "phone" not in keys:
        raise AppError(422, "invalid_fields", "Inclua pelo menos E-mail ou WhatsApp.")
    for f in fields:
        if f["key"] == "name":
            f["required"] = True


async def create_form(db: AsyncSession, data: FormIn) -> Form:
    slug = data.slug.strip().lower()
    if not SLUG_RE.match(slug):
        raise AppError(422, "invalid_slug", "Use só letras minúsculas, números e hífen.")
    if await db.scalar(select(Form.id).where(Form.slug == slug)):
        raise AppError(409, "slug_taken", "Já existe um formulário com este identificador.")
    await _check_source(db, data.source_id)
    values = data.model_dump(mode="json", exclude={"slug"}, exclude_none=True)
    values["source_id"] = data.source_id
    values.setdefault("fields", [dict(f) for f in DEFAULT_FIELDS])
    _check_fields(values["fields"])
    form = Form(slug=slug, submissions=0, is_active=True, **values)
    db.add(form)
    await db.flush()
    await db.refresh(form, ["source"])
    return form


async def update_form(db: AsyncSession, form: Form, data: FormUpdate) -> None:
    values = data.model_dump(mode="json", exclude_unset=True)
    if "source_id" in values:
        values["source_id"] = data.source_id
        await _check_source(db, data.source_id)
    for key in ("name", "fields", "submit_label", "success_message", "accent_color", "is_active"):
        if key in values and values[key] is None:
            values.pop(key)
    if "fields" in values:
        _check_fields(values["fields"])
    for key, value in values.items():
        setattr(form, key, value)
    await db.flush()
    await db.refresh(form, ["source"])


# --- Envio público ------------------------------------------------------------------------


def _clean(value: Any, limit: int) -> str:
    return str(value).strip()[:limit] if value is not None else ""


async def submit(
    db: AsyncSession, form: Form, data: dict[str, Any], *, ip: str | None
) -> dict[str, Any]:
    """Valida o envio e entrega para a captura da fonte. Devolve o corpo da resposta."""
    done = {"ok": True, "message": form.success_message, "redirect_url": form.redirect_url}
    if _clean(data.get(HONEYPOT), 10):
        return done  # robô: finge que deu certo e não grava nada

    missing = [
        f["label"]
        for f in form.fields
        if f.get("required") and not _clean(data.get(f["key"]), 5000)
    ]
    if missing:
        raise AppError(422, "missing_fields", "Preencha: " + ", ".join(missing) + ".")

    keys = {f["key"] for f in form.fields}
    payload: dict[str, Any] = {k: _clean(data.get(k), 5000) for k in keys if data.get(k)}
    for k in TRACKING_KEYS:
        if v := _clean(data.get(k), 200):
            payload[k] = v
    for k in ("page", "referrer"):
        if v := _clean(data.get(k), 500):
            payload[k] = v
    payload["form"] = form.slug

    source = await db.get(CaptureSource, form.source_id) if form.source_id else None
    if source is None or not source.is_active:
        raise AppError(503, "form_unavailable", "Formulário temporariamente indisponível.")

    submission_id = _clean(data.get("_id"), 80)
    idem = f"form:{form.slug}:{submission_id}" if submission_id else None
    form_id = form.id
    _, replayed = await capture_service.ingest(db, source, payload, idempotency_key=idem, ip=ip)
    if not replayed:
        fresh = await get_form(db, form_id)
        fresh.submissions += 1
        fresh.last_submission_at = datetime.now(UTC)
        await db.commit()
    return done


# --- Página pública e script ---------------------------------------------------------------


def render_page(form: Form) -> str:
    """HTML autônomo do formulário, sem dependências externas (carrega rápido e não rastreia)."""
    e = html.escape
    accent = form.accent_color if re.fullmatch(r"#[0-9a-fA-F]{6}", form.accent_color) else "#111827"
    rows = []
    for f in form.fields:
        key, label = f["key"], e(f["label"])
        req = " required" if f.get("required") else ""
        star = ' <span aria-hidden="true">*</span>' if f.get("required") else ""
        ph = f' placeholder="{e(f["placeholder"])}"' if f.get("placeholder") else ""
        if key == "message":
            control = f'<textarea id="f-{key}" name="{key}" rows="4"{ph}{req}></textarea>'
        elif key == "business_type" and f.get("options"):
            opts = "".join(f"<option>{e(o)}</option>" for o in f["options"])
            control = (
                f'<select id="f-{key}" name="{key}"{req}><option value="">Selecione</option>'
                f"{opts}</select>"
            )
        else:
            kind = {"email": "email", "phone": "tel"}.get(key, "text")
            auto = {"name": "name", "email": "email", "phone": "tel", "company": "organization"}
            ac = f' autocomplete="{auto[key]}"' if key in auto else ""
            control = f'<input id="f-{key}" name="{key}" type="{kind}"{ac}{ph}{req}>'
        rows.append(f'<label for="f-{key}">{label}{star}</label>{control}')
    title = f"<h1>{e(form.title)}</h1>" if form.title else ""
    desc = f"<p class=d>{e(form.description)}</p>" if form.description else ""
    config = json.dumps({"submit": f"{_base()}/{form.slug}/submit", "slug": form.slug})
    css = _ASSETS["form.css"].replace("__ACCENT__", accent)
    script = _ASSETS["form.js"].replace("__CONFIG__", config)
    return (
        '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta name="robots" content="noindex">'
        f"<title>{e(form.title or form.name)}</title><style>{css}</style></head><body>"
        f'{title}{desc}<form id="crm-form" novalidate>{"".join(rows)}'
        '<div class="hp" aria-hidden="true"><label for="f-hp">Não preencha</label>'
        f'<input id="f-hp" name="{HONEYPOT}" tabindex="-1" autocomplete="off"></div>'
        f'<button type="submit">{e(form.submit_label)}</button>'
        '<p class="msg err" id="crm-err" role="alert" hidden></p></form>'
        f"<script>{script}</script></body></html>"
    )


def render_script(form: Form) -> str:
    """Script de embed: troca `<div data-crm-form="slug">` por um iframe que se ajusta à altura."""
    config = json.dumps({"page": page_url(form.slug), "slug": form.slug})
    return _ASSETS["embed.js"].replace("__CONFIG__", config)
