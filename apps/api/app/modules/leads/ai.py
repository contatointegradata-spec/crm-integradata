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
from app.modules.leads.schemas import CnpjCriteria, Criteria, QualificationList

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
Use exatamente o place_id recebido.
Quando "fonte" for "cnpj" (base da Receita Federal, sem dados do Google): não há site nem
avaliações; empresa aberta há pouco tempo, celular e e-mail próprios pesam a favor; contato
marcado como "provavel_contador" pesa contra (o telefone/e-mail pode ser do escritório de
contabilidade, não do dono). Não diga na mensagem que a empresa não tem site."""

INTERPRET_CNPJ_SYSTEM = """Você ajuda a Integradata (software, automação, dados e growth em Patos
de Minas - MG) a encontrar empresas para prospectar na base pública de CNPJ da Receita Federal.
Converta o pedido do usuário nos critérios de busca.
- nicho: o tipo de negócio, em português (ex.: "clínica médica").
- cidade e uf: se o pedido não disser a cidade, use Patos de Minas / MG. Cidade por extenso.
- cnaes: as atividades (CNAE da atividade principal) que representam o nicho, escolhidas SÓ da
  lista abaixo. Use o código de 7 dígitos ou um prefixo de 4 ou 5 dígitos para pegar a classe
  inteira. Inclua todas as subclasses que fazem sentido para o pedido e nenhuma que não faça
  (ex.: "clínicas" sem falar de dentista não inclui odontologia).
- filtros.com_celular: quando pedir WhatsApp/celular. com_telefone, com_email: só se exigir.
- filtros.sem_contador: quando pedir contato direto ("sem contador", "contato do dono").
- filtros.portes: "mei", "me", "epp" ou "demais" só quando o pedido falar de porte.
- filtros.aberta_desde/aberta_ate: datas AAAA-MM-DD quando falar de empresas novas ou abertas
  num período (ex.: "abertas nos últimos 6 meses" = hoje menos 6 meses).
- filtros.bairro: só se citar um bairro. filtros.nome_contem: só se pedir uma palavra no nome.
- filtros.incluir_cnae_secundario: só se pedir também quem tem a atividade como secundária.
- limite: máximo de empresas (padrão 300, até 1000).
- pergunta: só se o pedido for ambíguo demais (ex.: não diz o tipo de negócio).

Mapeamentos que a equipe já usa (exemplos): clínicas 8630501, 8630502, 8630503, 8630506,
8630507, 8630599 · dentistas 8630504 · academias 9313100 · imobiliárias 6821801, 6821802,
6822600 · oficinas 4520 · restaurantes 5611 · mercados 4711, 4712 · farmácias 47717 ·
barbearias e salões 9602 · hotéis 5510, 5590 · veterinárias 7500 · agronegócio 4683, 4623,
4661, 0161, 0162.

Lista de CNAEs (código e descrição):
"""


def ensure_configured() -> None:
    if not get_settings().anthropic_api_key:
        raise AppError(409, "ai_not_configured", "Configure a ANTHROPIC_API_KEY no servidor.")


def _client(http_client: httpx2.AsyncClient | None) -> anthropic.AsyncAnthropic:
    ensure_configured()
    key = get_settings().anthropic_api_key
    return anthropic.AsyncAnthropic(api_key=key, http_client=http_client, max_retries=2)


async def _parse[T: BaseModel](
    model_cls: type[T],
    system: str | list[dict[str, Any]],
    user: str,
    *,
    effort: str,
    http_client: httpx2.AsyncClient | None,
) -> tuple[T, int]:
    """Uma chamada com saída estruturada. Devolve (objeto, tokens usados)."""
    client = _client(http_client)
    # effort: "low" para interpretar (rápido), "medium" para qualificar.
    output_config: Any = {"effort": effort}
    # Texto simples ou blocos (com cache_control na lista de CNAEs): o SDK aceita os dois.
    system_param: Any = system
    try:
        response = await client.beta.messages.parse(
            model=get_settings().leads_model,
            max_tokens=16000,
            system=system_param,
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
    # Tokens "equivalentes" para o custo: gravar no cache custa 1,25x e ler dele, 0,1x.
    written = getattr(usage, "cache_creation_input_tokens", None) or 0
    read = getattr(usage, "cache_read_input_tokens", None) or 0
    tokens = usage.input_tokens + usage.output_tokens + written * 1.25 + read * 0.1
    return response.parsed_output, int(tokens)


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


async def interpret_cnpj(
    prompt: str,
    cnaes: list[tuple[str, str]],
    *,
    http_client: httpx2.AsyncClient | None = None,
) -> tuple[CnpjCriteria, int]:
    """Pedido -> critérios para a base de CNPJ, com a lista oficial de CNAEs no prompt.

    A lista (~25 mil tokens) é a mesma em todas as buscas do mês: vai num bloco com
    `cache_control`, e as buscas seguintes pagam 10% por ela. A data fica num bloco à parte
    para não invalidar o cache.
    """
    catalog = "\n".join(f"{code} {label}" for code, label in cnaes)
    system: list[dict[str, Any]] = [
        {
            "type": "text",
            "text": INTERPRET_CNPJ_SYSTEM + catalog,
            "cache_control": {"type": "ephemeral"},
        },
        {"type": "text", "text": f"Hoje é {today_local().isoformat()}."},
    ]
    criteria, tokens = await _parse(
        CnpjCriteria, system, prompt, effort="low", http_client=http_client
    )
    criteria.limite = max(1, min(criteria.limite or 300, 1000))
    if criteria.uf:
        criteria.uf = criteria.uf.strip().upper()[:2]
    return criteria, tokens


async def qualify(
    criteria: Criteria | CnpjCriteria,
    leads: list[dict[str, Any]],
    *,
    http_client: httpx2.AsyncClient | None = None,
    source: str = "places",
) -> tuple[QualificationList, int]:
    body: dict[str, Any] = {"nicho": criteria.nicho, "empresas": leads}
    if source != "places":
        body["fonte"] = source
    payload = json.dumps(body, ensure_ascii=False)
    result, tokens = await _parse(
        QualificationList, QUALIFY_SYSTEM, payload, effort="medium", http_client=http_client
    )
    for q in result.leads:
        q.score = max(0, min(100, int(q.score)))
    return result, tokens
