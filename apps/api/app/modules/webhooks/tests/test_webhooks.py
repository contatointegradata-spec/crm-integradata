import json
import uuid
from typing import Any

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.webhooks import service
from app.modules.webhooks.models import WebhookDelivery, WebhookEndpoint

PUBLIC_IP = "93.184.216.34"


@pytest.fixture(autouse=True)
def fake_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    """Os testes não usam a rede: todo host "público" resolve para um IP público fixo."""

    async def _resolve(host: str, port: int) -> list[str]:
        return ["127.0.0.1"] if host in ("localhost", "127.0.0.1") else [PUBLIC_IP]

    monkeypatch.setattr(service, "_resolve", _resolve)


async def _endpoint(db: AsyncSession, url: str = "https://n8n.exemplo.com/webhook/crm") -> Any:
    endpoint = await service.create_endpoint(db, "n8n", url, ["lead.captured"], True)
    await db.commit()
    return endpoint


async def _pending(db: AsyncSession, endpoint: WebhookEndpoint) -> WebhookDelivery:
    await service.emit_event(db, "lead.captured", {"contact": {"name": "Ana"}})
    await db.commit()
    return (await service.list_deliveries(db, endpoint.id))[0]


async def test_delivery_is_signed_with_hmac(db: AsyncSession) -> None:
    endpoint = await _endpoint(db)
    delivery = await _pending(db, endpoint)
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["headers"] = request.headers
        seen["body"] = request.content
        return httpx.Response(200, json={"ok": True})

    await service.deliver(db, delivery, transport=httpx.MockTransport(handler))
    assert delivery.status == "success" and delivery.attempts == 1
    assert seen["headers"]["X-CRM-Event"] == "lead.captured"
    assert seen["headers"]["X-CRM-Delivery"] == str(delivery.id)
    assert seen["headers"]["X-CRM-Signature"] == service.sign(endpoint.secret, seen["body"])
    payload = json.loads(seen["body"])
    assert payload["event"] == "lead.captured"
    assert payload["data"]["contact"]["name"] == "Ana"
    # Corpo canônico (chaves ordenadas, sem espaços): o destino refaz o texto e confere o HMAC.
    assert (
        seen["body"]
        == json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    )
    assert endpoint.last_status == "success"


async def test_failure_is_retried_with_backoff_then_gives_up(db: AsyncSession) -> None:
    endpoint = await _endpoint(db)
    delivery = await _pending(db, endpoint)
    transport = httpx.MockTransport(lambda r: httpx.Response(500, text="erro do n8n"))

    await service.deliver(db, delivery, transport=transport)
    assert delivery.status == "pending" and delivery.attempts == 1
    assert delivery.response_status == 500 and "erro do n8n" in (delivery.last_error or "")
    assert delivery.next_attempt_at is not None

    for _ in range(service.MAX_ATTEMPTS - 1):
        await service.deliver(db, delivery, transport=transport)
    assert delivery.status == "failed"
    assert delivery.attempts == service.MAX_ATTEMPTS
    assert delivery.next_attempt_at is None


async def test_private_destination_is_blocked(db: AsyncSession) -> None:
    endpoint = await _endpoint(db, "http://localhost:5678/webhook/crm")
    delivery = await _pending(db, endpoint)
    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200)

    await service.deliver(db, delivery, transport=httpx.MockTransport(handler))
    assert not called
    assert delivery.status == "failed"  # SSRF não é tentado de novo
    assert "rede interna" in (delivery.last_error or "")


async def test_only_subscribed_and_active_endpoints_receive(db: AsyncSession) -> None:
    await service.create_endpoint(db, "a", "https://a.exemplo.com", ["contact.created"], True)
    await service.create_endpoint(db, "b", "https://b.exemplo.com", ["lead.captured"], False)
    assert await service.emit_event(db, "lead.captured", {}) == 0
    assert await service.emit_event(db, "contact.created", {"id": uuid.uuid4()}) == 1


async def test_stage_change_emits_event_with_previous_stage(logged_client: AsyncClient) -> None:
    hook = await logged_client.post(
        "/api/v1/webhooks",
        json={
            "name": "n8n",
            "url": "https://n8n.exemplo.com/webhook/crm",
            "events": ["opportunity.stage_changed"],
        },
    )
    assert hook.json()["secret"].startswith("whsec_")
    contact = (
        await logged_client.post(
            "/api/v1/contacts",
            json={"name": "Ana", "phones": [{"phone": "34999990000", "is_whatsapp": True}]},
        )
    ).json()
    opp = (
        await logged_client.post(
            "/api/v1/opportunities", json={"title": "Site Ana", "contact_id": contact["id"]}
        )
    ).json()
    pipeline = (await logged_client.get("/api/v1/pipelines")).json()[0]
    meeting = next(s for s in pipeline["stages"] if s["name"] == "Reunião agendada")
    res = await logged_client.post(
        f"/api/v1/opportunities/{opp['id']}/move", json={"stage_id": meeting["id"]}
    )
    assert res.status_code == 200, res.text

    deliveries = (
        await logged_client.get(f"/api/v1/webhooks/{hook.json()['id']}/deliveries")
    ).json()
    assert [d["event"] for d in deliveries] == ["opportunity.stage_changed"]
    data = deliveries[0]["payload"]["data"]
    assert data["previous_stage"]["name"] == "Novo lead"
    assert data["stage"]["name"] == "Reunião agendada"
    assert data["contact"]["whatsapp"] == "+5534999990000"
    assert data["url"].endswith(f"/pipeline/{opp['id']}")


async def test_manage_endpoints(logged_client: AsyncClient) -> None:
    res = await logged_client.post(
        "/api/v1/webhooks", json={"name": "x", "url": "nao-e-url", "events": ["lead.captured"]}
    )
    assert res.status_code == 422
    created = (
        await logged_client.post(
            "/api/v1/webhooks",
            json={"name": "x", "url": "https://x.exemplo.com", "events": ["lead.captured"]},
        )
    ).json()
    updated = await logged_client.patch(
        f"/api/v1/webhooks/{created['id']}", json={"rotate_secret": True, "is_active": False}
    )
    assert updated.json()["secret"] != created["secret"]
    assert updated.json()["is_active"] is False
    assert (await logged_client.delete(f"/api/v1/webhooks/{created['id']}")).status_code == 204
    assert (await logged_client.get("/api/v1/webhooks")).json() == []
