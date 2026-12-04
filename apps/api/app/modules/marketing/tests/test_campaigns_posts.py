import io
import json
from datetime import UTC, datetime, timedelta
from typing import Any

from httpx import AsyncClient
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.marketing import posts
from app.modules.marketing.models import MediaAsset, SocialPost
from app.modules.marketing.tests.conftest import _no_sleep  # noqa: F401
from app.modules.marketing.tests.fake_meta import FakeMeta


def _png(width: int = 1080, height: int = 1080) -> bytes:
    out = io.BytesIO()
    Image.new("RGBA", (width, height), (10, 120, 200, 128)).save(out, "PNG")
    return out.getvalue()


async def _upload(client: AsyncClient, data: bytes | None = None) -> dict[str, Any]:
    res = await client.post(
        "/api/v1/marketing/media",
        content=data or _png(),
        headers={"Content-Type": "image/png", "X-Filename": "post%20teste.png"},
    )
    assert res.status_code == 201, res.text
    return res.json()


async def test_upload_converts_to_jpeg_and_serves_publicly(
    logged_client: AsyncClient, client: AsyncClient
) -> None:
    media = await _upload(logged_client)
    assert media["filename"] == "post teste.png" and media["instagram_ok"]
    path = media["url"].split("/api/v1", 1)[1]
    public = await client.get(f"/api/v1{path}")  # sem login
    assert public.status_code == 200 and public.headers["content-type"] == "image/jpeg"
    assert public.content[:2] == b"\xff\xd8"  # JPEG
    tall = await _upload(logged_client, _png(1000, 2000))
    assert tall["instagram_ok"] is False
    bad = await logged_client.post(
        "/api/v1/marketing/media", content=b"nao", headers={"Content-Type": "image/png"}
    )
    assert bad.status_code == 422


def _wizard_routes(meta: FakeMeta, fail_on_ad: bool = False) -> None:
    meta.on("POST", "act_111/adimages", {"images": {"bytes": {"hash": "HASH1"}}})
    meta.on("POST", "act_111/campaigns", {"id": "C9"})
    meta.on("POST", "act_111/adsets", {"id": "S9"})
    meta.on("POST", "act_111/adcreatives", {"id": "CR9"})
    meta.on(
        "POST",
        "act_111/ads",
        (400, {"error": {"code": 100, "error_user_msg": "Texto muito longo"}})
        if fail_on_ad
        else {"id": "A9"},
    )
    for object_id in ("C9", "S9", "CR9"):
        meta.on("DELETE", object_id, {"success": True})


WIZARD = {
    "name": "WhatsApp | Sites Patos",
    "goal": "whatsapp",
    "daily_budget": "25.00",
    "cities": [{"key": "123456", "name": "Patos de Minas", "radius_km": 20}],
    "age_min": 25,
    "age_max": 55,
    "primary_text": "Seu site pronto em 7 dias. Chame no WhatsApp!",
    "headline": "Site profissional",
}


async def test_wizard_creates_everything_paused(logged_client: AsyncClient, meta: FakeMeta) -> None:
    _wizard_routes(meta)
    media = await _upload(logged_client)
    res = await logged_client.post(
        "/api/v1/marketing/campaigns", json={**WIZARD, "media_id": media["id"]}
    )
    assert res.status_code == 201, res.text
    assert res.json()["status"] == "PAUSED" and res.json()["created_in_crm"]

    calls = {path: params for method, path, params in meta.calls if method == "POST"}
    camp = calls["act_111/campaigns"]
    assert camp["objective"] == "OUTCOME_ENGAGEMENT" and camp["status"] == "PAUSED"
    assert camp["special_ad_categories"] == "[]"
    adset = calls["act_111/adsets"]
    assert adset["optimization_goal"] == "CONVERSATIONS"
    assert adset["destination_type"] == "WHATSAPP" and adset["status"] == "PAUSED"
    assert adset["daily_budget"] == "2500"  # centavos
    assert '"page_id":"222"' in adset["promoted_object"]
    assert '"advantage_audience":1' in adset["targeting"]
    assert '"age_range":[25,55]' in adset["targeting"]
    assert '"radius":20' in adset["targeting"]
    creative = calls["act_111/adcreatives"]["object_story_spec"]
    assert '"WHATSAPP_MESSAGE"' in creative and '"image_hash":"HASH1"' in creative
    assert '"instagram_user_id":"333"' in creative  # anúncio aparece como o perfil da empresa
    assert calls["act_111/ads"]["status"] == "PAUSED"

    detail = (await logged_client.get("/api/v1/marketing/campaigns/C9")).json()
    assert [a["external_id"] for a in detail["adsets"]] == ["S9"]
    assert detail["adsets"][0]["daily_budget"] == "25.00"
    audit = (await logged_client.get("/api/v1/audit", params={"action": "marketing."})).json()
    assert "marketing.campaign_created" in [i["action"] for i in audit["items"]]


async def test_wizard_page_likes_runs_on_facebook_only(
    logged_client: AsyncClient, meta: FakeMeta
) -> None:
    _wizard_routes(meta)
    media = await _upload(logged_client)
    res = await logged_client.post(
        "/api/v1/marketing/campaigns",
        json={**WIZARD, "goal": "page_likes", "media_id": media["id"]},
    )
    assert res.status_code == 201, res.text
    calls = {path: params for method, path, params in meta.calls if method == "POST"}
    assert calls["act_111/campaigns"]["objective"] == "OUTCOME_ENGAGEMENT"
    adset = calls["act_111/adsets"]
    assert adset["optimization_goal"] == "PAGE_LIKES"
    assert adset["destination_type"] == "ON_PAGE"
    assert '"page_id":"222"' in adset["promoted_object"]
    assert '"publisher_platforms":["facebook"]' in adset["targeting"]
    creative = calls["act_111/adcreatives"]["object_story_spec"]
    assert '"LIKE_PAGE"' in creative and '"page":"222"' in creative


async def test_wizard_instagram_direct_runs_on_instagram_only(
    logged_client: AsyncClient, meta: FakeMeta
) -> None:
    _wizard_routes(meta)
    media = await _upload(logged_client)
    res = await logged_client.post(
        "/api/v1/marketing/campaigns",
        json={**WIZARD, "goal": "instagram_direct", "media_id": media["id"]},
    )
    assert res.status_code == 201, res.text
    calls = {path: params for method, path, params in meta.calls if method == "POST"}
    adset = calls["act_111/adsets"]
    assert adset["destination_type"] == "INSTAGRAM_DIRECT"
    assert adset["optimization_goal"] == "CONVERSATIONS"
    assert '"publisher_platforms":["instagram"]' in adset["targeting"]
    creative = calls["act_111/adcreatives"]["object_story_spec"]
    assert '"INSTAGRAM_MESSAGE"' in creative and '"instagram_user_id":"333"' in creative


async def test_wizard_boosts_an_existing_post(
    logged_client: AsyncClient, meta: FakeMeta, db: AsyncSession
) -> None:
    _wizard_routes(meta)
    post = SocialPost(caption="Oi", channels=["facebook"], status="published", fb_post_id="222_77")
    db.add(post)
    await db.commit()
    body = {k: v for k, v in WIZARD.items() if k != "primary_text"}
    missing = await logged_client.post(
        "/api/v1/marketing/campaigns", json={**body, "goal": "post_engagement"}
    )
    assert missing.json()["code"] == "post_required"
    res = await logged_client.post(
        "/api/v1/marketing/campaigns",
        json={**body, "goal": "post_engagement", "post_id": str(post.id)},
    )
    assert res.status_code == 201, res.text
    calls = {path: params for method, path, params in meta.calls if method == "POST"}
    assert "act_111/adimages" not in calls  # sem imagem nova
    assert calls["act_111/adsets"]["optimization_goal"] == "POST_ENGAGEMENT"
    assert calls["act_111/adsets"]["destination_type"] == "ON_POST"
    creative = calls["act_111/adcreatives"]
    assert creative["object_story_id"] == "222_77" and "object_story_spec" not in creative


async def test_wizard_rolls_back_on_failure(logged_client: AsyncClient, meta: FakeMeta) -> None:
    _wizard_routes(meta, fail_on_ad=True)
    media = await _upload(logged_client)
    res = await logged_client.post(
        "/api/v1/marketing/campaigns", json={**WIZARD, "media_id": media["id"]}
    )
    assert res.status_code == 422 and "Texto muito longo" in res.json()["message"]
    deleted = [path for method, path, _ in meta.calls if method == "DELETE"]
    assert deleted == ["CR9", "S9", "C9"]
    assert (await logged_client.get("/api/v1/marketing/campaigns")).json() == []


async def test_wizard_validation(logged_client: AsyncClient, meta: FakeMeta) -> None:
    media = await _upload(logged_client)
    low = await logged_client.post(
        "/api/v1/marketing/campaigns",
        json={**WIZARD, "daily_budget": "2.00", "media_id": media["id"]},
    )
    assert low.status_code == 422 and low.json()["code"] == "budget_too_low"
    no_link = await logged_client.post(
        "/api/v1/marketing/campaigns",
        json={**WIZARD, "goal": "traffic", "media_id": media["id"]},
    )
    assert no_link.json()["code"] == "link_required"
    no_form = await logged_client.post(
        "/api/v1/marketing/campaigns", json={**WIZARD, "goal": "leads", "media_id": media["id"]}
    )
    assert no_form.json()["code"] == "form_required"
    no_image = await logged_client.post("/api/v1/marketing/campaigns", json=WIZARD)
    assert no_image.json()["code"] == "invalid_media"


async def test_pause_activate_and_budget(logged_client: AsyncClient, meta: FakeMeta) -> None:
    _wizard_routes(meta)
    media = await _upload(logged_client)
    await logged_client.post(
        "/api/v1/marketing/campaigns", json={**WIZARD, "media_id": media["id"]}
    )
    # Conjunto e anúncio nascem pausados; ativar a campanha precisa ligar os dois.
    state = {"S9": "PAUSED", "A9": "PAUSED"}

    def child(object_id: str) -> Any:
        def handler(_req: Any, params: dict[str, str]) -> Any:
            state[object_id] = params["status"]
            return {"success": True}

        return handler

    def listing(object_id: str, extra: dict[str, Any]) -> Any:
        return lambda _req, _params: {
            "data": [{"id": object_id, "status": state[object_id], **extra}]
        }

    meta.on("POST", "C9", {"success": True})
    meta.on("POST", "S9", child("S9"))
    meta.on("POST", "A9", child("A9"))
    meta.on("GET", "C9/adsets", listing("S9", {"effective_status": "ACTIVE"}))
    meta.on(
        "GET",
        "C9/ads",
        listing(
            "A9",
            {
                "effective_status": "PENDING_REVIEW",
                "issues_info": [{"error_summary": "Anúncio em análise"}],
            },
        ),
    )
    meta.on("GET", "C9", {"status": "ACTIVE", "effective_status": "IN_PROCESS"})
    res = await logged_client.post(
        "/api/v1/marketing/campaigns/C9/status", json={"status": "ACTIVE"}
    )
    assert res.status_code == 200 and res.json()["effective_status"] == "IN_PROCESS"
    assert state == {"S9": "ACTIVE", "A9": "ACTIVE"}
    assert res.json()["issues"] == ["Anúncio em análise"]
    detail = (await logged_client.get("/api/v1/marketing/campaigns/C9")).json()
    assert detail["adsets"][0]["status"] == "ACTIVE"
    assert detail["ads"][0]["effective_status"] == "PENDING_REVIEW"

    meta.on("POST", "S9", {"success": True})
    ok = await logged_client.patch(
        "/api/v1/marketing/adsets/S9/budget", json={"daily_budget": "40.00"}
    )
    assert ok.status_code == 200 and ok.json()["daily_budget"] == "40.00"
    assert ("POST", "S9", {"daily_budget": "4000"}) in [
        (m, p, {k: v for k, v in q.items() if k == "daily_budget"}) for m, p, q in meta.calls
    ]
    meta.on(
        "POST",
        "S9",
        (400, {"error": {"code": 17, "error_subcode": 1487632, "message": "limit"}}),
    )
    limited = await logged_client.patch(
        "/api/v1/marketing/adsets/S9/budget", json={"daily_budget": "50.00"}
    )
    assert limited.status_code == 429 and limited.json()["code"] == "budget_change_limit"


def _publish_routes(meta: FakeMeta) -> None:
    meta.on("POST", "222/photos", {"id": "PH1", "post_id": "222_POST1"})
    meta.on("POST", "333/media", {"id": "IGC1"})
    meta.on("GET", "IGC1", {"status_code": "FINISHED"})
    meta.on("POST", "333/media_publish", {"id": "IGM1"})
    meta.on("GET", "IGM1", {"permalink": "https://www.instagram.com/p/abc/"})


async def test_publish_now_on_both_channels(logged_client: AsyncClient, meta: FakeMeta) -> None:
    _publish_routes(meta)
    media = await _upload(logged_client)
    res = await logged_client.post(
        "/api/v1/marketing/posts",
        json={
            "caption": "Novidade!",
            "media_ids": [media["id"]],
            "channels": ["facebook", "instagram"],
            "action": "publish",
        },
    )
    assert res.status_code == 201, res.text
    post = res.json()
    assert post["status"] == "published", post["errors"]
    assert post["permalinks"]["instagram"] == "https://www.instagram.com/p/abc/"
    photo = next(p for m, path, p in meta.calls if path == "222/photos")
    assert photo["url"] == media["url"] and photo["message"] == "Novidade!"
    container = next(p for m, path, p in meta.calls if path == "333/media")
    assert container["image_url"] == media["url"]
    deleted = await logged_client.delete(f"/api/v1/marketing/posts/{post['id']}")
    assert deleted.status_code == 409


async def test_partial_failure_and_instagram_rules(
    logged_client: AsyncClient, meta: FakeMeta
) -> None:
    meta.on("POST", "222/feed", {"id": "222_TEXT"})
    text_only = await logged_client.post(
        "/api/v1/marketing/posts",
        json={"caption": "Só texto", "channels": ["instagram"], "action": "publish"},
    )
    assert text_only.status_code == 422 and text_only.json()["code"] == "ig_needs_image"

    _publish_routes(meta)
    meta.on("POST", "333/media_publish", (400, {"error": {"code": 9, "message": "limite"}}))
    media = await _upload(logged_client)
    res = await logged_client.post(
        "/api/v1/marketing/posts",
        json={
            "caption": "Oi",
            "media_ids": [media["id"]],
            "channels": ["facebook", "instagram"],
            "action": "publish",
        },
    )
    post = res.json()
    assert post["status"] == "partial" and "instagram" in post["errors"]


async def test_scheduled_post_is_published_by_worker(
    logged_client: AsyncClient, meta: FakeMeta, db: AsyncSession
) -> None:
    _publish_routes(meta)
    media = await _upload(logged_client)
    when = (datetime.now(UTC) + timedelta(hours=2)).isoformat()
    res = await logged_client.post(
        "/api/v1/marketing/posts",
        json={
            "caption": "Agendado",
            "media_ids": [media["id"]],
            "channels": ["instagram"],
            "action": "schedule",
            "scheduled_at": when,
        },
    )
    assert res.json()["status"] == "scheduled"
    past = await logged_client.post(
        "/api/v1/marketing/posts",
        json={
            "caption": "x",
            "media_ids": [media["id"]],
            "channels": ["instagram"],
            "action": "schedule",
            "scheduled_at": (datetime.now(UTC) - timedelta(minutes=5)).isoformat(),
        },
    )
    assert past.status_code == 422

    assert (await posts.publish_due(db))["published"] == 0  # ainda não chegou a hora
    post = await db.get(SocialPost, __import__("uuid").UUID(res.json()["id"]))
    assert post is not None
    post.scheduled_at = datetime.now(UTC) - timedelta(seconds=5)
    await db.commit()
    assert (await posts.publish_due(db))["published"] == 1
    await db.refresh(post)
    assert post.status == "published" and post.ig_media_id == "IGM1"
    assert isinstance(await db.get(MediaAsset, __import__("uuid").UUID(media["id"])), MediaAsset)


async def test_platform_breakdown_and_placements(
    logged_client: AsyncClient, meta: FakeMeta
) -> None:
    _wizard_routes(meta)
    media = await _upload(logged_client)
    await logged_client.post(
        "/api/v1/marketing/campaigns", json={**WIZARD, "media_id": media["id"]}
    )
    meta.on(
        "GET",
        "C9/insights",
        {
            "data": [
                {"publisher_platform": "facebook", "spend": "0.40", "impressions": "20"},
                {"publisher_platform": "instagram", "spend": "2.49", "impressions": "161"},
            ]
        },
    )
    rows = (await logged_client.get("/api/v1/marketing/campaigns/C9/platforms")).json()
    assert [r["label"] for r in rows] == ["Instagram", "Facebook"]
    assert rows[0]["spend"] == "2.49" and rows[0]["impressions"] == 161

    # Só Facebook: troca as redes e preserva o resto do público.
    current = {
        "geo_locations": {"countries": ["BR"]},
        "publisher_platforms": ["instagram"],
        "instagram_positions": ["stream"],
    }
    meta.on("GET", "S9", {"targeting": current, "destination_type": "WHATSAPP"})
    meta.on("POST", "S9", {"success": True})
    res = await logged_client.put(
        "/api/v1/marketing/adsets/S9/placements", json={"platforms": ["facebook", "instagram"]}
    )
    assert res.status_code == 200, res.text
    sent = json.loads(
        [q for m, p, q in meta.calls if m == "POST" and p == "S9" and "targeting" in q][-1][
            "targeting"
        ]
    )
    assert sent == {
        "geo_locations": {"countries": ["BR"]},
        "publisher_platforms": ["facebook", "instagram"],
    }
    # Automático: sem publisher_platforms.
    auto = await logged_client.put(
        "/api/v1/marketing/adsets/S9/placements", json={"platforms": None}
    )
    assert auto.status_code == 200
    assert "publisher_platforms" not in auto.json()["targeting"]

    bad = await logged_client.put(
        "/api/v1/marketing/adsets/S9/placements", json={"platforms": ["messenger"]}
    )
    assert bad.json()["code"] == "invalid_placements"
    # Direct do Instagram só existe no Instagram.
    meta.on("GET", "S9", {"targeting": current, "destination_type": "INSTAGRAM_DIRECT"})
    direct = await logged_client.put(
        "/api/v1/marketing/adsets/S9/placements", json={"platforms": None}
    )
    assert direct.status_code == 422 and direct.json()["code"] == "single_platform_goal"


async def test_copy_adset_to_facebook(logged_client: AsyncClient, meta: FakeMeta) -> None:
    _wizard_routes(meta)
    media = await _upload(logged_client)
    await logged_client.post(
        "/api/v1/marketing/campaigns", json={**WIZARD, "media_id": media["id"]}
    )
    meta.on("POST", "S9/copies", {"copied_adset_id": "S10", "ad_object_ids": []})
    meta.on("GET", "S10", {"targeting": {"geo_locations": {"countries": ["BR"]}}})
    meta.on("POST", "S10", {"success": True})
    low = await logged_client.post(
        "/api/v1/marketing/adsets/S9/copy", json={"platform": "facebook", "daily_budget": "2"}
    )
    assert low.json()["code"] == "budget_too_low"
    res = await logged_client.post(
        "/api/v1/marketing/adsets/S9/copy", json={"platform": "facebook", "daily_budget": "15.00"}
    )
    assert res.status_code == 200, res.text
    copy = next(a for a in res.json()["adsets"] if a["external_id"] == "S10")
    assert copy["targeting"]["publisher_platforms"] == ["facebook"]
    assert copy["daily_budget"] == "15.00" and copy["name"].endswith(" - Facebook")
    copies = next(q for m, p, q in meta.calls if m == "POST" and p == "S9/copies")
    assert copies["deep_copy"] == "true" and copies["status_option"] == "INHERITED_FROM_SOURCE"
    budgets = [q.get("daily_budget") for m, p, q in meta.calls if m == "POST" and p == "S10"]
    assert "1500" in budgets
