import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class StatusOut(BaseModel):
    configured: bool  # existe cliente OAuth (salvo na tela ou no .env)
    client_source: str | None = None  # "crm" (salvo na tela) | "env" (.env do servidor)
    client_id: str | None = None  # não é segredo; ajuda a conferir qual cliente está em uso
    connected: bool
    email: str | None = None
    status: str | None = None
    last_error: str | None = None
    connected_at: datetime | None = None
    redirect_uri: str


class ClientIn(BaseModel):
    """Cliente OAuth criado no Google Cloud (tipo "Aplicativo da Web")."""

    client_id: str = Field(min_length=20, max_length=200)
    client_secret: str = Field(min_length=10, max_length=200)


class Slot(BaseModel):
    start: datetime
    end: datetime
    label: str  # "qua, 03/12 às 10:00" (para o agente repetir ao lead)


class MeetingIn(BaseModel):
    phone: str = Field(min_length=8, max_length=30)
    start: datetime  # ISO; sem fuso = horário de Brasília
    duration_min: int | None = Field(default=None, ge=15, le=240)
    topic: str | None = Field(default=None, max_length=500)
    email: EmailStr | None = None
    name: str | None = Field(default=None, max_length=200)


class MeetingOut(BaseModel):
    event_id: str | None
    start: datetime
    end: datetime
    label: str
    meet_link: str | None
    html_link: str | None
    contact_id: uuid.UUID
    opportunity_id: uuid.UUID
    invited: bool


class EventOut(BaseModel):
    id: str | None
    summary: str
    start: str | None
    all_day: bool
    meet_link: str | None
    html_link: str | None
