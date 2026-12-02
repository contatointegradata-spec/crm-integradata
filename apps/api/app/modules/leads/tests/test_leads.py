"""Busca de leads com o Claude e o Google Places simulados (nenhuma chamada real)."""

import json
from typing import Any

import anthropic
import httpx
import httpx2
import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from app.modules.leads import ai, places, service

CRITERIA = {
    "nicho": "clínica de estética",
    "cidade": "Patos de Minas",
    "uf": "MG",
    "raio_km": None,
    "filtros": {
        "sem_site": True,
        "min_avaliacoes": None,
        "nota_minima": None,
        "tem_telefone": True,
        "tem_instagram": False,
    },
    "limite": 20,
    "consulta": "clínica de estética em Patos de Minas, MG",
    "pergunta": None,
}


def _place(pid: str, name: str, phone: str | None, site: str | None, reviews: int) -> dict:
    return {
        "id": pid,
        "displayName": {"text": name},
        "formattedAddress": "Rua A, 10 - Centro, Patos de Minas - MG",
        "addressComponents": [
            {"longText": "Patos de Minas", "types": ["administrative_area_level_2"]},
            {
                "longText": "Minas Gerais",
                "shortText": "MG",
                "types": ["administrative_area_level_1"],
            },
        ],
        "nationalPhoneNumber": phone,
        "websiteUri": site,
        "rating": 4.8,
        "userRatingCount": reviews,
        "googleMapsUri": f"https://maps.google.com/?cid={pid}",
        "types": ["beauty_salon"],
    }


PLACES = [
    _place("p1", "Bella Estética", "(34) 99876-5432", "https://instagram.com/bella", 40),
    _place("p2", "Clínica Site Próprio", "(34) 3822-0000", "https://clinicapropria.com.br", 80),
    _place("p3", "Sem Telefone", None, None, 3),
    _place("p4", "Derma Patos", "(34) 98888-1111", None, 12),
]


def _claude_message(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-5-5",
        "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {"input_tokens": 1000, "output_tokens": 500},
    }


class Fake:
    def __init__(self) -> None:
        self.claude_bodies: list[dict[str, Any]] = []
        self.places_calls = 0
        self.criteria = dict(CRITERIA)

    def claude(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.claude_bodies.append(body)
        system = body.get("system") or ""
        if "qualifica" in str(system):
            empresas = json.loads(body["messages"][0]["content"])["empresas"]
            leads = [
                {
                    "place_id": e["place_id"],
                    "score": 90 if not e["site_proprio"] else 30,
                    "motivo": f"{e['nome']} não tem site próprio",
                    "primeira_mensagem": f"Olá, {e['nome']}! Somos a Integradata...",
                }
                for e in empresas
            ]
            return httpx2.Response(200, json=_claude_message({"leads": leads}))
        return httpx2.Response(200, json=_claude_message(self.criteria))

    def google(self, request: httpx.Request) -> httpx.Response:
        self.places_calls += 1
        assert request.headers["X-Goog-Api-Key"] == "google-test"
        assert "places.websiteUri" in request.headers["X-Goog-FieldMask"]
        return httpx.Response(200, json={"places": PLACES})


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> Fake:
    f = Fake()
    settings = get_settings()
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-test")
    monkeypatch.setattr(settings, "google_places_api_key", "google-test")
    monkeypatch.setattr(
        ai,
        "_client",
        lambda _http: anthropic.AsyncAnthropic(
            api_key="sk-test",
            http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(f.claude)),
            max_retries=0,
        ),
    )
    original = places.text_search
    mock = httpx.MockTransport(f.google)

    async def offline(query: str, limit: int, *, transport: Any = None) -> Any:
        # Ignora o transporte recebido: o teste nunca pode chamar o Google de verdade.
        return await original(query, limit, transport=mock)

    monkeypatch.setattr(places, "text_search", offline)
    return f


def test_site_and_phone_rules() -> None:
    assert service.classify_site("https://instagram.com/x") == (False, "https://instagram.com/x")
    assert service.classify_site("https://linktr.ee/x") == (False, None)
    assert service.classify_site("https://minhaclinica.com.br") == (True, None)
    assert service.classify_site(None) == (False, None)
    assert service.is_mobile_br("+5534998765432")
    assert not service.is_mobile_br("+553438220000")


async def test_status_without_keys(logged_client: AsyncClient, monkeypatch: Any) -> None:
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "")
    data = (await logged_client.get("/api/v1/leads/status")).json()
    assert data["ai_configured"] is False and data["model"] == "claude-opus-5-5"
    res = await logged_client.post("/api/v1/leads/search", json={"prompt": "clínicas em Patos"})
    assert res.status_code == 409 and res.json()["code"] == "ai_not_configured"


async def test_search_filters_qualifies_and_caches(logged_client: AsyncClient, fake: Fake) -> None:
    await logged_client.post(
        "/api/v1/contacts",
        json={"name": "Derma Patos", "phones": [{"phone": "34988881111", "is_whatsapp": True}]},
    )
    res = await logged_client.post(
        "/api/v1/leads/search",
        json={"prompt": "clínicas de estética em Patos de Minas sem site"},
    )
    assert res.status_code == 201, res.text
    data = res.json()
    names = [r["name"] for r in data["results"]]
    # p2 tem site próprio e p3 não tem telefone: ficam de fora.
    assert sorted(names) == ["Bella Estética", "Derma Patos"]
    bella = next(r for r in data["results"] if r["name"] == "Bella Estética")
    assert bella["phone"] == "+5534998765432" and bella["is_mobile"]
    assert bella["instagram"] == "https://instagram.com/bella" and not bella["has_own_site"]
    assert bella["score"] == 90 and bella["first_message"].startswith("Olá, Bella")
    derma = next(r for r in data["results"] if r["name"] == "Derma Patos")
    assert derma["existing_contact_id"]  # já é contato (mesmo telefone)
    assert data["found"] == 4 and data["places_calls"] == 1 and data["qualified"]
    assert float(data["cost_usd"]) > 0

    # Pedido ao Claude: modelo padrão, saída estruturada, effort e fallback.
    first = fake.claude_bodies[0]
    assert first["model"] == "claude-opus-5-5"
    assert first["output_config"]["effort"] == "low"
    assert first["output_config"]["format"]["type"] == "json_schema"
    assert first["fallbacks"] == "default"

    # Mesma consulta: vem do cache, sem pagar o Google de novo.
    again = await logged_client.post(
        "/api/v1/leads/search", json={"prompt": "clínicas de estética em Patos sem site"}
    )
    assert again.json()["places_calls"] == 0 and fake.places_calls == 1

    history = (await logged_client.get("/api/v1/leads/searches")).json()
    assert len(history) == 2


async def test_ambiguous_request_asks_back(logged_client: AsyncClient, fake: Fake) -> None:
    fake.criteria = {**CRITERIA, "pergunta": "Que tipo de negócio você procura?"}
    res = await logged_client.post("/api/v1/leads/search", json={"prompt": "me traga leads"})
    assert res.status_code == 422 and "tipo de negócio" in res.json()["message"]
    assert fake.places_calls == 0


async def test_budget_blocks_search(
    logged_client: AsyncClient, fake: Fake, monkeypatch: Any
) -> None:
    monkeypatch.setattr(get_settings(), "leads_monthly_budget_usd", 0.0001)
    await logged_client.post("/api/v1/leads/search", json={"prompt": "clínicas em Patos sem site"})
    blocked = await logged_client.post(
        "/api/v1/leads/search", json={"prompt": "academias em Patos de Minas"}
    )
    assert blocked.status_code == 402 and blocked.json()["code"] == "leads_budget_reached"


async def test_import_creates_contacts_once(logged_client: AsyncClient, fake: Fake) -> None:
    data = (
        await logged_client.post(
            "/api/v1/leads/search", json={"prompt": "clínicas de estética sem site em Patos"}
        )
    ).json()
    ids = [r["id"] for r in data["results"]]
    res = await logged_client.post(
        "/api/v1/leads/import", json={"result_ids": ids, "create_opportunity": True}
    )
    assert res.status_code == 200, res.text
    assert res.json()["imported"] == 2

    contacts = (await logged_client.get("/api/v1/contacts", params={"q": "bella"})).json()["items"]
    assert [c["name"] for c in contacts] == ["Bella Estética"]
    detail = (await logged_client.get(f"/api/v1/contacts/{contacts[0]['id']}")).json()
    assert "origem:busca-ia" in [t["name"] for t in detail["tags"]]
    assert detail["legal_basis"] == "legitimate_interest"
    opps = (await logged_client.get("/api/v1/opportunities")).json()
    items = opps["items"] if isinstance(opps, dict) else opps
    assert any("Bella Estética" in o["title"] for o in items)

    again = await logged_client.post("/api/v1/leads/import", json={"result_ids": ids})
    assert again.json() == {"imported": 0, "skipped": 2, "contact_ids": []}
    after = (await logged_client.get(f"/api/v1/leads/searches/{data['id']}")).json()
    assert {r["status"] for r in after["results"]} == {"imported"}
