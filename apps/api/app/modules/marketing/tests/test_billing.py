"""Forma de pagamento: o CRM confere a conta de anúncios antes de criar a campanha."""

from httpx import AsyncClient

from app.modules.marketing.meta.client import translate_error
from app.modules.marketing.tests.fake_meta import FakeMeta
from app.modules.marketing.tests.test_campaigns_posts import WIZARD, _upload, _wizard_routes

ACT = {"id": "act_111", "name": "Integradata Ads", "currency": "BRL"}


async def test_campaign_blocked_without_payment_method(
    logged_client: AsyncClient, meta: FakeMeta
) -> None:
    _wizard_routes(meta)
    meta.on("GET", "act_111", {**ACT, "account_status": 1})  # sem funding_source_details
    media = await _upload(logged_client)
    res = await logged_client.post(
        "/api/v1/marketing/campaigns", json={**WIZARD, "media_id": media["id"]}
    )
    assert res.status_code == 402, res.text
    body = res.json()
    assert body["code"] == "billing_required" and "forma de pagamento" in body["message"]
    assert body["details"]["billing_url"].endswith("asset_id=111")
    assert not any(path == "act_111/campaigns" for _, path, _ in meta.calls)  # nada criado

    state = (await logged_client.get("/api/v1/marketing/meta/billing")).json()
    assert state["ok"] is False and state["billing_url"]

    meta.on(
        "GET",
        "act_111",
        {**ACT, "account_status": 1, "funding_source_details": {"id": "1", "type": 1}},
    )
    ok = await logged_client.post(
        "/api/v1/marketing/campaigns", json={**WIZARD, "media_id": media["id"]}
    )
    assert ok.status_code == 201, ok.text
    assert (await logged_client.get("/api/v1/marketing/meta/billing")).json()["ok"] is True


async def test_unsettled_account_is_blocked(logged_client: AsyncClient, meta: FakeMeta) -> None:
    _wizard_routes(meta)
    meta.on("GET", "act_111", {**ACT, "account_status": 3, "funding_source_details": {"id": "1"}})
    media = await _upload(logged_client)
    res = await logged_client.post(
        "/api/v1/marketing/campaigns", json={**WIZARD, "media_id": media["id"]}
    )
    assert res.status_code == 402 and "pendente" in res.json()["message"]


def test_payment_errors_are_translated() -> None:
    err = translate_error(
        {
            "error": {
                "code": 100,
                "error_user_msg": "Atualize a forma de pagamento: visite a Central de Cobranças",
            }
        },
        400,
    )
    assert err.code == "billing_required" and err.status_code == 402
