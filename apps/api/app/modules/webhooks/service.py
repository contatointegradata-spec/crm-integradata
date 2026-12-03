"""Webhooks de saída: o CRM avisa sistemas externos (n8n) quando algo acontece.

Fluxo:
1. Um service chama `emit_event(db, "opportunity.stage_changed", dados)` dentro da mesma
   transação da mudança. Para cada destino ativo que assina o evento nasce uma
   `WebhookDelivery` pendente (se a transação for desfeita, a entrega some junto).
2. Depois do commit, o router chama `kick_if_needed(db)`, que enfileira o job
   `deliver_webhooks` no worker (ARQ). O worker também roda esse job a cada minuto,
   então nada se perde se o Redis estiver fora no momento do commit.
3. `deliver()` envia o JSON com `X-CRM-Signature: sha256=<hmac>` e, se falhar, agenda a
   próxima tentativa com espera crescente (backoff) até desistir.
"""

import asyncio
import hashlib
import hmac
import ipaddress
import json
import logging
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from urllib.parse import urlsplit

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import generate_token
from app.modules.auth.models import User
from app.modules.contacts.models import Contact
from app.modules.opportunities.models import Opportunity
from app.modules.pipelines.models import Pipeline, Stage
from app.modules.webhooks.models import WebhookDelivery, WebhookEndpoint

logger = logging.getLogger("app.webhooks")

# Espera antes de cada nova tentativa (a 1ª é imediata). Depois da última, desiste.
BACKOFF = (
    timedelta(minutes=1),
    timedelta(minutes=5),
    timedelta(minutes=15),
    timedelta(hours=1),
    timedelta(hours=4),
)
MAX_ATTEMPTS = len(BACKOFF) + 1
USER_AGENT = "CRM-Integradata-Webhooks/1.0"


class UnsafeUrlError(Exception):
    """URL de destino proibida (rede interna, esquema inválido...). Não adianta tentar de novo."""


# --- Montagem dos dados dos eventos ----------------------------------------------------


def _json_default(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)  # dinheiro como string decimal, igual ao resto da API
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    raise TypeError(f"Tipo não serializável: {type(value).__name__}")


def _jsonable(data: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = json.loads(json.dumps(data, default=_json_default))
    return result


def _url(path: str) -> str:
    return get_settings().public_url.rstrip("/") + path


async def contact_data(db: AsyncSession, contact: Contact) -> dict[str, Any]:
    phones = [{"phone": p.phone, "is_whatsapp": p.is_whatsapp} for p in contact.phones]
    owner = await db.get(User, contact.owner_id) if contact.owner_id else None
    return {
        "id": contact.id,
        "name": contact.name,
        "status": contact.status,
        "source": contact.source,
        "city": contact.city,
        "state": contact.state,
        "emails": [e.email for e in contact.emails],
        "phones": phones,
        "whatsapp": next((p.phone for p in contact.phones if p.is_whatsapp), None),
        "tags": [t.name for t in contact.tags],
        "owner": {"id": owner.id, "name": owner.name} if owner else None,
        "url": _url(f"/contatos/{contact.id}"),
    }


def _stage_data(stage: Stage | None) -> dict[str, Any] | None:
    if stage is None:
        return None
    return {"id": stage.id, "name": stage.name, "kind": stage.kind}


async def opportunity_data(
    db: AsyncSession, opp: Opportunity, previous_stage: Stage | None = None
) -> dict[str, Any]:
    # db.get usa o mapa de identidade da sessão: sem consulta extra se já estiver carregado,
    # e sem "lazy load" implícito (que não funciona com a sessão assíncrona).
    pipeline = await db.get(Pipeline, opp.pipeline_id)
    stage = await db.get(Stage, opp.stage_id)
    contact = await db.get(Contact, opp.contact_id) if opp.contact_id else None
    return {
        "id": opp.id,
        "title": opp.title,
        "status": opp.status,
        "value": opp.value,
        "mrr": opp.mrr,
        "source": opp.source,
        "lost_reason": opp.lost_reason,
        "pipeline": {"id": pipeline.id, "name": pipeline.name} if pipeline else None,
        "stage": _stage_data(stage),
        "previous_stage": _stage_data(previous_stage),
        "contact": await contact_data(db, contact) if contact else None,
        "url": _url(f"/pipeline/{opp.id}"),
    }


# --- Emissão ---------------------------------------------------------------------------


async def emit_event(db: AsyncSession, event: str, data: dict[str, Any]) -> int:
    """Cria uma entrega pendente para cada destino ativo que assina `event`.

    Também enfileira as automações do mesmo gatilho (ver `app/modules/automations`).
    """
    from app.modules.automations.service import enqueue

    if event == "opportunity.stage_changed":
        # Follow-up: para ao chegar em reunião/ganho/perdido e inicia cadências por etapa.
        from app.modules.followups.service import on_stage_changed

        await on_stage_changed(db, data)
    await enqueue(db, event, _jsonable(data))
    # Conversions API da Meta: Lead / Lead qualificado / Compra (só grava na fila).
    from app.modules.marketing.capi import on_event as capi_on_event

    await capi_on_event(db, event, _jsonable(data))
    endpoints = [
        e
        for e in (
            await db.execute(select(WebhookEndpoint).where(WebhookEndpoint.is_active.is_(True)))
        ).scalars()
        if event in (e.events or [])
    ]
    if not endpoints:
        return 0
    now = datetime.now(UTC)
    body = _jsonable(data)
    for endpoint in endpoints:
        _new_delivery(db, endpoint, event, body, now)
    await db.flush()
    db.info["webhooks_pending"] = True
    return len(endpoints)


def _new_delivery(
    db: AsyncSession, endpoint: WebhookEndpoint, event: str, data: dict[str, Any], now: datetime
) -> WebhookDelivery:
    delivery_id = uuid.uuid4()
    delivery = WebhookDelivery(
        id=delivery_id,
        endpoint_id=endpoint.id,
        event=event,
        status="pending",
        attempts=0,
        next_attempt_at=now,
        payload={
            "id": str(delivery_id),
            "event": event,
            "occurred_at": now.isoformat(),
            "data": data,
        },
    )
    db.add(delivery)
    return delivery


_pool: Any = None


async def kick_if_needed(db: AsyncSession) -> None:
    """Depois do commit: pede ao worker para enviar já (sem esperar o ciclo de 1 minuto)."""
    if not db.info.pop("webhooks_pending", False):
        return
    settings = get_settings()
    if not settings.redis_url:
        return
    global _pool
    try:
        if _pool is None:
            from arq import create_pool
            from arq.connections import RedisSettings

            _pool = await create_pool(RedisSettings.from_dsn(settings.redis_url))
        await _pool.enqueue_job("deliver_webhooks")
    except Exception:  # o cron do worker cobre; não pode derrubar a requisição
        logger.warning("não consegui enfileirar a entrega de webhooks", exc_info=True)


# --- Envio -----------------------------------------------------------------------------


async def _resolve(host: str, port: int) -> list[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(host, port)
    return list({str(info[4][0]) for info in infos})


async def check_url(url: str) -> None:
    """Proteção contra SSRF: só destinos públicos (e só https em produção)."""
    settings = get_settings()
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise UnsafeUrlError("URL inválida.")
    if settings.is_production and parts.scheme != "https":
        raise UnsafeUrlError("Em produção o destino precisa usar https.")
    if settings.webhook_allow_private_urls:
        return
    port = parts.port or (443 if parts.scheme == "https" else 80)
    try:
        addresses = await _resolve(parts.hostname, port)
    except OSError as exc:
        raise httpx.ConnectError(f"Não foi possível resolver {parts.hostname}") from exc
    for address in addresses:
        if not ipaddress.ip_address(address).is_global:
            raise UnsafeUrlError("Destino em rede interna não é permitido.")


def sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


async def deliver(
    db: AsyncSession,
    delivery: WebhookDelivery,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> WebhookDelivery:
    """Faz uma tentativa de entrega e agenda a próxima se falhar. Quem chama faz commit."""
    now = datetime.now(UTC)
    endpoint = await db.get(WebhookEndpoint, delivery.endpoint_id)
    delivery.attempts += 1
    delivery.last_attempt_at = now
    if endpoint is None or not endpoint.is_active:
        delivery.status, delivery.next_attempt_at = "failed", None
        delivery.last_error = "Destino desativado ou excluído."
        await db.flush()
        return delivery

    # JSON compacto com chaves ordenadas: o destino consegue refazer exatamente este texto com
    # JSON.stringify(corpo) (o n8n não garante a ordem original das chaves) e conferir o HMAC.
    body = json.dumps(
        delivery.payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    ).encode()
    headers = {
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
        "X-CRM-Event": delivery.event,
        "X-CRM-Delivery": str(delivery.id),
        "X-CRM-Signature": sign(endpoint.secret, body),
    }
    ok, permanent, error = False, False, None
    try:
        await check_url(endpoint.url)
        async with httpx.AsyncClient(
            timeout=get_settings().webhook_timeout_seconds,
            follow_redirects=False,
            transport=transport,
        ) as client:
            response = await client.post(endpoint.url, content=body, headers=headers)
        delivery.response_status = response.status_code
        ok = 200 <= response.status_code < 300
        if not ok:
            error = f"HTTP {response.status_code}: {response.text[:300]}"
    except UnsafeUrlError as exc:
        permanent, error = True, str(exc)
    except httpx.HTTPError as exc:
        error = f"{type(exc).__name__}: {exc}"[:500]

    if ok:
        delivery.status, delivery.next_attempt_at, delivery.last_error = "success", None, None
    elif permanent or delivery.attempts >= MAX_ATTEMPTS:
        delivery.status, delivery.next_attempt_at, delivery.last_error = "failed", None, error
    else:
        delivery.status, delivery.last_error = "pending", error
        delivery.next_attempt_at = now + BACKOFF[delivery.attempts - 1]
    endpoint.last_delivery_at = now
    endpoint.last_status = delivery.status
    await db.flush()
    return delivery


async def deliver_pending(db: AsyncSession, limit: int = 50) -> dict[str, int]:
    """Envia as entregas vencidas (usado pelo worker)."""
    now = datetime.now(UTC)
    stmt = (
        select(WebhookDelivery)
        .where(WebhookDelivery.status == "pending", WebhookDelivery.next_attempt_at <= now)
        .order_by(WebhookDelivery.next_attempt_at)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    counts = {"success": 0, "pending": 0, "failed": 0}
    for delivery in list((await db.execute(stmt)).scalars()):
        await deliver(db, delivery)
        counts[delivery.status] += 1
    return counts


# --- Gerenciamento ---------------------------------------------------------------------


async def list_endpoints(db: AsyncSession) -> list[WebhookEndpoint]:
    stmt = select(WebhookEndpoint).order_by(WebhookEndpoint.created_at)
    return list((await db.execute(stmt)).scalars())


async def get_endpoint(db: AsyncSession, endpoint_id: uuid.UUID) -> WebhookEndpoint:
    endpoint = await db.get(WebhookEndpoint, endpoint_id)
    if not endpoint:
        raise AppError(404, "not_found", "Webhook não encontrado.")
    return endpoint


async def create_endpoint(
    db: AsyncSession, name: str, url: str, events: list[str], is_active: bool
) -> WebhookEndpoint:
    endpoint = WebhookEndpoint(
        name=name,
        url=url,
        events=sorted(set(events)),
        is_active=is_active,
        secret=f"whsec_{generate_token(24)}",
    )
    db.add(endpoint)
    await db.flush()
    return endpoint


async def send_test(
    db: AsyncSession,
    endpoint: WebhookEndpoint,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> WebhookDelivery:
    data = {"message": "Teste de webhook do CRM Integradata", "endpoint": endpoint.name}
    delivery = _new_delivery(db, endpoint, "ping", data, datetime.now(UTC))
    await db.flush()
    return await deliver(db, delivery, transport=transport)


async def list_deliveries(
    db: AsyncSession, endpoint_id: uuid.UUID, limit: int = 50
) -> list[WebhookDelivery]:
    stmt = (
        select(WebhookDelivery)
        .where(WebhookDelivery.endpoint_id == endpoint_id)
        .order_by(WebhookDelivery.created_at.desc())
        .limit(limit)
    )
    return list((await db.execute(stmt)).scalars())


async def get_delivery(db: AsyncSession, delivery_id: uuid.UUID) -> WebhookDelivery:
    delivery = await db.get(WebhookDelivery, delivery_id)
    if not delivery:
        raise AppError(404, "not_found", "Entrega não encontrada.")
    return delivery
