"""Partes de IA da busca de leads (Claude, pelo SDK oficial `anthropic`).

1. `interpret`: pedido em português → `Criteria` (structured outputs: o SDK valida no Pydantic).
2. `qualify`: lista de empresas → nota 0-100, motivo e primeira mensagem sugerida.

Modelo: `LEADS_MODEL` (padrão claude-opus-5-5). Com `fallbacks: "default"` a API refaz o pedido
noutro modelo se o primeiro recusar por política (beta server-side-fallback-2026-07-01).
Nos testes, passamos um `httpx2.AsyncClient` (o SDK 2.x usa o httpx2) com transporte simulado.
"""

import json
from typing import Any

import anthropic
import httpx2
from pydantic import BaseModel

from app.core.clock import today_local
from app.core.config import get_settings
from app.core.errors import AppError
from app.modules.leads.schemas import Criteria, QualificationList

FALLBACK_BETA = "server-side-fallback-2026-07-01"

INTERPRET_SYSTEM = """Você ajuda a Integradata (software, automação, dados e growth em Patos de
Minas - MG) a encontrar empresas para prospectar. Converta o pedido do usuário nos critérios de
busca.
- nicho: o tipo de negócio, em português, no singular (ex.: "clínica de estética").
- cidade e uf: se o pedido não disser a cidade, use Patos de Minas / MG.
- filtros.sem_site: true quando o pedido falar em "sem site" ou "não têm site".
- filtros.tem_telefone/tem_instagram: só quando o pedido exigir.
- limite: quantos resultados (padrão 20, máximo 60).
- consulta: o texto para buscar no Google Maps, ex.: "clínica de estética em Patos de Minas, MG".
- pergunta: só preencha se o pedido for ambíguo demais para buscar (ex.: não diz o tipo de negócio).
"""

QUALIFY_SYSTEM = """Você qualifica leads B2B para a Integradata, que vende sites, automação de
WhatsApp, sistemas sob medida, dados e tráfego pago para pequenos negócios do interior de Minas.
Para cada empresa dê:
- score de 0 a 100: chance de precisar e comprar os serviços (sem site próprio, poucas avaliações,
  telefone celular/WhatsApp e bom volume de clientes pesam a favor);
- motivo: uma frase objetiva em português;
- primeira_mensagem: mensagem curta de WhatsApp, cordial, personalizada para o negócio, sem
  promessas exageradas e sem parecer spam. Assine como "equipe da Integradata".
Use exatamente o place_id recebido."""


def _client(http_client: httpx2.AsyncClient | None) -> anthropic.AsyncAnthropic:
    key = get_settings().anthropic_api_key
    if not key:
        raise AppError(409, "ai_not_configured", "Configure a ANTHROPIC_API_KEY no servidor.")
    return anthropic.AsyncAnthropic(api_key=key, http_client=http_client, max_retries=2)


async def _parse[T: BaseModel](
    model_cls: type[T],
    system: str,
    user: str,
    *,
    effort: str,
    http_client: httpx2.AsyncClient | None,
) -> tuple[T, int]:
    """Uma chamada com saída estruturada. Devolve (objeto, tokens usados)."""
    client = _client(http_client)
    # effort: "low" para interpretar (rápido), "medium" para qualificar.
    output_config: Any = {"effort": effort}
    try:
        response = await client.beta.messages.parse(
            model=get_settings().leads_model,
            max_tokens=16000,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_format=model_cls,
            output_config=output_config,
            betas=[FALLBACK_BETA],
            fallbacks="default",
        )
    except anthropic.RateLimitError as exc:
        raise AppError(429, "ai_rate_limited", "A IA está ocupada. Tente em instantes.") from exc
    except anthropic.AuthenticationError as exc:
        raise AppError(502, "ai_auth", "ANTHROPIC_API_KEY inválida.") from exc
    except anthropic.APIStatusError as exc:
        raise AppError(502, "ai_error", f"Erro da IA ({exc.status_code}).") from exc
    except anthropic.APIConnectionError as exc:
        raise AppError(502, "ai_unreachable", "Não foi possível falar com a IA.") from exc
    if response.stop_reason == "refusal" or response.parsed_output is None:
        raise AppError(422, "ai_refused", "A IA não conseguiu interpretar este pedido.")
    usage = response.usage
    return response.parsed_output, int(usage.input_tokens + usage.output_tokens)


async def interpret(
    prompt: str, *, http_client: httpx2.AsyncClient | None = None
) -> tuple[Criteria, int]:
    criteria, tokens = await _parse(
        Criteria,
        INTERPRET_SYSTEM + f"\nHoje é {today_local().isoformat()}.",
        prompt,
        effort="low",
        http_client=http_client,
    )
    criteria.limite = max(1, min(criteria.limite or 20, 60))
    if criteria.uf:
        criteria.uf = criteria.uf.strip().upper()[:2]
    return criteria, tokens


async def qualify(
    criteria: Criteria,
    leads: list[dict[str, Any]],
    *,
    http_client: httpx2.AsyncClient | None = None,
) -> tuple[QualificationList, int]:
    payload = json.dumps({"nicho": criteria.nicho, "empresas": leads}, ensure_ascii=False)
    result, tokens = await _parse(
        QualificationList, QUALIFY_SYSTEM, payload, effort="medium", http_client=http_client
    )
    for q in result.leads:
        q.score = max(0, min(100, int(q.score)))
    return result, tokens
