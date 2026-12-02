"""Google Agenda: conexão OAuth, horários livres e reuniões marcadas pelo agente do WhatsApp.

Fluxo de uma reunião (`create_meeting`):
1. confere no Google (FreeBusy) se o horário ainda está livre;
2. cria o evento com link do Google Meet (e convida o lead, se ele tiver e-mail);
3. no CRM: tarefa "Reunião", oportunidade em "Reunião agendada", nota na timeline;
4. o follow-up do contato para (o lead já marcou).
"""

import contextlib
import hashlib
import hmac
import time as time_mod
import uuid
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from urllib.parse import quote

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import business_tz, now_local
from app.core.config import get_settings
from app.core.crypto import decrypt, encrypt
from app.core.errors import AppError
from app.modules.activities.service import log_system_event
from app.modules.auth.models import User
from app.modules.conversations import funnel
from app.modules.conversations import service as conv
from app.modules.google import client
from app.modules.google.models import GoogleConnection
from app.modules.opportunities import service as opp_service
from app.modules.opportunities.schemas import OpportunityIn
from app.modules.tasks import service as tasks_service
from app.modules.tasks.schemas import TaskIn

WEEKDAYS_PT = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
STATE_TTL = 600  # segundos para concluir o consentimento no Google


# --- Conexão (OAuth) --------------------------------------------------------------------------


def _sign(payload: str) -> str:
    key = get_settings().secret_key.encode()
    return hmac.new(key, f"google-oauth:{payload}".encode(), hashlib.sha256).hexdigest()[:32]


def make_state(user: User) -> str:
    """`state` do OAuth assinado (protege contra CSRF no retorno do Google)."""
    payload = f"{user.id}.{int(time_mod.time()) + STATE_TTL}"
    return f"{payload}.{_sign(payload)}"


def check_state(state: str) -> uuid.UUID:
    try:
        user_id, expires, sig = state.split(".")
        payload = f"{user_id}.{expires}"
        if not hmac.compare_digest(sig, _sign(payload)) or int(expires) < time_mod.time():
            raise ValueError
        return uuid.UUID(user_id)
    except ValueError as exc:
        raise AppError(400, "invalid_state", "Link de conexão expirado. Tente de novo.") from exc


async def get_connection(db: AsyncSession) -> GoogleConnection | None:
    return await db.scalar(select(GoogleConnection).limit(1))


async def connect(db: AsyncSession, code: str, user_id: uuid.UUID) -> GoogleConnection:
    tokens = await client.exchange_code(code)
    refresh = tokens.get("refresh_token")
    if not refresh:
        raise AppError(
            400,
            "no_refresh_token",
            "O Google não devolveu acesso permanente. Remova o acesso do CRM em "
            "myaccount.google.com/permissions e conecte de novo.",
        )
    info = await client.userinfo(str(tokens["access_token"]))
    conn = await get_connection(db)
    if conn is None:
        conn = GoogleConnection(refresh_token_enc="", calendar_id="primary")
        db.add(conn)
    conn.refresh_token_enc = encrypt(str(refresh))
    conn.email = info.get("email")
    conn.scopes = str(tokens.get("scope", ""))
    conn.status, conn.last_error = "connected", None
    conn.connected_by_id = user_id
    conn.connected_at = datetime.now(UTC)
    await db.flush()
    return conn


async def disconnect(db: AsyncSession) -> None:
    conn = await get_connection(db)
    if conn is None:
        return
    with contextlib.suppress(AppError):  # já revogado ou chave trocada: apaga do mesmo jeito
        await client.revoke(decrypt(conn.refresh_token_enc))
    await db.delete(conn)
    await db.flush()


async def _require(db: AsyncSession) -> tuple[GoogleConnection, str]:
    conn = await get_connection(db)
    if conn is None:
        raise AppError(
            409,
            "google_not_connected",
            "A agenda do Google não está conectada (Configurações > Integrações).",
        )
    return conn, decrypt(conn.refresh_token_enc)


async def _call(db: AsyncSession, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
    conn, refresh = await _require(db)
    try:
        result = await client.calendar(refresh, method, path, **kwargs)
    except client.GoogleError as exc:
        conn.status, conn.last_error = "error", exc.message
        raise
    if conn.status != "connected":
        conn.status, conn.last_error = "connected", None
    return result


def _calendar_path(conn: GoogleConnection) -> str:
    return f"/calendars/{quote(conn.calendar_id, safe='')}"


# --- Horários livres --------------------------------------------------------------------------


def slot_label(start: datetime) -> str:
    local = start.astimezone(business_tz())
    return f"{WEEKDAYS_PT[local.weekday()]}, {local:%d/%m} às {local:%H:%M}"


async def busy_periods(
    db: AsyncSession, start: datetime, end: datetime
) -> list[tuple[datetime, datetime]]:
    conn, _ = await _require(db)
    data = await _call(
        db,
        "POST",
        "/freeBusy",
        json={
            "timeMin": start.isoformat(),
            "timeMax": end.isoformat(),
            "timeZone": str(business_tz()),
            "items": [{"id": conn.calendar_id}],
        },
    )
    cal = (data.get("calendars") or {}).get(conn.calendar_id) or {}
    return [
        (datetime.fromisoformat(b["start"]), datetime.fromisoformat(b["end"]))
        for b in cal.get("busy", [])
    ]


def _business_days(first: date, count: int) -> list[date]:
    days: list[date] = []
    d = first
    while len(days) < count:
        if d.weekday() < 5:
            days.append(d)
        d += timedelta(days=1)
    return days


async def availability(
    db: AsyncSession,
    *,
    day: date | None = None,
    duration_min: int | None = None,
    days: int = 3,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Horários livres (de 30 em 30 min) no horário de reuniões, nos próximos dias úteis."""
    s = get_settings()
    tz = business_tz()
    duration = timedelta(minutes=duration_min or s.meeting_duration_min)
    now = now or datetime.now(UTC)
    earliest = now + timedelta(hours=s.meeting_min_notice_hours)
    first = day or now.astimezone(tz).date()
    dates = [first] if day else _business_days(first, days)
    window_start = datetime.combine(dates[0], time(s.meeting_start_hour), tzinfo=tz)
    window_end = datetime.combine(dates[-1], time(min(s.meeting_end_hour, 23)), tzinfo=tz)
    busy = await busy_periods(db, window_start, window_end + timedelta(hours=1))

    slots: list[dict[str, Any]] = []
    for d in dates:
        t = datetime.combine(d, time(s.meeting_start_hour), tzinfo=tz)
        day_end = datetime.combine(d, time(min(s.meeting_end_hour, 23)), tzinfo=tz)
        while t + duration <= day_end:
            end = t + duration
            if t >= earliest and not any(b0 < end and b1 > t for b0, b1 in busy):
                slots.append(
                    {"start": t.isoformat(), "end": end.isoformat(), "label": slot_label(t)}
                )
            t += timedelta(minutes=30)
    return slots


# --- Reuniões ---------------------------------------------------------------------------------


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=business_tz())


async def create_meeting(
    db: AsyncSession,
    *,
    phone: str,
    start: datetime,
    actor: User,
    duration_min: int | None = None,
    topic: str | None = None,
    email: str | None = None,
    name: str | None = None,
) -> dict[str, Any]:
    s = get_settings()
    conn, _ = await _require(db)
    start = _aware(start)
    end = start + timedelta(minutes=duration_min or s.meeting_duration_min)
    if start < datetime.now(UTC):
        raise AppError(422, "past", "Esse horário já passou.")
    if await busy_periods(db, start, end):
        raise AppError(409, "slot_taken", "Esse horário acabou de ser ocupado. Escolha outro.")

    contact = await conv.find_contact(db, phone)
    if contact is None:
        contact = await conv._create_contact(db, phone, name, actor)
    opp = await conv.open_opportunity(db, contact)
    interest = ", ".join(opp.products) if opp and opp.products else None
    base = s.public_url.rstrip("/")
    tz = str(business_tz())
    attendee = email or (contact.emails[0].email if contact.emails else None)
    event = await _call(
        db,
        "POST",
        f"{_calendar_path(conn)}/events",
        params={"conferenceDataVersion": 1, "sendUpdates": "all" if attendee else "none"},
        json={
            "summary": f"Integradata · {contact.name}" + (f" ({topic})" if topic else ""),
            "description": "\n".join(
                x
                for x in (
                    topic,
                    f"Interesse: {interest}" if interest else None,
                    f"WhatsApp: {conv.canonical(phone)}",
                    f"CRM: {base}/contatos/{contact.id}",
                )
                if x
            ),
            "start": {"dateTime": start.isoformat(), "timeZone": tz},
            "end": {"dateTime": end.isoformat(), "timeZone": tz},
            "attendees": [{"email": attendee}] if attendee else [],
            "conferenceData": {
                "createRequest": {
                    "requestId": uuid.uuid4().hex,
                    "conferenceSolutionKey": {"type": "hangoutsMeet"},
                }
            },
        },
    )
    meet = event.get("hangoutLink") or next(
        (
            e.get("uri")
            for e in (event.get("conferenceData") or {}).get("entryPoints", [])
            if e.get("entryPointType") == "video"
        ),
        None,
    )

    meeting_stage = await funnel.stage(db, funnel.MEETING)
    if opp is None:
        opp = await opp_service.create_opportunity(
            db,
            OpportunityIn(
                title=f"{contact.name} · reunião"[:200],
                contact_id=contact.id,
                owner_id=actor.id,
                pipeline_id=meeting_stage.pipeline_id,
                stage_id=meeting_stage.id,
                source="WhatsApp",
            ),
            actor,
        )
    else:
        await conv._move_forward(db, opp, meeting_stage, actor)
    local = start.astimezone(business_tz())
    await tasks_service.create_task(
        db,
        TaskIn(
            title=f"Reunião com {contact.name}"[:200],
            kind="meeting",
            due_date=local.date(),
            due_time=local.time().replace(tzinfo=None),
            contact_id=contact.id,
            opportunity_id=opp.id,
            description="\n".join(
                x
                for x in (topic, f"Google Meet: {meet}" if meet else None, event.get("htmlLink"))
                if x
            ),
        ),
        actor,
    )
    await log_system_event(
        db,
        f"Reunião agendada: {slot_label(start)}",
        kind="meeting",
        contact_id=contact.id,
        opportunity_id=opp.id,
        body=topic,
        meta={"google_event_id": event.get("id"), "meet": meet, "start": start.isoformat()},
    )
    from app.modules.followups.service import stop_for_contact

    await stop_for_contact(db, contact.id, "reunião agendada")
    await db.flush()
    return {
        "event_id": event.get("id"),
        "start": start.isoformat(),
        "end": end.isoformat(),
        "label": slot_label(start),
        "meet_link": meet,
        "html_link": event.get("htmlLink"),
        "contact_id": contact.id,
        "opportunity_id": opp.id,
        "invited": attendee is not None,
    }


async def today_events(db: AsyncSession) -> list[dict[str, Any]]:
    """Eventos de hoje na agenda (para a tela Hoje). Sem conexão: lista vazia."""
    conn = await get_connection(db)
    if conn is None:
        return []
    tz = business_tz()
    today = now_local().date()
    data = await _call(
        db,
        "GET",
        f"{_calendar_path(conn)}/events",
        params={
            "timeMin": datetime.combine(today, time(0), tzinfo=tz).isoformat(),
            "timeMax": datetime.combine(today + timedelta(days=1), time(0), tzinfo=tz).isoformat(),
            "singleEvents": "true",
            "orderBy": "startTime",
            "maxResults": 50,
        },
    )
    out = []
    for e in data.get("items", []):
        start = (e.get("start") or {}).get("dateTime") or (e.get("start") or {}).get("date")
        out.append(
            {
                "id": e.get("id"),
                "summary": e.get("summary") or "(sem título)",
                "start": start,
                "all_day": "date" in (e.get("start") or {}),
                "meet_link": e.get("hangoutLink"),
                "html_link": e.get("htmlLink"),
            }
        )
    return out
