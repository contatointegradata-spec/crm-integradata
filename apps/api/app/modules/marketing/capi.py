"""Pixel da Meta e Conversions API (CAPI): o CRM conta para a Meta o que virou resultado.

Por quê: anúncios de Leads e Vendas otimizam pelo que a Meta enxerga. Um lead que vira cliente
dentro do CRM é invisível para ela, a não ser que o CRM avise. Com a CAPI ligada:

| Evento do CRM                              | Evento enviado à Meta |
|--------------------------------------------|-----------------------|
| `lead.captured` (site, formulário, Lead Ads)| `Lead`                |
| `lead.qualified` (etapa Qualificado)       | `QualifiedLead`       |
| `opportunity.stage_changed` → ganho        | `Purchase` (valor)    |

Como funciona (mesmo padrão dos webhooks de saída, nada se perde):
1. `on_event()` é chamado por `emit_event` dentro da transação e só grava uma linha pendente
   em `meta_capi_events`, com os dados pessoais já em SHA-256 (exigência da Meta).
2. O worker (`send_capi`, todo minuto) envia em lotes para `POST /{pixel_id}/events` e
   tenta de novo com espera crescente se a Meta falhar.

LGPD: contatos com `consent_status = "opt_out"` nunca são enviados. Só vão hashes (e-mail,
telefone, nome, cidade, UF, país, id do contato) — a Meta não recebe os dados em texto.
Quando o lead veio do Lead Ads, vai também o `lead_id` da Meta (integração "leads de conversão").
"""

import hashlib
import logging
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.text import fold
from app.modules.capture.models import CaptureEvent
from app.modules.contacts.models import Contact
from app.modules.marketing import accounts
from app.modules.marketing.models import MetaCapiEvent, MetaConnection, MetaLeadEvent
from app.modules.marketing.service import client_for, house_connection, require_connection

logger = logging.getLogger("app.marketing.capi")

BATCH = 100
MAX_ATTEMPTS = 8
EVENT_SOURCE = "CRM Integradata"


def sha256(value: str | None) -> str | None:
    value = (value or "").strip().lower()
    return hashlib.sha256(value.encode()).hexdigest() if value else None


def snippet(pixel_id: str) -> str:
    """Código base do pixel para colar no <head> do site (o mesmo do Gerenciador de Eventos)."""
    return (
        "<!-- Meta Pixel -->\n"
        "<script>\n"
        "!function(f,b,e,v,n,t,s){if(f.fbq)return;n=f.fbq=function(){n.callMethod?\n"
        "n.callMethod.apply(n,arguments):n.queue.push(arguments)};if(!f._fbq)f._fbq=n;\n"
        "n.push=n;n.loaded=!0;n.version='2.0';n.queue=[];t=b.createElement(e);t.async=!0;\n"
        "t.src=v;s=b.getElementsByTagName(e)[0];s.parentNode.insertBefore(t,s)}(window,\n"
        "document,'script','https://connect.facebook.net/en_US/fbevents.js');\n"
        f"fbq('init', '{pixel_id}');\n"
        "fbq('track', 'PageView');\n"
        "</script>\n"
        '<noscript><img height="1" width="1" style="display:none"\n'
        f'src="https://www.facebook.com/tr?id={pixel_id}&ev=PageView&noscript=1"/></noscript>\n'
        "<!-- Fim do Meta Pixel -->"
    )


# --- Pixel -----------------------------------------------------------------------------------


async def list_pixels(
    db: AsyncSession, *, transport: httpx.AsyncBaseTransport | None = None
) -> list[dict[str, Any]]:
    conn = await require_connection(db, ads=True)
    async with client_for(conn, transport) as client:
        return [
            {
                "id": str(p["id"]),
                "name": p.get("name"),
                "last_fired_time": p.get("last_fired_time"),
                "is_unavailable": bool(p.get("is_unavailable")),
            }
            async for p in client.paginate(
                f"{conn.ad_account_id}/adspixels",
                {"fields": "id,name,last_fired_time,is_unavailable"},
            )
        ]


async def create_pixel(
    db: AsyncSession, name: str, *, transport: httpx.AsyncBaseTransport | None = None
) -> MetaConnection:
    conn = await require_connection(db, ads=True)
    async with client_for(conn, transport) as client:
        res = await client.post(f"{conn.ad_account_id}/adspixels", {"name": name})
    if not res.get("id"):
        raise AppError(502, "meta_pixel", "A Meta não devolveu o ID do pixel.")
    conn.pixel_id, conn.pixel_name = str(res["id"]), name
    await db.flush()
    return conn


async def update_settings(
    db: AsyncSession,
    *,
    pixel_id: str | None,
    pixel_name: str | None,
    capi_enabled: bool,
    capi_test_code: str | None,
) -> MetaConnection:
    conn = await require_connection(db, ads=True)
    if capi_enabled and not (await accounts.current_account(db)).is_house:
        raise AppError(
            409,
            "house_only",
            "A Conversions API do CRM só vale para a Integradata (o funil é dela).",
        )
    conn.pixel_id = pixel_id or None
    conn.pixel_name = pixel_name if pixel_id else None
    conn.capi_enabled = bool(capi_enabled and pixel_id)
    conn.capi_test_code = (capi_test_code or "").strip() or None
    await db.flush()
    return conn


async def stats(db: AsyncSession) -> dict[str, Any]:
    counts = dict(
        (
            await db.execute(
                select(MetaCapiEvent.status, func.count()).group_by(MetaCapiEvent.status)
            )
        )
        .tuples()
        .all()
    )
    recent = (
        await db.execute(select(MetaCapiEvent).order_by(MetaCapiEvent.created_at.desc()).limit(10))
    ).scalars()
    return {
        "pending": counts.get("pending", 0),
        "sent": counts.get("sent", 0),
        "failed": counts.get("failed", 0),
        "last_sent_at": await db.scalar(select(func.max(MetaCapiEvent.sent_at))),
        "recent": [
            {
                "event_name": e.event_name,
                "status": e.status,
                "created_at": e.created_at,
                "sent_at": e.sent_at,
                "last_error": e.last_error,
                "contact_id": e.contact_id,
            }
            for e in recent
        ],
    }


# --- Enfileirar ------------------------------------------------------------------------------


def _user_data(contact: dict[str, Any], lead_id: str | None) -> dict[str, Any]:
    name = fold(contact.get("name") or "").split()
    phones = [p["phone"] if isinstance(p, dict) else p for p in contact.get("phones") or []]
    data: dict[str, Any] = {
        "em": [h for h in (sha256(e) for e in contact.get("emails") or []) if h],
        # Telefone: só dígitos, com DDI (E.164 sem o "+").
        "ph": [h for h in (sha256(p.lstrip("+")) for p in phones) if h],
        "fn": sha256(name[0]) if name else None,
        "ln": sha256(name[-1]) if len(name) > 1 else None,
        "ct": sha256(fold(contact.get("city") or "").replace(" ", "")),
        "st": sha256(contact.get("state")),
        "country": sha256("br"),
        "external_id": sha256(str(contact.get("id") or "")),
    }
    if lead_id:
        data["lead_id"] = int(lead_id) if lead_id.isdigit() else lead_id
    return {k: v for k, v in data.items() if v}


async def _lead_id(db: AsyncSession, contact_id: uuid.UUID) -> str | None:
    """ID do lead na Meta, se o contato chegou pelo Lead Ads."""
    return await db.scalar(
        select(MetaLeadEvent.leadgen_id)
        .join(CaptureEvent, CaptureEvent.id == MetaLeadEvent.capture_event_id)
        .where(CaptureEvent.contact_id == contact_id)
        .order_by(MetaLeadEvent.created_at)
        .limit(1)
    )


def _mapping(event: str, data: dict[str, Any]) -> tuple[str, str, dict[str, Any]] | None:
    """(evento da Meta, chave para não duplicar, custom_data) ou None se não interessa."""
    base = {"lead_event_source": EVENT_SOURCE, "event_source": "crm"}
    if not (data.get("contact") or {}).get("id"):
        return None
    if event == "lead.captured":
        return "Lead", f"lead:{data['contact']['id']}", base
    if event == "lead.qualified":
        return "QualifiedLead", f"qualified:{data['contact']['id']}", base
    if event == "opportunity.stage_changed":
        stage, previous = data.get("stage") or {}, data.get("previous_stage") or {}
        if stage.get("kind") == "won" and previous.get("kind") != "won" and data.get("id"):
            value = Decimal(str(data.get("value") or 0)) or Decimal(str(data.get("mrr") or 0))
            return (
                "Purchase",
                f"purchase:{data['id']}",
                {**base, "value": float(value), "currency": "BRL"},
            )
    return None


async def on_event(db: AsyncSession, event: str, data: dict[str, Any]) -> bool:
    """Chamado por `emit_event`. Só grava na fila (o envio é no worker)."""
    mapped = _mapping(event, data)
    if mapped is None:
        return False
    conn = await house_connection(db)  # o funil do CRM é da Integradata
    if conn is None or not conn.capi_enabled or not conn.pixel_id:
        return False
    event_name, key, custom = mapped
    contact = data["contact"]
    contact_id = uuid.UUID(str(contact["id"]))
    row = await db.get(Contact, contact_id)
    if row is None or row.consent_status == "opt_out":
        return False
    event_id = f"crm:{key}"
    if await db.scalar(select(MetaCapiEvent.id).where(MetaCapiEvent.event_id == event_id)):
        return False
    now = datetime.now(UTC)
    db.add(
        MetaCapiEvent(
            event_name=event_name,
            event_id=event_id,
            contact_id=contact_id,
            status="pending",
            attempts=0,
            next_attempt_at=now,
            payload={
                "event_name": event_name,
                "event_time": int(now.timestamp()),
                "event_id": event_id,
                "action_source": "system_generated",
                "user_data": _user_data(contact, await _lead_id(db, contact_id)),
                "custom_data": custom,
            },
        )
    )
    await db.flush()
    return True


# --- Enviar ----------------------------------------------------------------------------------


async def send_pending(
    db: AsyncSession, *, transport: httpx.AsyncBaseTransport | None = None
) -> dict[str, int]:
    conn = await house_connection(db)
    if conn is None or not conn.pixel_id:
        return {}
    now = datetime.now(UTC)
    rows = list(
        (
            await db.execute(
                select(MetaCapiEvent)
                .where(MetaCapiEvent.status == "pending", MetaCapiEvent.next_attempt_at <= now)
                .order_by(MetaCapiEvent.created_at)
                .limit(BATCH)
            )
        ).scalars()
    )
    if not rows:
        return {}
    params: dict[str, Any] = {"data": [r.payload for r in rows]}
    if conn.capi_test_code:
        params["test_event_code"] = conn.capi_test_code
    try:
        async with client_for(conn, transport) as client:
            res = await client.post(f"{conn.pixel_id}/events", params)
    except AppError as exc:
        for row in rows:
            row.attempts += 1
            row.last_error = exc.message[:500]
            if row.attempts >= MAX_ATTEMPTS:
                row.status = "failed"
            else:
                row.next_attempt_at = now + timedelta(minutes=2**row.attempts)
        await db.flush()
        logger.warning("Conversions API falhou", extra={"error": exc.message, "events": len(rows)})
        return {"failed": len(rows)}
    for row in rows:
        row.status, row.sent_at, row.last_error = "sent", now, None
        row.attempts += 1
    await db.flush()
    return {"sent": len(rows), "received": int(res.get("events_received") or 0)}


async def send_test_event(
    db: AsyncSession, *, transport: httpx.AsyncBaseTransport | None = None
) -> dict[str, Any]:
    """Evento de teste (aparece em Gerenciador de Eventos > Testar eventos)."""
    await accounts.require_house(db, "A Conversions API do CRM só vale para a Integradata.")
    conn = await require_connection(db, ads=True)
    if not conn.pixel_id:
        raise AppError(409, "no_pixel", "Escolha o pixel primeiro.")
    if not conn.capi_test_code:
        raise AppError(
            422, "test_code_required", "Cole o código de teste do Gerenciador de Eventos."
        )
    now = int(datetime.now(UTC).timestamp())
    payload = {
        "event_name": "Lead",
        "event_time": now,
        "event_id": f"crm:test:{now}",
        "action_source": "system_generated",
        "user_data": {"external_id": sha256("teste-crm"), "country": sha256("br")},
        "custom_data": {"lead_event_source": EVENT_SOURCE, "event_source": "crm"},
    }
    async with client_for(conn, transport) as client:
        res = await client.post(
            f"{conn.pixel_id}/events",
            {"data": [payload], "test_event_code": conn.capi_test_code},
        )
    return {"events_received": int(res.get("events_received") or 0)}
