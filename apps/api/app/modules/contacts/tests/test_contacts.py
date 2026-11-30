from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AuditLog

URL = "/api/v1/contacts"


async def _create(client: AsyncClient, **data: object) -> dict:
    payload = {"name": "Ana Souza", **data}
    res = await client.post(URL, json=payload)
    assert res.status_code == 201, res.text
    return res.json()


async def test_requires_login(client: AsyncClient) -> None:
    assert (await client.get(URL)).status_code == 401


async def test_create_normalizes_and_audits(logged_client: AsyncClient, db: AsyncSession) -> None:
    body = await _create(
        logged_client,
        name="  José Ávila ",
        emails=[{"email": "Jose@Exemplo.com"}, {"email": "jose.pessoal@exemplo.com"}],
        phones=[{"phone": "(34) 99999-0000", "is_whatsapp": True}],
        state="mg",
        company_name="Clínica Bella",
    )
    assert body["name"] == "José Ávila"
    assert body["emails"][0] == {"email": "jose@exemplo.com", "label": None, "is_primary": True}
    assert body["emails"][1]["is_primary"] is False
    assert body["phones"][0]["phone"] == "+5534999990000"
    assert body["state"] == "MG"
    assert body["status"] == "lead"
    assert body["owner"]["name"] == "Admin"  # quem cadastrou
    assert body["consent_status"] == "unknown"
    assert body["consent_at"] is None
    assert body["company"]["name"] == "Clínica Bella"
    actions = (await db.execute(select(AuditLog.action))).scalars().all()
    assert "contact.created" in actions

    # mesma empresa pelo nome (sem acento/caixa) não duplica
    other = await _create(logged_client, name="Beto", company_name="clinica bella")
    assert other["company"]["id"] == body["company"]["id"]


async def test_validation_messages_pt_br(logged_client: AsyncClient) -> None:
    res = await logged_client.post(
        URL, json={"name": "X", "phones": [{"phone": "123"}], "emails": [{"email": "a@"}]}
    )
    assert res.status_code == 422
    messages = " ".join(d["msg"] for d in res.json()["details"])
    assert "Telefone inválido" in messages
    assert "E-mail inválido" in messages
    assert "Value error" not in messages


async def test_duplicate_detection(logged_client: AsyncClient) -> None:
    first = await _create(logged_client, emails=[{"email": "ana@x.com"}])
    res = await logged_client.post(URL, json={"name": "Ana 2", "emails": [{"email": "ANA@x.com"}]})
    assert res.status_code == 409
    assert res.json()["code"] == "duplicate_contact"
    assert res.json()["details"]["matches"][0]["id"] == first["id"]
    res = await logged_client.post(
        f"{URL}?allow_duplicate=true", json={"name": "Ana 2", "emails": [{"email": "ana@x.com"}]}
    )
    assert res.status_code == 201


async def test_search_ignores_accents_and_finds_phone(logged_client: AsyncClient) -> None:
    await _create(logged_client, name="Conceição Araújo", phones=[{"phone": "34 99888-7777"}])
    await _create(logged_client, name="Pedro Lima")
    for q in ("conceicao", "ARAUJO", "998887777", "conc ara"):
        res = await logged_client.get(URL, params={"q": q})
        names = [c["name"] for c in res.json()["items"]]
        assert names == ["Conceição Araújo"], q


async def test_filters_and_cursor_pagination(logged_client: AsyncClient) -> None:
    tag = (await logged_client.post("/api/v1/tags", json={"name": "VIP"})).json()
    for i in range(7):
        await _create(
            logged_client,
            name=f"Pessoa {i}",
            status="customer" if i % 2 else "lead",
            tag_ids=[tag["id"]] if i < 3 else [],
        )
    seen: list[str] = []
    cursor = None
    while True:
        params: dict[str, str | int] = {"limit": 3, "sort": "name"}
        if cursor:
            params["cursor"] = cursor
        page = (await logged_client.get(URL, params=params)).json()
        seen += [c["name"] for c in page["items"]]
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert seen == [f"Pessoa {i}" for i in range(7)]

    page = (await logged_client.get(URL, params={"limit": 4})).json()  # -created_at
    page2 = (
        await logged_client.get(URL, params={"limit": 4, "cursor": page["next_cursor"]})
    ).json()
    names = [c["name"] for c in page["items"] + page2["items"]]
    assert names == [f"Pessoa {i}" for i in reversed(range(7))]

    res = await logged_client.get(URL, params={"status": "customer"})
    assert len(res.json()["items"]) == 3
    res = await logged_client.get(URL, params={"tag_id": tag["id"]})
    assert len(res.json()["items"]) == 3

    assert (await logged_client.get(URL, params={"cursor": "lixo"})).status_code == 400


async def test_update_status_creates_timeline_event(logged_client: AsyncClient) -> None:
    contact = await _create(logged_client)
    res = await logged_client.patch(
        f"{URL}/{contact['id']}", json={"status": "customer", "consent_status": "opt_in"}
    )
    assert res.status_code == 200
    assert res.json()["status"] == "customer"
    assert res.json()["consent_at"] is not None

    timeline = (await logged_client.get(f"{URL}/{contact['id']}/timeline")).json()["items"]
    subjects = [a["subject"] for a in timeline]
    assert subjects[0] == "Status alterado: Lead → Cliente"
    assert "Contato cadastrado" in subjects


async def test_update_emails_phones_and_custom_fields(logged_client: AsyncClient) -> None:
    await logged_client.post(
        "/api/v1/custom-fields",
        json={"entity": "contact", "label": "Faturamento", "field_type": "currency"},
    )
    contact = await _create(logged_client, emails=[{"email": "a@x.com"}])
    res = await logged_client.patch(
        f"{URL}/{contact['id']}",
        json={
            "emails": [{"email": "b@x.com"}, {"email": "a@x.com", "is_primary": True}],
            "phones": [{"phone": "34999990000"}],
            "custom_fields": {"faturamento": "1.234,50"},
        },
    )
    body = res.json()
    assert res.status_code == 200, body
    assert [e["email"] for e in body["emails"]] == ["a@x.com", "b@x.com"]
    assert body["custom_fields"] == {"faturamento": 1234.5}

    res = await logged_client.patch(
        f"{URL}/{contact['id']}", json={"custom_fields": {"inexistente": 1}}
    )
    assert res.status_code == 422
    assert res.json()["code"] == "invalid_custom_fields"


async def test_soft_delete_restore_and_bulk(logged_client: AsyncClient) -> None:
    a = await _create(logged_client, name="A")
    b = await _create(logged_client, name="B")
    assert (await logged_client.delete(f"{URL}/{a['id']}")).status_code == 204
    assert (await logged_client.get(f"{URL}/{a['id']}")).status_code == 404
    assert [c["name"] for c in (await logged_client.get(URL)).json()["items"]] == ["B"]
    assert (await logged_client.post(f"{URL}/{a['id']}/restore")).status_code == 200

    tag = (await logged_client.post("/api/v1/tags", json={"name": "Patos"})).json()
    res = await logged_client.post(
        f"{URL}/bulk",
        json={"ids": [a["id"], b["id"]], "action": "add_tags", "tag_ids": [tag["id"]]},
    )
    assert res.json() == {"affected": 2}
    res = await logged_client.post(
        f"{URL}/bulk", json={"ids": [a["id"]], "action": "set_status", "status": "partner"}
    )
    assert res.json() == {"affected": 1}
    detail = (await logged_client.get(f"{URL}/{a['id']}")).json()
    assert detail["status"] == "partner"
    assert [t["name"] for t in detail["tags"]] == ["Patos"]

    res = await logged_client.post(
        f"{URL}/bulk", json={"ids": [a["id"], b["id"]], "action": "delete"}
    )
    assert res.json() == {"affected": 2}
    assert (await logged_client.get(URL)).json()["items"] == []


async def test_export_csv(logged_client: AsyncClient) -> None:
    await _create(
        logged_client,
        name="Ana",
        emails=[{"email": "ana@x.com"}],
        phones=[{"phone": "34999990000", "is_whatsapp": True}],
        job_title="=HYPERLINK()",
    )
    res = await logged_client.get(f"{URL}/export.csv")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/csv")
    content = res.content.decode("utf-8")
    assert content.startswith("﻿id;nome;email")
    assert "ana@x.com" in content
    assert "(34) 99999-0000;sim" in content
    assert "'=HYPERLINK()" in content  # sem injeção de fórmula
