from typing import Any

import pytest
from httpx import AsyncClient


@pytest.fixture
async def form(logged_client: AsyncClient) -> dict[str, Any]:
    source = await logged_client.post(
        "/api/v1/capture/sources", json={"name": "Formulário do site", "slug": "form-site"}
    )
    assert source.status_code == 201, source.text
    res = await logged_client.post(
        "/api/v1/forms",
        json={
            "name": "Contato",
            "slug": "contato",
            "source_id": source.json()["id"],
            "title": "Fale com a gente",
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


async def test_form_has_embed_code_and_default_fields(form: dict[str, Any]) -> None:
    assert [f["key"] for f in form["fields"]] == ["name", "phone", "email", "message"]
    assert form["page_url"].endswith("/api/v1/forms/public/contato")
    assert 'data-crm-form="contato"' in form["embed_html"]
    assert form["script_url"] in form["embed_html"]


async def test_public_page_can_be_framed(client: AsyncClient, form: dict[str, Any]) -> None:
    res = await client.get("/api/v1/forms/public/contato")
    assert res.status_code == 200
    assert "Fale com a gente" in res.text and 'name="website"' in res.text
    assert "frame-ancestors *" in res.headers["content-security-policy"]
    assert "x-frame-options" not in res.headers
    js = await client.get("/api/v1/forms/public/contato/embed.js")
    assert js.status_code == 200 and "javascript" in js.headers["content-type"]
    assert "/api/v1/forms/public/contato" in js.text
    # Outras rotas continuam protegidas contra iframe.
    assert (await client.get("/api/v1/auth/me")).headers["x-frame-options"] == "DENY"


async def test_submit_creates_lead_once(
    client: AsyncClient, logged_client: AsyncClient, form: dict[str, Any]
) -> None:
    body = {
        "name": "Ana Souza",
        "phone": "(34) 99999-0000",
        "message": "Quero um site",
        "utm_campaign": "black-friday",
        "_id": "abc-123",
    }
    res = await client.post("/api/v1/forms/public/contato/submit", json=body)
    assert res.status_code == 200, res.text
    assert res.json()["ok"] is True
    again = await client.post("/api/v1/forms/public/contato/submit", json=body)
    assert again.status_code == 200

    contacts = (await logged_client.get("/api/v1/contacts")).json()["items"]
    assert [c["name"] for c in contacts] == ["Ana Souza"]
    events = (await logged_client.get("/api/v1/capture/events")).json()["items"]
    assert len(events) == 1
    assert events[0]["tracking"]["utm_campaign"] == "black-friday"
    listed = (await logged_client.get("/api/v1/forms")).json()
    assert listed[0]["submissions"] == 1


async def test_submit_validation_and_honeypot(
    client: AsyncClient, logged_client: AsyncClient, form: dict[str, Any]
) -> None:
    missing = await client.post("/api/v1/forms/public/contato/submit", json={"name": "Ana"})
    assert missing.status_code == 422
    assert "WhatsApp" in missing.json()["message"]
    bot = await client.post(
        "/api/v1/forms/public/contato/submit",
        json={"name": "Bot", "phone": "34999990000", "website": "http://spam"},
    )
    assert bot.status_code == 200
    assert (await logged_client.get("/api/v1/contacts")).json()["items"] == []


async def test_inactive_form_and_field_rules(
    client: AsyncClient, logged_client: AsyncClient, form: dict[str, Any]
) -> None:
    bad = await logged_client.patch(
        f"/api/v1/forms/{form['id']}",
        json={"fields": [{"key": "message", "label": "Mensagem"}]},
    )
    assert bad.status_code == 422
    off = await logged_client.patch(f"/api/v1/forms/{form['id']}", json={"is_active": False})
    assert off.status_code == 200
    assert (await client.get("/api/v1/forms/public/contato")).status_code == 404
