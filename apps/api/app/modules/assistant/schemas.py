"""Formato do chat com o assistente.

O histórico (`messages`) segue o formato da API do Claude e fica no navegador: o servidor não guarda
conversas. A cada envio o front manda o histórico inteiro de volta, sem alterar nada (os blocos de
raciocínio do modelo precisam voltar exatamente como vieram).
"""

from typing import Any

from pydantic import BaseModel, Field


class ChatIn(BaseModel):
    messages: list[dict[str, Any]] = Field(min_length=1, max_length=200)
    # Ações de escrita pendentes que a pessoa aprovou (ids dos blocos tool_use).
    approve: list[str] = Field(default_factory=list, max_length=20)


class PendingAction(BaseModel):
    id: str
    tool: str
    label: str
    input: dict[str, Any]


class ToolCall(BaseModel):
    tool: str
    label: str
    ok: bool


class ChatOut(BaseModel):
    messages: list[dict[str, Any]]
    reply: str
    pending: list[PendingAction]
    tools_used: list[ToolCall]


class StatusOut(BaseModel):
    configured: bool
    model: str
    tools: list[dict[str, Any]]
