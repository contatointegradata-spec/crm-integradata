"""Estúdio de conteúdo: perfil, geração (IA de mentira), artes, edição e agendamento em massa."""

import io
import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import business_tz, today_local
from app.core.config import get_settings
from app.modules.marketing import media as media_service
from app.modules.marketing import studio
from app.modules.marketing.cards import render_slide, tokens
from app.modules.marketing.models import MediaAsset

BASE = "/api/v1/marketing/studio"

FAKE_POSTS = [
    {
        "pillar": "Atendimento com IA no WhatsApp",
        "format": "card",
        "slides": [{"title": "Responda em *2 minutos*", "body": "Lead esfria rápido."}],
        "caption": "Gancho\n\nTexto.\n\nChame no WhatsApp.\n#ia #whatsapp",
    },
    {
        "pillar": "Erros que fazem perder vendas",
        "format": "carousel",
        "slides": [
            {"title": "3 erros no *WhatsApp*", "body": ""},
            {"title": "1. Demora", "body": "Responder no dia seguinte."},
            {"title": "Quer resolver?", "body": "Chame no direct."},
        ],
        "caption": "Carrossel",
    },
]


@pytest.fixture
def fake_ai(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Troca a chamada ao Claude; devolve a lista de prompts recebidos."""
    prompts: list[str] = []
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "sk-test")

    async def ask(prompt: str) -> list[dict[str, Any]]:
        prompts.append(prompt)
        return FAKE_POSTS

    monkeypatch.setattr(studio, "_ask_model", ask)
    return prompts


async def _save_profile(client: AsyncClient) -> dict[str, Any]:
    res = await client.get(f"{BASE}/profile")
    assert res.status_code == 200, res.text
    body = res.json()
    body.update({"handle": "@integradata.tech", "color_accent": "#F59E0B"})
    saved = await client.put(f"{BASE}/profile", json=body)
    assert saved.status_code == 200, saved.text
    return saved.json()


def test_tokens_handle_highlight_and_glued_punctuation() -> None:
    assert tokens("em *2 minutos*. E")[0] == [
        ("em", False, False),
        ("2", True, True),
        ("minutos", True, True),
        (".", False, False),
        ("E", False, True),
    ]


def test_render_slide_is_a_4x5_jpeg() -> None:
    data = render_slide(title="Um título *bem* longo " * 6, body="texto " * 200, index=2, total=4)
    with Image.open(io.BytesIO(data)) as img:
        assert img.format == "JPEG" and img.size == (1080, 1350)


async def test_profile_defaults_and_generate_requires_saved_profile(
    logged_client: AsyncClient, fake_ai: list[str]
) -> None:
    res = await logged_client.get(f"{BASE}/profile")
    profile = res.json()
    assert profile["saved"] is False and profile["ai_configured"] is True
    assert profile["pillars"]  # sugestão da casa
    early = await logged_client.post(f"{BASE}/generate", json={"count": 2})
    assert early.status_code == 409 and early.json()["code"] == "no_profile"

    saved = await _save_profile(logged_client)
    assert saved["saved"] is True and saved["color_accent"] == "#F59E0B"
    bad = await logged_client.put(f"{BASE}/profile", json={**saved, "color_bg": "red"})
    assert bad.status_code == 422


async def test_generate_creates_drafts_with_rendered_art(
    logged_client: AsyncClient, fake_ai: list[str], db: AsyncSession
) -> None:
    await _save_profile(logged_client)
    res = await logged_client.post(
        f"{BASE}/generate", json={"count": 2, "format": "mix", "theme": "Black Friday"}
    )
    assert res.status_code == 201, res.text
    created = res.json()
    assert [len(p["media"]) for p in created] == [1, 3]
    assert all(
        p["status"] == "draft" and p["channels"] == ["facebook", "instagram"] for p in created
    )
    assert created[1]["studio"]["format"] == "carousel"
    assert all(m["instagram_ok"] for p in created for m in p["media"])
    asset = await db.get(MediaAsset, uuid.UUID(created[0]["media"][0]["id"]))
    assert asset is not None and media_service.file_path(asset).exists()
    assert (asset.width, asset.height) == (1080, 1350)
    assert "Black Friday" in fake_ai[0] and "Atendimento com IA" in fake_ai[0]

    # Segunda leva: o prompt leva os títulos recentes para não repetir.
    await logged_client.post(f"{BASE}/generate", json={"count": 1})
    assert "Responda em 2 minutos" in fake_ai[1]
    drafts = await logged_client.get(f"{BASE}/posts")
    assert len(drafts.json()) == 3


async def test_edit_redraws_art_and_delete_removes_files(
    logged_client: AsyncClient, fake_ai: list[str], db: AsyncSession
) -> None:
    await _save_profile(logged_client)
    post = (await logged_client.post(f"{BASE}/generate", json={"count": 1})).json()[0]
    old_id = post["media"][0]["id"]

    same = await logged_client.put(
        f"{BASE}/posts/{post['id']}",
        json={"caption": "Nova legenda", "slides": post["studio"]["slides"]},
    )
    assert same.json()["media"][0]["id"] == old_id  # texto igual: arte não muda
    assert same.json()["caption"] == "Nova legenda"

    changed = await logged_client.put(
        f"{BASE}/posts/{post['id']}",
        json={
            "caption": "Nova legenda",
            "slides": [{"title": "Outro título", "body": ""}, {"title": "Fim", "body": "CTA"}],
        },
    )
    body = changed.json()
    assert len(body["media"]) == 2 and body["studio"]["format"] == "carousel"
    assert await db.get(MediaAsset, uuid.UUID(old_id)) is None

    new_asset = await db.get(MediaAsset, uuid.UUID(body["media"][0]["id"]))
    assert new_asset is not None
    path = media_service.file_path(new_asset)
    deleted = await logged_client.delete(f"{BASE}/posts/{post['id']}")
    assert deleted.status_code == 204 and not path.exists()


async def test_schedule_spreads_drafts_over_free_slots(
    logged_client: AsyncClient, fake_ai: list[str]
) -> None:
    await _save_profile(logged_client)
    first = (await logged_client.post(f"{BASE}/generate", json={"count": 2})).json()
    second = (await logged_client.post(f"{BASE}/generate", json={"count": 1})).json()
    start = today_local() + timedelta(days=1)

    res = await logged_client.post(
        f"{BASE}/schedule",
        json={
            "post_ids": [first[0]["id"]],
            "start_date": start.isoformat(),
            "times": ["09:00"],
            "weekdays": list(range(7)),
        },
    )
    assert res.status_code == 200, res.text
    taken = datetime.fromisoformat(res.json()[0]["scheduled_at"])
    assert taken == datetime.combine(start, time(9, 0), tzinfo=business_tz())

    # 09:00 do 1º dia já está ocupado: os próximos vão para 18:30 e para o dia seguinte.
    res = await logged_client.post(
        f"{BASE}/schedule",
        json={
            "post_ids": [second[0]["id"], first[1]["id"]],
            "start_date": start.isoformat(),
            "times": ["18:30", "09:00"],
            "weekdays": list(range(7)),
        },
    )
    got = [datetime.fromisoformat(p["scheduled_at"]) for p in res.json()]
    assert got == [
        datetime.combine(start, time(18, 30), tzinfo=business_tz()),
        datetime.combine(start + timedelta(days=1), time(9, 0), tzinfo=business_tz()),
    ]
    assert all(p["status"] == "scheduled" for p in res.json())
    again = await logged_client.post(f"{BASE}/schedule", json={"post_ids": [first[0]["id"]]})
    assert again.status_code == 409


def test_slots_respect_weekdays_and_now() -> None:
    monday = date(2026, 12, 7)
    now = datetime.combine(monday, time(10, 0), tzinfo=business_tz()).astimezone(UTC)
    out = studio.slots(monday, [time(9, 0), time(18, 0)], [0, 2], 3, set(), now)
    assert [(d.weekday(), d.hour) for d in out] == [(0, 18), (2, 9), (2, 18)]


async def test_generate_without_ai_key(
    logged_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "")
    await _save_profile(logged_client)
    res = await logged_client.post(f"{BASE}/generate", json={"count": 1})
    assert res.status_code == 409 and res.json()["code"] == "ai_not_configured"
