"""Objetivos completos do assistente: vídeo, carrossel, pixel, ligações, app, orçamento total,
público exato e posicionamentos manuais."""

import json
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.marketing import campaigns
from app.modules.marketing.models import MetaConnection
from app.modules.marketing.tests.conftest import _no_sleep
from app.modules.marketing.tests.fake_meta import FakeMeta
from app.modules.marketing.tests.test_campaigns_posts import WIZARD, _upload, _wizard_routes

MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64


def _posts(meta: FakeMeta) -> dict[str, dict[str, str]]:
    return {path: params for method, path, params in meta.calls if method == "POST"}


async def _video(client: AsyncClient) -> dict[str, Any]:
    res = await client.post(
        "/api/v1/marketing/media",
        content=MP4,
        headers={"Content-Type": "video/mp4", "X-Filename": "reels.mp4"},
    )
    assert res.status_code == 201, res.text
    return res.json()


async def test_goal_catalog_lists_every_objective(logged_client: AsyncClient) -> None:
    res = await logged_client.get("/api/v1/marketing/goals")
    assert res.status_code == 200
    data = res.json()
    assert [o["key"] for o in data["objectives"]] == [
        "awareness",
        "traffic",
        "engagement",
        "leads",
        "app",
        "sales",
    ]
    goals = {g["key"]: g for g in data["goals"]}
    assert goals["sales_website"]["needs"] == ["link", "pixel"]
    assert goals["video_views"]["optimizations"][0]["key"] == "THRUPLAY"
    assert {p["key"] for p in data["placements"]} >= {"threads", "messenger"}


async def test_video_upload_is_served_and_rejected_in_posts(
    logged_client: AsyncClient, client: AsyncClient
) -> None:
    video = await _video(logged_client)
    assert video["kind"] == "video" and video["url"].endswith(".mp4")
    public = await client.get("/api/v1" + video["url"].split("/api/v1", 1)[1])
    assert public.status_code == 200 and public.headers["content-type"] == "video/mp4"
    bad = await logged_client.post(
        "/api/v1/marketing/media", content=b"0" * 40, headers={"Content-Type": "video/mp4"}
    )
    assert bad.status_code == 422 and bad.json()["code"] == "invalid_video"
    post = await logged_client.post(
        "/api/v1/marketing/posts",
        json={"caption": "x", "media_ids": [video["id"]], "channels": ["facebook"]},
    )
    assert post.status_code == 422


async def test_video_views_ad_uploads_video_and_waits(
    logged_client: AsyncClient, meta: FakeMeta, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(campaigns.asyncio, "sleep", _no_sleep)
    _wizard_routes(meta)
    meta.on("POST", "act_111/advideos", {"id": "V1"})
    states = iter(["processing", "ready"])
    meta.on("GET", "V1", lambda r, p: {"status": {"video_status": next(states)}})
    video = await _video(logged_client)
    cover = await _upload(logged_client)
    res = await logged_client.post(
        "/api/v1/marketing/campaigns",
        json={
            **WIZARD,
            "goal": "video_views",
            "media_id": video["id"],
            "cover_id": cover["id"],
        },
    )
    assert res.status_code == 201, res.text
    calls = _posts(meta)
    assert calls["act_111/advideos"]["file_url"].endswith(".mp4")
    adset = calls["act_111/adsets"]
    assert adset["optimization_goal"] == "THRUPLAY" and adset["destination_type"] == "ON_VIDEO"
    story = json.loads(calls["act_111/adcreatives"]["object_story_spec"])
    assert story["video_data"]["video_id"] == "V1"
    assert story["video_data"]["image_hash"] == "HASH1"

    # Meta de vídeo sem vídeo: recusado antes de falar com a Meta.
    image = await _upload(logged_client)
    bad = await logged_client.post(
        "/api/v1/marketing/campaigns",
        json={
            **WIZARD,
            "goal": "awareness",
            "link": "https://integradata.app.br",
            "optimization": "THRUPLAY",
            "media_id": image["id"],
        },
    )
    assert bad.status_code == 422 and bad.json()["code"] == "video_required"


async def test_sales_website_with_pixel_carousel_and_exact_audience(
    logged_client: AsyncClient, meta: FakeMeta, db: AsyncSession
) -> None:
    _wizard_routes(meta)
    images = [await _upload(logged_client) for _ in range(3)]
    body = {
        **WIZARD,
        "goal": "sales_website",
        "link": "https://integradata.app.br/planos",
        "media_ids": [i["id"] for i in images],
        "advantage_audience": False,
        "genders": [2],
        "interests": [{"id": "6003", "name": "Pequenas empresas"}],
        "custom_audiences": ["AUD1"],
        "excluded_audiences": ["AUD2"],
        "placement_mode": "manual",
        "platforms": ["facebook", "instagram", "threads"],
        "cost_cap": "40.00",
    }
    missing = await logged_client.post("/api/v1/marketing/campaigns", json=body)
    assert missing.status_code == 409 and missing.json()["code"] == "no_pixel"

    conn = await db.scalar(select(MetaConnection))
    assert conn is not None
    conn.pixel_id = "PX1"
    await db.commit()
    res = await logged_client.post("/api/v1/marketing/campaigns", json=body)
    assert res.status_code == 201, res.text
    calls = _posts(meta)
    assert calls["act_111/campaigns"]["objective"] == "OUTCOME_SALES"
    adset = calls["act_111/adsets"]
    assert adset["optimization_goal"] == "OFFSITE_CONVERSIONS"
    assert json.loads(adset["promoted_object"]) == {
        "pixel_id": "PX1",
        "custom_event_type": "PURCHASE",
    }
    assert adset["bid_strategy"] == "COST_CAP" and adset["bid_amount"] == "4000"
    targeting = json.loads(adset["targeting"])
    assert targeting["targeting_automation"] == {"advantage_audience": 0}
    assert (targeting["age_min"], targeting["age_max"]) == (25, 55)
    assert targeting["genders"] == [2]
    assert targeting["flexible_spec"][0]["interests"][0]["id"] == "6003"
    assert targeting["custom_audiences"] == [{"id": "AUD1"}]
    assert targeting["excluded_custom_audiences"] == [{"id": "AUD2"}]
    assert targeting["publisher_platforms"] == ["facebook", "instagram", "threads"]
    story = json.loads(calls["act_111/adcreatives"]["object_story_spec"])
    assert len(story["link_data"]["child_attachments"]) == 3
    assert story["link_data"]["call_to_action"]["type"] == "SHOP_NOW"


async def test_calls_app_and_lifetime_budget(logged_client: AsyncClient, meta: FakeMeta) -> None:
    _wizard_routes(meta)
    image = await _upload(logged_client)
    res = await logged_client.post(
        "/api/v1/marketing/campaigns",
        json={**WIZARD, "goal": "leads_calls", "phone": "(34) 99999-0000", "media_id": image["id"]},
    )
    assert res.status_code == 201, res.text
    story = json.loads(_posts(meta)["act_111/adcreatives"]["object_story_spec"])
    assert story["link_data"]["call_to_action"] == {
        "type": "CALL_NOW",
        "value": {"link": "tel:+5534999990000"},
    }
    assert _posts(meta)["act_111/adsets"]["optimization_goal"] == "QUALITY_CALL"

    meta.calls.clear()
    for path, prefix in (("campaigns", "C"), ("adsets", "S"), ("adcreatives", "CR"), ("ads", "A")):
        meta.on("POST", f"act_111/{path}", {"id": f"{prefix}10"})
    body = {
        **WIZARD,
        "goal": "app_installs",
        "app_id": "123456789",
        "app_store_url": "https://play.google.com/store/apps/details?id=br.integradata",
        "media_id": image["id"],
        "budget_type": "lifetime",
        "lifetime_budget": "300.00",
        "start_time": "2027-01-01T08:00:00-03:00",
        "end_time": "2027-01-11T08:00:00-03:00",
    }
    body.pop("daily_budget")
    res = await logged_client.post("/api/v1/marketing/campaigns", json=body)
    assert res.status_code == 201, res.text
    adset = _posts(meta)["act_111/adsets"]
    assert adset["lifetime_budget"] == "30000" and "daily_budget" not in adset
    assert json.loads(adset["promoted_object"])["application_id"] == "123456789"
    assert json.loads(adset["targeting"])["publisher_platforms"] == [
        "facebook",
        "instagram",
        "audience_network",
    ]

    low = await logged_client.post(
        "/api/v1/marketing/campaigns", json={**body, "lifetime_budget": "20.00"}
    )
    assert low.status_code == 422 and low.json()["code"] == "budget_too_low"


async def test_placement_rules(logged_client: AsyncClient, meta: FakeMeta) -> None:
    image = await _upload(logged_client)
    res = await logged_client.post(
        "/api/v1/marketing/campaigns",
        json={
            **WIZARD,
            "media_id": image["id"],
            "placement_mode": "manual",
            "platforms": ["facebook", "threads"],
        },
    )
    assert res.status_code == 422 and res.json()["code"] == "invalid_placements"
    res = await logged_client.post(
        "/api/v1/marketing/campaigns",
        json={**WIZARD, "goal": "traffic_calls", "phone": "123", "media_id": image["id"]},
    )
    assert res.status_code == 422 and res.json()["code"] == "phone_required"
    res = await logged_client.post(
        "/api/v1/marketing/campaigns",
        json={**WIZARD, "goal": "whatsapp", "optimization": "REACH", "media_id": image["id"]},
    )
    assert res.status_code == 422 and res.json()["code"] == "invalid_optimization"


async def test_interest_search(logged_client: AsyncClient, meta: FakeMeta) -> None:
    meta.on(
        "GET",
        "search",
        {"data": [{"id": 6003, "name": "Pequenas empresas", "path": ["Negócios", "PME"]}]},
    )
    res = await logged_client.get("/api/v1/marketing/interests", params={"q": "empresa"})
    assert res.status_code == 200
    assert res.json()[0] == {
        "id": "6003",
        "name": "Pequenas empresas",
        "path": "Negócios > PME",
        "size_lower": None,
        "size_upper": None,
    }
