"""Prospecção por nicho: roteiros (nichos), fila de envios e configurações.

Como funciona (ADR-064):
1. Cada nicho está ligado a uma tag. Ao criar o nicho, o CRM cria a automação
   "Prospecção · <tag>" (gatilho "Tag adicionada à empresa" → ação "Prospectar no WhatsApp").
2. Marcar empresas com a tag põe cada uma na fila (`ProspectItem`, status `queued`).
3. O job `prospect_dispatch` (a cada minuto) libera um item por vez, respeitando a janela de
   horário, o limite diário e um intervalo aleatório entre envios, e emite o evento
   `prospect.due` para o n8n (fluxo 09), que escreve a mensagem com IA e envia pelo WhatsApp.
4. O n8n confirma: `/prospecting/items/{id}/sent`, `/skipped` (sem WhatsApp) ou `/failed`.
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TimestampMixin, UUIDPkMixin

# queued → dispatched (evento enviado ao n8n) → sent | test | skipped | failed
# cancelled: tirado da fila pela tela.
ITEM_STATUSES = ("queued", "dispatched", "sent", "test", "skipped", "failed", "cancelled")
# Enquanto o item está num destes, a empresa não entra de novo na fila do mesmo nicho.
BLOCKING_STATUSES = ("queued", "dispatched", "sent")


class Niche(UUIDPkMixin, TimestampMixin, Base):
    """Roteiro de abordagem de um nicho (lido pela IA do n8n na 1ª mensagem e no atendimento)."""

    __tablename__ = "prospect_niches"

    tag_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("tags.id", ondelete="CASCADE"), unique=True
    )
    name: Mapped[str] = mapped_column(String(100))
    pains: Mapped[str | None] = mapped_column(Text)  # dores típicas do nicho
    offer: Mapped[str | None] = mapped_column(Text)  # o que a Integradata oferece a ele
    tone: Mapped[str | None] = mapped_column(String(200))  # tom de voz
    instructions: Mapped[str | None] = mapped_column(Text)  # regras extras para a IA
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Automação criada junto com o nicho (some se o nicho for excluído).
    automation_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("automations.id", ondelete="SET NULL")
    )


class ProspectItem(UUIDPkMixin, TimestampMixin, Base):
    """Uma empresa na fila de primeira mensagem de um nicho."""

    __tablename__ = "prospect_items"

    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    niche_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("prospect_niches.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)
    reason: Mapped[str | None] = mapped_column(String(300))  # por que pulou/falhou
    test_mode: Mapped[bool] = mapped_column(Boolean, default=False)
    # Número para onde a mensagem foi (no modo teste, o do dono).
    phone: Mapped[str | None] = mapped_column(String(20), index=True)
    message: Mapped[str | None] = mapped_column(Text)  # texto que a IA escreveu
    contact_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("contacts.id", ondelete="SET NULL")
    )
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    gap_s: Mapped[int] = mapped_column(Integer, default=0)  # espera sorteada até o próximo envio
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProspectSettings(UUIDPkMixin, TimestampMixin, Base):
    """Configuração única (uma linha) do ritmo de envios."""

    __tablename__ = "prospect_settings"

    # Modo teste: TODAS as mensagens vão para `test_phone`, ignorando a janela de horário.
    test_mode: Mapped[bool] = mapped_column(Boolean, default=True)
    test_phone: Mapped[str | None] = mapped_column(String(20))
    paused: Mapped[bool] = mapped_column(Boolean, default=False)
    daily_limit: Mapped[int] = mapped_column(Integer, default=30)
    start_hour: Mapped[int] = mapped_column(Integer, default=9)  # horário de Brasília
    end_hour: Mapped[int] = mapped_column(Integer, default=17)  # exclusivo (até 16:59)
    weekdays_only: Mapped[bool] = mapped_column(Boolean, default=True)
    min_gap_minutes: Mapped[int] = mapped_column(Integer, default=5)
    max_gap_minutes: Mapped[int] = mapped_column(Integer, default=10)
