"""Prévia do anúncio: catálogo de botões, prévias oficiais (paralelas, em cache) e fotos."""

import httpx
import pytest
from httpx import AsyncClient

from app.modules.marketing import avatars, campaigns
from app.modules.marketing.goals import CTA_LABELS, GOALS, fixed_cta
from app.modules.marketing.tests.fake_meta import FakeMeta
from app.modules.marketing.tests.test_campaigns_posts import WIZARD, _upload, _wizard_routes

IFRAME = (
    '<iframe src="https://www.facebook.com/ads/api/preview_iframe.php?d=AQ&amp;t=AQ" '
    'width="274" height="213" scrolling="yes" style="border: none;"></iframe>'
)


def test_every_fixed_cta_has_a_label() -> None:
    for key in GOALS:
        cta = fixed_cta(key)
        assert cta is None or cta in CTA_LABELS, key
    assert fixed_cta("page_likes") == "LIKE_PAGE"
    assert fixed_cta("whatsapp") == "WHATSAPP_MESSAGE"


def test_preview_url_only_accepts_facebook() -> None:
    assert campaigns.preview_url(IFRAME) == (
        "https://www.facebook.com/ads/api/preview_iframe.php?d=AQ&t=AQ"
    )
    assert campaigns.preview_url('<iframe src="https://evil.example/x"></iframe>') is None
    assert campaigns.preview_url("<iframe src='https://evil.example/?facebook.com'>") is None
    # Aspas simples, outro subdomínio e endereço sem protocolo também valem.
    assert (
        campaigns.preview_url(
            "<iframe width='320' src='//business.facebook.com/ads/api/preview_iframe.php?d=1'>"
        )
        == "https://business.facebook.com/ads/api/preview_iframe.php?d=1"
    )


async def test_catalog_exposes_cta_labels(logged_client: AsyncClient, meta: FakeMeta) -> None:
    data = (await logged_client.get("/api/v1/marketing/goals")).json()
    likes = next(g for g in data["goals"] if g["key"] == "page_likes")
    assert likes["fixed_cta"] == "LIKE_PAGE"
    assert data["cta_labels"]["LIKE_PAGE"] == "Curtir Página"


async def test_preview_is_parallel_cached_and_per_format(
    logged_client: AsyncClient, meta: FakeMeta
) -> None:
    campaigns._preview_cache.clear()
    _wizard_routes(meta)

    def previews(_: httpx.Request, params: dict[str, str]) -> object:
        if params["ad_format"] == "INSTAGRAM_STORY":
            return (400, {"error": {"code": 100, "message": "Formato indisponível"}})
        return {"data": [{"body": IFRAME}]}

    meta.on("GET", "act_111/generatepreviews", previews)
    media = await _upload(logged_client)
    body = {**WIZARD, "media_id": media["id"]}
    res = await logged_client.post("/api/v1/marketing/campaigns/preview", json=body)
    assert res.status_code == 200, res.text
    items = {p["format"]: p for p in res.json()}
    assert items["MOBILE_FEED_STANDARD"]["url"].endswith("d=AQ&t=AQ")
    assert items["INSTAGRAM_STANDARD"]["url"]
    assert items["INSTAGRAM_STORY"]["error"] and not items["INSTAGRAM_STORY"]["url"]

    def count() -> int:
        return sum(1 for _, path, _ in meta.calls if path.endswith("generatepreviews"))

    before = count()
    again = await logged_client.post("/api/v1/marketing/campaigns/preview", json=body)
    assert again.status_code == 200
    assert count() == before + 1  # só o formato que falhou é pedido de novo


async def test_avatar_is_served_by_the_crm(
    logged_client: AsyncClient, meta: FakeMeta, monkeypatch: pytest.MonkeyPatch
) -> None:
    avatars._cache.clear()
    meta.on("GET", "222/picture", {"data": {"url": "https://scontent.fbcdn.net/p.jpg"}})
    downloads: list[str] = []

    def cdn(request: httpx.Request) -> httpx.Response:
        downloads.append(str(request.url))
        return httpx.Response(200, content=b"\xff\xd8jpeg", headers={"content-type": "image/jpeg"})

    monkeypatch.setattr(avatars, "download_transport", httpx.MockTransport(cdn))
    res = await logged_client.get("/api/v1/marketing/meta/avatar/page")
    assert res.status_code == 200 and res.headers["content-type"] == "image/jpeg"
    assert res.content == b"\xff\xd8jpeg"
    await logged_client.get("/api/v1/marketing/meta/avatar/page")
    assert len(downloads) == 1  # cache

    meta.on("GET", "333", {"id": "333"})
    missing = await logged_client.get("/api/v1/marketing/meta/avatar/instagram")
    assert missing.status_code == 404


async def test_daily_budget_needs_24_hours(logged_client: AsyncClient, meta: FakeMeta) -> None:
    from datetime import UTC, datetime, timedelta

    _wizard_routes(meta)
    media = await _upload(logged_client)
    now = datetime.now(UTC)
    short = {
        **WIZARD,
        "media_id": media["id"],
        "start_time": (now + timedelta(hours=1)).isoformat(),
        "end_time": (now + timedelta(hours=21)).isoformat(),
    }
    res = await logged_client.post("/api/v1/marketing/campaigns", json=short)
    assert res.status_code == 422 and res.json()["code"] == "schedule_too_short"
    assert not any(path == "act_111/campaigns" for _, path, _ in meta.calls)  # nada criado
    ok = {**short, "end_time": (now + timedelta(days=7)).isoformat()}
    assert (await logged_client.post("/api/v1/marketing/campaigns", json=ok)).status_code == 201
