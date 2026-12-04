"""Assistente de IA dentro do CRM (ADR-059).

Usa o Claude com as **mesmas tools do servidor MCP** (`app/mcp/tools.py`): as regras, validações e
auditoria são as mesmas da tela e do MCP externo. O loop roda aqui (Messages API) porque as tools
leem e gravam no banco do CRM.

Segurança:
- Tools de leitura rodam direto.
- Tools de escrita (criar contato, tarefa, pausar campanha...) **param o loop**: o front mostra a
  ação e só depois que a pessoa clica em "Executar" ela roda (`approve`). Recusar também é
  respondido ao modelo, que segue a conversa sabendo que não foi feito.
- As tools rodam como o usuário logado (mesmo `Caller` do MCP), com escopo de escrita.
"""

import json
import logging
import uuid
from functools import cache
from typing import Any

import anthropic
import httpx2
from mcp.server.mcpserver import MCPServer

from app.core.clock import today_local
from app.core.config import get_settings
from app.core.errors import AppError
from app.mcp import tools as mcp_tools
from app.mcp.context import Caller, current_caller
from app.mcp.server import INSTRUCTIONS
from app.modules.auth.models import User

logger = logging.getLogger(__name__)

FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_STEPS = 8  # chamadas ao modelo por mensagem (evita loop sem fim)
MAX_HISTORY_BYTES = 600_000

# Nome amigável de cada tool (aparece no chat).
LABELS = {
    "search_contacts": "Buscar contatos",
    "get_contact": "Abrir contato",
    "list_pipelines": "Ver pipelines",
    "list_opportunities": "Listar oportunidades",
    "list_tasks": "Listar tarefas",
    "list_contracts": "Listar contratos",
    "get_contract": "Abrir contrato",
    "get_dashboard_summary": "Resumo do painel",
    "get_marketing_summary": "Resumo de marketing",
    "create_contact": "Criar contato",
    "add_note": "Registrar nota",
    "create_task": "Criar tarefa",
    "create_opportunity": "Criar oportunidade",
    "move_opportunity_stage": "Mover oportunidade",
    "pause_campaign": "Pausar campanha",
    "search_leads": "Buscar leads (gasta créditos)",
    "import_leads": "Importar leads",
}
# Só administradores (mesma regra da tela).
ADMIN_ONLY = {"pause_campaign", "search_leads", "import_leads"}

SYSTEM = (
    INSTRUCTIONS
    + """

Você é o assistente dentro do CRM. Quem conversa com você é da equipe da Integradata.
- Use as tools para consultar dados reais antes de responder; nunca invente números.
- Ações que gravam algo pedem confirmação na tela: chame a tool normalmente (com confirm=true
  quando ela pedir) e a pessoa decide se executa.
- Responda em português do Brasil, direto ao ponto, com listas curtas. Valores em R$.
- Quando citar um registro, inclua o link `url` que a tool devolveu."""
)


@cache
def _server() -> MCPServer:
    """Um servidor MCP só para listar e chamar as tools (sem HTTP)."""
    server = MCPServer(name="CRM Integradata (assistente)")
    mcp_tools.register(server)
    return server


def configured() -> bool:
    return bool(get_settings().anthropic_api_key)


def _client() -> anthropic.AsyncAnthropic:
    key = get_settings().anthropic_api_key
    if not key:
        raise AppError(409, "ai_not_configured", "Configure a ANTHROPIC_API_KEY no servidor.")
    return anthropic.AsyncAnthropic(api_key=key, max_retries=2, http_client=_http_client())


def _http_client() -> httpx2.AsyncClient | None:
    """Os testes trocam por um transporte falso."""
    return None


async def tool_definitions(user: User) -> list[dict[str, Any]]:
    out = []
    for tool in await _server().list_tools():
        if tool.name in ADMIN_ONLY and user.role != "admin":
            continue
        out.append(
            {
                "name": tool.name,
                "description": tool.description or "",
                "input_schema": tool.input_schema,
                "read_only": bool(tool.annotations and tool.annotations.read_only_hint),
            }
        )
    return out


async def _run_tool(
    name: str, args: dict[str, Any], user: User, db_provider: Any
) -> tuple[str, bool]:
    """Executa uma tool do MCP como o usuário logado. Devolve (texto, deu_erro)."""
    token = current_caller.set(
        Caller(
            user_id=user.id,
            api_key_id=uuid.UUID(int=0),  # não há API Key: é a sessão do usuário
            scopes=("read", "write"),
            db_provider=db_provider,
        )
    )
    try:
        result = await _server().call_tool(name, args)
    except Exception as exc:  # erro inesperado vira resposta de erro para o modelo
        logger.exception("tool do assistente falhou", extra={"tool": name})
        return f"Erro ao executar {name}: {exc}", True
    finally:
        current_caller.reset(token)
    content = getattr(result, "content", None) or []
    text = "\n".join(getattr(c, "text", "") for c in content if getattr(c, "text", ""))
    structured = getattr(result, "structured_content", None)
    if not text and structured is not None:
        text = json.dumps(structured, ensure_ascii=False, default=str)
    return text or "(sem resultado)", bool(getattr(result, "is_error", False))


def _blocks(message: dict[str, Any]) -> list[dict[str, Any]]:
    content = message.get("content")
    return content if isinstance(content, list) else []


def _text_of(content: list[dict[str, Any]]) -> str:
    return "\n\n".join(b.get("text", "") for b in content if b.get("type") == "text").strip()


async def chat(
    messages: list[dict[str, Any]],
    approve: list[str],
    user: User,
    db_provider: Any,
) -> dict[str, Any]:
    if len(json.dumps(messages, default=str)) > MAX_HISTORY_BYTES:
        raise AppError(413, "history_too_long", "A conversa ficou longa demais. Comece uma nova.")
    defs = await tool_definitions(user)
    by_name = {d["name"]: d for d in defs}
    api_tools = [{k: d[k] for k in ("name", "description", "input_schema")} for d in defs]
    history = list(messages)
    used: list[dict[str, Any]] = []

    async def run_batch(tool_uses: list[dict[str, Any]], approved: set[str]) -> None:
        results = []
        for block in tool_uses:
            name = block.get("name", "")
            spec = by_name.get(name)
            if spec is None:
                text, error = f"Tool {name} indisponível para este usuário.", True
            elif not spec["read_only"] and block.get("id") not in approved:
                text, error = "A pessoa não autorizou esta ação. Não foi executada.", True
            else:
                text, error = await _run_tool(name, block.get("input") or {}, user, db_provider)
                used.append({"tool": name, "label": LABELS.get(name, name), "ok": not error})
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.get("id"),
                    "content": text,
                    **({"is_error": True} if error else {}),
                }
            )
        history.append({"role": "user", "content": results})

    # Retomada: a última mensagem é do assistente com ações esperando aprovação.
    last = history[-1]
    if last.get("role") == "assistant":
        pending = [b for b in _blocks(last) if b.get("type") == "tool_use"]
        if not pending:
            raise AppError(422, "invalid_history", "Nada para continuar nesta conversa.")
        await run_batch(pending, set(approve))

    client = _client()
    system = SYSTEM + f"\nHoje é {today_local().isoformat()}. Usuário: {user.name}."
    for _ in range(MAX_STEPS):
        try:
            response = await client.beta.messages.create(  # type: ignore[call-overload]
                model=get_settings().assistant_model,
                max_tokens=16000,
                system=system,
                tools=api_tools,
                messages=history,
                output_config={"effort": "medium"},
                betas=[FALLBACK_BETA],
                fallbacks="default",
            )
        except anthropic.RateLimitError as exc:
            raise AppError(
                429, "ai_rate_limited", "A IA está ocupada. Tente em instantes."
            ) from exc
        except anthropic.AuthenticationError as exc:
            raise AppError(502, "ai_auth", "ANTHROPIC_API_KEY inválida.") from exc
        except anthropic.BadRequestError as exc:
            logger.warning("assistente: pedido recusado pela API", extra={"error": str(exc)})
            raise AppError(
                422, "ai_bad_request", "A conversa ficou inválida. Comece uma nova."
            ) from exc
        except anthropic.APIStatusError as exc:
            raise AppError(502, "ai_error", f"Erro da IA ({exc.status_code}).") from exc
        except anthropic.APIConnectionError as exc:
            raise AppError(502, "ai_unreachable", "Não foi possível falar com a IA.") from exc

        # Devolvemos os blocos exatamente como vieram (inclusive raciocínio e fallback).
        content = [b.model_dump(mode="json", exclude_none=True) for b in response.content]
        history.append({"role": "assistant", "content": content})

        if response.stop_reason == "refusal":
            return _out(history, "A IA não pode ajudar com este pedido.", [], used)
        if response.stop_reason == "pause_turn":
            continue
        tool_uses = [b for b in content if b.get("type") == "tool_use"]
        if response.stop_reason != "tool_use" or not tool_uses:
            reply = _text_of(content)
            if response.stop_reason == "max_tokens":
                reply += "\n\n(Resposta cortada por tamanho. Peça para continuar.)"
            return _out(history, reply, [], used)

        writes = [b for b in tool_uses if not by_name.get(b.get("name", ""), {}).get("read_only")]
        writes = [b for b in writes if b.get("name") in by_name]
        if writes:
            pending = [
                {
                    "id": b["id"],
                    "tool": b["name"],
                    "label": LABELS.get(b["name"], b["name"]),
                    "input": b.get("input") or {},
                }
                for b in writes
            ]
            return _out(history, _text_of(content), pending, used)
        await run_batch(tool_uses, set())

    return _out(
        history,
        "Parei aqui para não gastar demais. Diga como quer continuar.",
        [],
        used,
    )


def _out(
    history: list[dict[str, Any]],
    reply: str,
    pending: list[dict[str, Any]],
    used: list[dict[str, Any]],
) -> dict[str, Any]:
    return {"messages": history, "reply": reply, "pending": pending, "tools_used": used}
