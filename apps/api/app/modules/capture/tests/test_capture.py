from typing import Any

import pytest
from httpx import AsyncClient

SITE_LEAD = {
    "name": "Kassya Caroline Silva",
    "whatsapp": "5534991503110",
    "businessType": "Outro",
    "message": "Olá, vi o anúncio e queria conhecer melhor para um serviço",
    "source": "site-integradata",
    "page": "https://gestao.integradata.app.br/",
    "utm_source": "instagram",
}


@pytest.fixture
async def source(logged_client: AsyncClient) -> dict[str, Any]:
    res = await logged_client.post(
        "/api/v1/capture/sources", json={"name": "Site", "slug": "site", "tag_names": ["Site"]}
    )
    assert res.status_code == 201, res.text
    return res.json()


async def _send(
    client: AsyncClient,
    token: str,
    payload: dict[str, Any],
    key: str | None = None,
    slug: str = "site",
) -> Any:
    headers = {"X-Capture-Token": token}
    if key:
        headers["Idempotency-Key"] = key
    return await client.post(f"/api/v1/capture/webhook/{slug}", json=payload, headers=headers)


async def test_source_token_is_shown_only_once(logged_client: AsyncClient, source: dict) -> None:
    assert source["token"].startswith("cap_")
    assert source["webhook_url"].endswith("/api/v1/capture/webhook/site")
    listed = (await logged_client.get("/api/v1/capture/sources")).json()
    assert listed[0]["slug"] == "site"
    assert "token" not in listed[0]
    assert listed[0]["token_hint"] == source["token"][-4:]


async def test_invalid_slug_and_duplicate(logged_client: AsyncClient, source: dict) -> None:
    bad = await logged_client.post(
        "/api/v1/capture/sources", json={"name": "X", "slug": "Meu Site"}
    )
    assert bad.status_code == 422
    dup = await logged_client.post("/api/v1/capture/sources", json={"name": "X", "slug": "site"})
    assert dup.status_code == 409


async def test_webhook_rejects_wrong_token_and_unknown_source(
    logged_client: AsyncClient, source: dict
) -> None:
    assert (await _send(logged_client, "errado", SITE_LEAD)).status_code == 401
    res = await _send(logged_client, source["token"], SITE_LEAD, slug="nao-existe")
    assert res.status_code == 401
    assert res.json()["code"] == "invalid_capture_token"


async def test_capture_creates_contact_opportunity_and_task(
    logged_client: AsyncClient, source: dict
) -> None:
    res = await _send(logged_client, source["token"], SITE_LEAD)
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["ok"] and body["status"] == "created" and not body["replayed"]
    assert body["opportunity_id"] and body["task_id"]

    contact = (await logged_client.get(f"/api/v1/contacts/{body['contact_id']}")).json()
    assert contact["name"] == "Kassya Caroline Silva"
    assert contact["source"] == "Site"
    assert contact["status"] == "lead"
    assert contact["phones"][0] == {
        "phone": "+5534991503110",
        "label": None,
        "is_whatsapp": True,
        "is_primary": True,
    }
    assert {t["name"] for t in contact["tags"]} == {"Site", "Outro"}

    opp = (await logged_client.get(f"/api/v1/opportunities/{body['opportunity_id']}")).json()
    assert opp["stage"]["name"] == "Novo lead"
    assert opp["source"] == "Site"

    tasks = (
        await logged_client.get("/api/v1/tasks", params={"contact_id": body["contact_id"]})
    ).json()
    items = tasks["items"] if isinstance(tasks, dict) else tasks
    assert items[0]["title"] == "Primeiro contato: Kassya Caroline Silva"
    assert items[0]["kind"] == "whatsapp"

    timeline = (await logged_client.get(f"/api/v1/contacts/{body['contact_id']}/timeline")).json()
    note = next(a for a in timeline["items"] if a["subject"] == "Lead recebido: Site")
    assert "Mensagem: Olá" in note["body"]
    assert "utm_source: instagram" in note["body"]

    events = (await logged_client.get("/api/v1/capture/events")).json()["items"]
    assert events[0]["status"] == "created"
    assert events[0]["contact"]["name"] == "Kassya Caroline Silva"
    assert events[0]["tracking"]["page"] == "https://gestao.integradata.app.br/"


async def test_same_idempotency_key_returns_previous_result(
    logged_client: AsyncClient, source: dict
) -> None:
    first = await _send(logged_client, source["token"], SITE_LEAD, key="exec-1")
    again = await _send(logged_client, source["token"], SITE_LEAD, key="exec-1")
    assert first.status_code == 201
    assert again.status_code == 200
    assert again.json()["replayed"] is True
    assert again.json()["event_id"] == first.json()["event_id"]
    contacts = (await logged_client.get("/api/v1/contacts")).json()["items"]
    assert len(contacts) == 1


async def test_existing_contact_is_updated_not_duplicated(
    logged_client: AsyncClient, source: dict
) -> None:
    first = (await _send(logged_client, source["token"], SITE_LEAD)).json()
    second_lead = {
        "nome": "Kassya",
        "telefone": "(34) 99150-3110",
        "email": "Kassya@Exemplo.com",
        "tipoNegocio": "Clínica de estética",
    }
    second = (await _send(logged_client, source["token"], second_lead)).json()
    assert second["status"] == "updated"
    assert second["contact_id"] == first["contact_id"]
    # Já tem oportunidade aberta: não cria outra nem nova tarefa.
    assert second["opportunity_id"] is None and second["task_id"] is None

    contact = (await logged_client.get(f"/api/v1/contacts/{first['contact_id']}")).json()
    assert contact["name"] == "Kassya Caroline Silva"  # nome editado à mão é preservado
    assert [e["email"] for e in contact["emails"]] == ["kassya@exemplo.com"]
    assert {t["name"] for t in contact["tags"]} == {"Site", "Outro", "Clínica de estética"}
    assert len((await logged_client.get("/api/v1/contacts")).json()["items"]) == 1


async def test_accepts_n8n_body_wrapper(logged_client: AsyncClient, source: dict) -> None:
    res = await _send(logged_client, source["token"], {"body": SITE_LEAD, "headers": {}})
    assert res.status_code == 201
    assert res.json()["status"] == "created"


async def test_invalid_payload_is_logged_and_can_be_resent(
    logged_client: AsyncClient, source: dict
) -> None:
    bad = await _send(logged_client, source["token"], {"name": "Sem contato"}, key="k1")
    assert bad.status_code == 422
    assert bad.json()["code"] == "capture_failed"
    event_id = bad.json()["details"]["event_id"]

    events = (await logged_client.get("/api/v1/capture/events?status=error")).json()["items"]
    assert events[0]["id"] == event_id
    assert "e-mail ou telefone" in events[0]["error"]

    # Reprocessar o mesmo payload continua falhando (e o erro fica registrado).
    again = await logged_client.post(f"/api/v1/capture/events/{event_id}/reprocess")
    assert again.status_code == 422

    # Reenviar com a mesma chave e dados corretos reaproveita o registro do log.
    fixed = await _send(logged_client, source["token"], SITE_LEAD, key="k1")
    assert fixed.status_code == 201
    assert fixed.json()["event_id"] == event_id

    done = await logged_client.post(f"/api/v1/capture/events/{event_id}/reprocess")
    assert done.status_code == 409


async def test_inactive_source_is_refused(logged_client: AsyncClient, source: dict) -> None:
    res = await logged_client.patch(
        f"/api/v1/capture/sources/{source['id']}", json={"is_active": False}
    )
    assert res.status_code == 200
    assert (await _send(logged_client, source["token"], SITE_LEAD)).status_code == 403


async def test_rules_without_opportunity_or_task(logged_client: AsyncClient) -> None:
    res = await logged_client.post(
        "/api/v1/capture/sources",
        json={
            "name": "Prospecção",
            "slug": "prospeccao",
            "create_opportunity": False,
            "create_task": False,
            "contact_status": "prospect",
        },
    )
    token = res.json()["token"]
    body = (await _send(logged_client, token, SITE_LEAD, slug="prospeccao")).json()
    assert body["status"] == "created"
    assert body["opportunity_id"] is None and body["task_id"] is None
    contact = (await logged_client.get(f"/api/v1/contacts/{body['contact_id']}")).json()
    assert contact["status"] == "prospect"


async def test_rotate_token_invalidates_the_old_one(
    logged_client: AsyncClient, source: dict
) -> None:
    res = await logged_client.post(f"/api/v1/capture/sources/{source['id']}/rotate-token")
    new_token = res.json()["token"]
    assert new_token != source["token"]
    assert (await _send(logged_client, source["token"], SITE_LEAD)).status_code == 401
    assert (await _send(logged_client, new_token, SITE_LEAD)).status_code == 201


async def test_capture_emits_events_for_webhooks(logged_client: AsyncClient, source: dict) -> None:
    hook = await logged_client.post(
        "/api/v1/webhooks",
        json={
            "name": "n8n",
            "url": "https://n8n.exemplo.com/webhook/crm",
            "events": ["lead.captured", "contact.created", "opportunity.created"],
        },
    )
    assert hook.status_code == 201
    await _send(logged_client, source["token"], SITE_LEAD)
    deliveries = (
        await logged_client.get(f"/api/v1/webhooks/{hook.json()['id']}/deliveries")
    ).json()
    events = {d["event"] for d in deliveries}
    assert events == {"lead.captured", "contact.created", "opportunity.created"}
    captured = next(d for d in deliveries if d["event"] == "lead.captured")
    assert captured["status"] == "pending"
    data = captured["payload"]["data"]
    assert data["source"]["slug"] == "site"
    assert data["contact"]["whatsapp"] == "+5534991503110"
    assert data["business_type"] == "Outro"


async def test_capture_accepts_write_api_key(logged_client: AsyncClient, source: dict) -> None:
    write = (
        await logged_client.post(
            "/api/v1/api-keys", json={"name": "n8n", "scopes": ["read", "write"]}
        )
    ).json()["key"]
    read_only = (
        await logged_client.post("/api/v1/api-keys", json={"name": "leitura", "scopes": ["read"]})
    ).json()["key"]
    url = "/api/v1/capture/webhook/site"
    ok = await logged_client.post(url, json=SITE_LEAD, headers={"Authorization": f"Bearer {write}"})
    assert ok.status_code == 201, ok.text
    denied = await logged_client.post(
        url, json=SITE_LEAD, headers={"Authorization": f"Bearer {read_only}"}
    )
    assert denied.status_code == 401
    unknown = await logged_client.post(
        "/api/v1/capture/webhook/nao-existe",
        json=SITE_LEAD,
        headers={"Authorization": f"Bearer {write}"},
    )
    assert unknown.status_code == 401
