"""Versão vertical para Stories e botão trocado em anúncios de conversa."""

import json
from typing import Any

from httpx import AsyncClient

from app.modules.marketing.tests.fake_meta import FakeMeta
from app.modules.marketing.tests.test_campaigns_posts import WIZARD, _upload, _wizard_routes


def _creatives(meta: FakeMeta) -> list[dict[str, str]]:
    return [q for m, p, q in meta.calls if m == "POST" and p == "act_111/adcreatives"]


async def test_vertical_image_uses_placement_customization(
    logged_client: AsyncClient, meta: FakeMeta
) -> None:
    _wizard_routes(meta)
    feed = await _upload(logged_client)
    vertical = await _upload(logged_client)
    res = await logged_client.post(
        "/api/v1/marketing/campaigns",
        json={**WIZARD, "media_id": feed["id"], "vertical_media_id": vertical["id"]},
    )
    assert res.status_code == 201, res.text
    assert res.json()["warnings"] == []
    sent = _creatives(meta)[-1]
    asset = json.loads(sent["asset_feed_spec"])
    assert asset["ad_formats"] == ["SINGLE_IMAGE"]
    assert asset["optimization_type"] == "PLACEMENT"
    assert [i["adlabels"][0]["name"] for i in asset["images"]] == ["feed", "vertical"]
    rules = {
        r["image_label"]["name"]: r["customization_spec"]
        for r in asset["asset_customization_rules"]
    }
    assert rules["vertical"]["instagram_positions"] == ["story"]
    assert "stream" in rules["feed"]["instagram_positions"]
    assert asset["call_to_actions"][0]["value"]["app_destination"] == "WHATSAPP"
    story = json.loads(sent["object_story_spec"])
    assert story == {"page_id": "222", "instagram_user_id": "333"}


async def test_whatsapp_learn_more_and_fallback(logged_client: AsyncClient, meta: FakeMeta) -> None:
    _wizard_routes(meta)
    feed = await _upload(logged_client)
    vertical = await _upload(logged_client)

    def creative(_req: Any, params: dict[str, str]) -> Any:
        # A Meta recusa o criativo com versão vertical; o padrão passa.
        if "asset_feed_spec" in params:
            return (400, {"error": {"code": 100, "error_user_msg": "Não suportado"}})
        return {"id": "CR9"}

    meta.on("POST", "act_111/adcreatives", creative)
    res = await logged_client.post(
        "/api/v1/marketing/campaigns",
        json={
            **WIZARD,
            "media_id": feed["id"],
            "vertical_media_id": vertical["id"],
            "cta": "LEARN_MORE",
        },
    )
    assert res.status_code == 201, res.text
    warnings = res.json()["warnings"]
    assert len(warnings) == 2 and "vertical" in warnings[0]
    final = json.loads(_creatives(meta)[-1]["object_story_spec"])
    assert final["link_data"]["call_to_action"]["type"] == "WHATSAPP_MESSAGE"
    assert final["link_data"]["image_hash"] == "HASH1"


async def test_whatsapp_cta_choice_and_validation(
    logged_client: AsyncClient, meta: FakeMeta
) -> None:
    _wizard_routes(meta)
    media = await _upload(logged_client)
    ok = await logged_client.post(
        "/api/v1/marketing/campaigns", json={**WIZARD, "media_id": media["id"], "cta": "LEARN_MORE"}
    )
    assert ok.status_code == 201, ok.text
    story = json.loads(_creatives(meta)[-1]["object_story_spec"])
    assert story["link_data"]["call_to_action"] == {
        "type": "LEARN_MORE",
        "value": {"app_destination": "WHATSAPP"},
    }
    bad = await logged_client.post(
        "/api/v1/marketing/campaigns", json={**WIZARD, "media_id": media["id"], "cta": "CALL_NOW"}
    )
    assert bad.status_code == 422 and bad.json()["code"] == "invalid_cta"
    catalog = (await logged_client.get("/api/v1/marketing/goals")).json()
    whatsapp = next(g for g in catalog["goals"] if g["key"] == "whatsapp")
    assert whatsapp["cta_choices"][:2] == ["WHATSAPP_MESSAGE", "LEARN_MORE"]
