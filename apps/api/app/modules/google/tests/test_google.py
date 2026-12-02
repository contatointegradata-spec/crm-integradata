import json
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.followups.models import FollowupRun
from app.modules.google import client, service
from app.modules.google.models import GoogleConnection
from app.modules.tasks.models import Task


class FakeGoogle:
    """Simula OAuth, FreeBusy e Events do Google."""

    def __init__(self) -> None:
        self.busy: list[dict[str, str]] = []
        self.events: list[dict[str, Any]] = []
        self.revoked = False
        self.token_forms: list[dict[str, str]] = []

    def handler(self, req: httpx.Request) -> httpx.Response:
        url = str(req.url)
        if url == client.TOKEN_URL:
            form = dict(x.split("=", 1) for x in req.content.decode().split("&"))
            self.token_forms.append(form)
            body: dict[str, Any] = {"access_token": "at-1", "expires_in": 3600}
            if form["grant_type"] == "authorization_code":
                body |= {"refresh_token": "rt-1", "scope": " ".join(client.SCOPES)}
            return httpx.Response(200, json=body)
        if url == client.USERINFO_URL:
            return httpx.Response(200, json={"email": "agenda@exemplo.com"})
        if url == client.REVOKE_URL:
            self.revoked = True
            return httpx.Response(200)
        assert req.headers["authorization"] == "Bearer at-1"
        if url.endswith("/freeBusy"):
            q = json.loads(req.content)
            t0, t1 = datetime.fromisoformat(q["timeMin"]), datetime.fromisoformat(q["timeMax"])
            busy = [
                b
                for b in self.busy
                if datetime.fromisoformat(b["start"]) < t1 and datetime.fromisoformat(b["end"]) > t0
            ]
            return httpx.Response(200, json={"calendars": {"primary": {"busy": busy}}})
        if req.method == "POST" and "/events" in url:
            assert req.url.params["conferenceDataVersion"] == "1"
            ev = json.loads(req.content) | {
                "id": f"ev{len(self.events) + 1}",
                "hangoutLink": "https://meet.google.com/abc-defg-hij",
                "htmlLink": "https://calendar.google.com/event?eid=1",
            }
            self.events.append(ev)
            self.busy.append({"start": ev["start"]["dateTime"], "end": ev["end"]["dateTime"]})
            return httpx.Response(200, json=ev)
        if req.method == "GET" and "/events" in url:
            return httpx.Response(200, json={"items": self.events})
        return httpx.Response(404, json={"error": {"message": "not found"}})


@pytest.fixture
def google(monkeypatch: pytest.MonkeyPatch) -> FakeGoogle:
    fake = FakeGoogle()
    monkeypatch.setattr(client, "transport", httpx.MockTransport(fake.handler))
    monkeypatch.setattr(client, "_access", {})
    s = get_settings()
    monkeypatch.setattr(s, "google_oauth_client_id", "cid")
    monkeypatch.setattr(s, "google_oauth_client_secret", "csecret")
    return fake


async def _connect(logged_client: AsyncClient) -> None:
    res = await logged_client.post("/api/v1/google/oauth/start")
    assert res.status_code == 200, res.text
    url = httpx.URL(res.json()["url"])
    assert url.params["access_type"] == "offline"
    state = url.params["state"]
    cb = await logged_client.get(
        "/api/v1/google/oauth/callback", params={"state": state, "code": "c0de"}
    )
    assert cb.status_code == 303
    assert cb.headers["location"].endswith("google=ok")


async def test_oauth_connect_status_and_disconnect(
    logged_client: AsyncClient, db: AsyncSession, google: FakeGoogle
) -> None:
    st = (await logged_client.get("/api/v1/google/status")).json()
    assert st["configured"] is True and st["connected"] is False
    await _connect(logged_client)
    st = (await logged_client.get("/api/v1/google/status")).json()
    assert st["connected"] is True and st["email"] == "agenda@exemplo.com"
    conn = (await db.execute(select(GoogleConnection))).scalar_one()
    assert "rt-1" not in (conn.refresh_token_enc or "")  # criptografado

    bad = await logged_client.get(
        "/api/v1/google/oauth/callback", params={"state": "x.y.z", "code": "c"}
    )
    assert bad.headers["location"].endswith("google=erro")

    assert (await logged_client.delete("/api/v1/google/connection")).status_code == 204
    assert google.revoked is True
    assert (await logged_client.get("/api/v1/google/status")).json()["connected"] is False


async def test_availability_skips_busy_and_notice(
    logged_client: AsyncClient, db: AsyncSession, google: FakeGoogle
) -> None:
    await _connect(logged_client)
    # Quarta, 02/12/2026, 10:00 em Brasília; antecedência mínima de 2 h → começa às 12:00.
    now = datetime(2026, 12, 2, 13, 0, tzinfo=UTC)
    google.busy = [{"start": "2026-12-02T15:00:00-03:00", "end": "2026-12-02T16:00:00-03:00"}]
    slots = await service.availability(db, now=now, days=2)
    starts = [s["start"] for s in slots]
    assert starts[0] == "2026-12-02T12:00:00-03:00"
    assert "2026-12-02T15:00:00-03:00" not in starts
    assert "2026-12-02T15:30:00-03:00" not in starts
    assert "2026-12-02T14:30:00-03:00" in starts  # termina 15:00, encosta mas não sobrepõe
    assert starts[-1] == "2026-12-03T17:30:00-03:00"
    assert slots[0]["label"] == "qua, 02/12 às 12:00"


async def test_meeting_creates_event_task_and_stops_followup(
    logged_client: AsyncClient, db: AsyncSession, google: FakeGoogle
) -> None:
    no_conn = await logged_client.post(
        "/api/v1/calendar/meetings",
        json={"phone": "34991234567", "start": "2030-01-08T10:00:00-03:00"},
    )
    assert no_conn.status_code == 409
    await _connect(logged_client)
    lead = (
        await logged_client.post(
            "/api/v1/conversations/qualify",
            json={"phone": "34991234567", "name": "Bia", "interest": "Site"},
        )
    ).json()

    start = (datetime.now(UTC) + timedelta(days=7)).replace(minute=0, second=0, microsecond=0)
    res = await logged_client.post(
        "/api/v1/calendar/meetings",
        json={
            "phone": "5534991234567",
            "start": start.isoformat(),
            "topic": "Site novo",
            "email": "bia@exemplo.com",
        },
    )
    assert res.status_code == 201, res.text
    out = res.json()
    assert out["meet_link"] == "https://meet.google.com/abc-defg-hij"
    assert out["invited"] is True and out["contact_id"] == lead["contact_id"]
    ev = google.events[0]
    assert ev["attendees"] == [{"email": "bia@exemplo.com"}]
    assert ev["conferenceData"]["createRequest"]["conferenceSolutionKey"]["type"] == "hangoutsMeet"

    lead_now = (
        await logged_client.get("/api/v1/conversations/contact", params={"phone": "34991234567"})
    ).json()
    assert lead_now["stage"] == "Reunião agendada"
    task = (await db.execute(select(Task).where(Task.kind == "meeting"))).scalar_one()
    assert "meet.google.com" in (task.description or "")
    run = (await db.execute(select(FollowupRun))).scalar_one()
    assert run.status == "stopped"

    # O mesmo horário agora está ocupado.
    again = await logged_client.post(
        "/api/v1/calendar/meetings", json={"phone": "34991234567", "start": start.isoformat()}
    )
    assert again.status_code == 409 and again.json()["code"] == "slot_taken"

    today = await logged_client.get("/api/v1/calendar/today")
    assert today.status_code == 200


async def test_client_saved_in_crm_without_env(
    logged_client: AsyncClient,
    db: AsyncSession,
    google: FakeGoogle,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "google_oauth_client_id", "")
    monkeypatch.setattr(s, "google_oauth_client_secret", "")
    st = (await logged_client.get("/api/v1/google/status")).json()
    assert st["configured"] is False and st["client_source"] is None
    assert (await logged_client.post("/api/v1/google/oauth/start")).status_code == 409

    bad = await logged_client.put(
        "/api/v1/google/client", json={"client_id": "x" * 30, "client_secret": "segredo-123"}
    )
    assert bad.status_code == 422
    client_id = "123-abc.apps.googleusercontent.com"
    res = await logged_client.put(
        "/api/v1/google/client",
        json={"client_id": f" {client_id} ", "client_secret": "GOCSPX-segredo-da-tela"},
    )
    assert res.status_code == 200, res.text
    assert res.json()["configured"] is True and res.json()["client_source"] == "crm"
    assert res.json()["connected"] is False
    row = (await db.execute(select(GoogleConnection))).scalar_one()
    assert row.client_id == client_id
    assert "GOCSPX" not in (row.client_secret_enc or "")  # criptografado

    start = await logged_client.post("/api/v1/google/oauth/start")
    assert httpx.URL(start.json()["url"]).params["client_id"] == client_id
    await _connect(logged_client)
    assert google.token_forms[-1]["client_secret"] == "GOCSPX-segredo-da-tela"
    assert (await logged_client.get("/api/v1/google/status")).json()["connected"] is True

    # Desconectar mantém o cliente salvo (reconectar é um clique).
    assert (await logged_client.delete("/api/v1/google/connection")).status_code == 204
    st = (await logged_client.get("/api/v1/google/status")).json()
    assert st["connected"] is False and st["client_source"] == "crm"


async def test_member_cannot_save_client(client: AsyncClient, db: AsyncSession) -> None:
    from app.modules.auth import service as auth_service

    await auth_service.create_user(
        db, email="membro@exemplo.com", name="Membro", password="senha-do-membro-1", role="member"
    )
    await db.commit()
    res = await client.post(
        "/api/v1/auth/login", json={"email": "membro@exemplo.com", "password": "senha-do-membro-1"}
    )
    client.headers["X-CSRF-Token"] = res.json()["csrf_token"]
    res = await client.put(
        "/api/v1/google/client",
        json={"client_id": "1-a.apps.googleusercontent.com", "client_secret": "segredo-123"},
    )
    assert res.status_code == 403
