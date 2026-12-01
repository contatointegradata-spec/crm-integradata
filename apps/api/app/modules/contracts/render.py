"""Texto do contrato: variáveis {{...}}, sanitização do HTML e geração do PDF.

- As variáveis são trocadas pelos dados do contrato, já escapados (um "<" no nome do
  cliente não vira HTML).
- O HTML do editor passa por uma lista de tags permitidas (nh3): sem <script>, sem
  eventos onclick, sem iframes.
- O PDF (WeasyPrint) não busca nada na internet: imagens/arquivos externos são
  bloqueados (evita SSRF por um template malicioso).
"""

import html
import re
from datetime import date
from typing import TYPE_CHECKING, Any

import nh3

from app.core.clock import today_local
from app.core.config import get_settings
from app.core.extenso import currency_words
from app.core.money import brl
from app.core.text import format_cnpj, format_phone

if TYPE_CHECKING:
    from app.modules.contracts.models import Contract

ALLOWED_TAGS = {
    "p",
    "br",
    "h1",
    "h2",
    "h3",
    "h4",
    "strong",
    "b",
    "em",
    "i",
    "u",
    "s",
    "ul",
    "ol",
    "li",
    "blockquote",
    "hr",
    "a",
    "span",
    "mark",
    "table",
    "thead",
    "tbody",
    "tr",
    "th",
    "td",
    "code",
}
ALLOWED_ATTRS = {
    "a": {"href", "target"},
    "span": {"class", "data-variable"},
    "*": {"style"},
}

TYPE_LABELS = {
    "fixed_project": "Projeto fechado",
    "recurring": "Recorrência",
    "consulting": "Consultoria",
    "maintenance": "Manutenção",
}
PAYMENT_LABELS = {
    "pix": "Pix",
    "boleto": "Boleto",
    "transfer": "Transferência bancária",
    "card": "Cartão",
    "other": "Outro",
}
INDEX_LABELS = {
    "none": "sem reajuste",
    "ipca": "IPCA",
    "igpm": "IGP-M",
    "inpc": "INPC",
    "fixed": "percentual fixo",
}
MONTHS = [
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
]

# Variáveis disponíveis no editor (chave -> descrição). A ordem é a dos chips na tela.
VARIABLES: dict[str, str] = {
    "cliente.nome": "Nome do contato",
    "cliente.email": "E-mail do contato",
    "cliente.telefone": "Telefone do contato",
    "cliente.cargo": "Cargo do contato",
    "empresa.nome": "Nome fantasia do cliente",
    "empresa.razao_social": "Razão social do cliente",
    "empresa.cnpj": "CNPJ do cliente",
    "empresa.endereco": "Endereço do cliente",
    "empresa.cidade": "Cidade do cliente",
    "empresa.uf": "UF do cliente",
    "empresa.cep": "CEP do cliente",
    "contrato.numero": "Número (INT-2026-0001)",
    "contrato.titulo": "Título do contrato",
    "contrato.tipo": "Tipo do contrato",
    "valor": "Valor total (R$)",
    "valor_extenso": "Valor total por extenso",
    "valor_mensal": "Valor mensal (R$)",
    "valor_mensal_extenso": "Valor mensal por extenso",
    "parcelas": "Número de parcelas",
    "forma_pagamento": "Forma de pagamento",
    "condicoes_pagamento": "Condições de pagamento",
    "primeiro_vencimento": "Vencimento da 1ª parcela",
    "vigencia_inicio": "Início da vigência",
    "vigencia_fim": "Fim da vigência",
    "vigencia_meses": "Vigência em meses",
    "renovacao_automatica": "Renovação automática (sim/não)",
    "indice_reajuste": "Índice de reajuste",
    "contratada.nome": "Razão social da Integradata",
    "contratada.cnpj": "CNPJ da Integradata",
    "contratada.endereco": "Endereço da Integradata",
    "contratada.email": "E-mail da Integradata",
    "contratada.telefone": "Telefone da Integradata",
    "data_hoje": "Data de hoje por extenso",
    "cidade_data": "Cidade e data (para assinatura)",
}

_VAR_RE = re.compile(r"\{\{\s*([a-z_]+(?:\.[a-z_]+)?)\s*\}\}")


def sanitize_html(raw: str) -> str:
    return nh3.clean(
        raw or "",
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRS,
        filter_style_properties={"text-align"},
        link_rel="noopener noreferrer",
        url_schemes={"http", "https", "mailto"},
    )


def date_long(d: date) -> str:
    return f"{d.day} de {MONTHS[d.month - 1]} de {d.year}"


def _fmt_date(d: date | None) -> str:
    return d.strftime("%d/%m/%Y") if d else ""


def _months_between(start: date | None, end: date | None) -> str:
    if not start or not end:
        return ""
    months = (
        (end.year - start.year) * 12 + end.month - start.month + (1 if end.day >= start.day else 0)
    )
    return str(max(months, 0))


def context_for(contract: "Contract") -> dict[str, str]:
    s = get_settings()
    contact = contract.contact
    company = contract.company
    email = contact.emails[0].email if contact and contact.emails else ""
    phone = format_phone(contact.phones[0].phone) if contact and contact.phones else ""
    today = today_local()
    address = ""
    if company:
        city = f"{company.city}/{company.state}" if company.city and company.state else company.city
        address = ", ".join(p for p in [company.address, city, company.zip_code] if p)
    return {
        "cliente.nome": contact.name if contact else (company.name if company else ""),
        "cliente.email": email,
        "cliente.telefone": phone,
        "cliente.cargo": (contact.job_title or "") if contact else "",
        "empresa.nome": company.name if company else "",
        "empresa.razao_social": (company.legal_name or company.name) if company else "",
        "empresa.cnpj": format_cnpj(company.cnpj) if company and company.cnpj else "",
        "empresa.endereco": address,
        "empresa.cidade": (company.city or "") if company else "",
        "empresa.uf": (company.state or "") if company else "",
        "empresa.cep": (company.zip_code or "") if company else "",
        "contrato.numero": contract.number,
        "contrato.titulo": contract.title,
        "contrato.tipo": TYPE_LABELS.get(contract.contract_type, contract.contract_type),
        "valor": brl(contract.value) if contract.value is not None else "",
        "valor_extenso": currency_words(contract.value) if contract.value is not None else "",
        "valor_mensal": brl(contract.monthly_value) if contract.monthly_value is not None else "",
        "valor_mensal_extenso": (
            currency_words(contract.monthly_value) if contract.monthly_value is not None else ""
        ),
        "parcelas": str(contract.installments_count or ""),
        "forma_pagamento": PAYMENT_LABELS.get(contract.payment_method or "", ""),
        "condicoes_pagamento": contract.payment_terms or "",
        "primeiro_vencimento": _fmt_date(contract.first_due_date),
        "vigencia_inicio": _fmt_date(contract.start_date),
        "vigencia_fim": _fmt_date(contract.end_date) or "prazo indeterminado",
        "vigencia_meses": _months_between(contract.start_date, contract.end_date),
        "renovacao_automatica": "sim" if contract.auto_renew else "não",
        "indice_reajuste": INDEX_LABELS.get(contract.readjustment_index, ""),
        "contratada.nome": s.company_legal_name,
        "contratada.cnpj": format_cnpj(s.company_cnpj) if s.company_cnpj else "",
        "contratada.endereco": s.company_address,
        "contratada.email": s.company_email,
        "contratada.telefone": s.company_phone,
        "data_hoje": date_long(today),
        "cidade_data": f"{s.company_city}, {date_long(today)}",
    }


def render(template_html: str, context: dict[str, Any]) -> str:
    """Troca as variáveis. Desconhecidas ou vazias ficam destacadas para revisão."""

    def replace(match: re.Match[str]) -> str:
        key = match.group(1)
        value = context.get(key)
        if value:
            return html.escape(str(value))
        label = VARIABLES.get(key, key)
        return f'<mark class="var-missing">[{html.escape(label)}]</mark>'

    return _VAR_RE.sub(replace, sanitize_html(template_html))


def missing_variables(body_html: str) -> int:
    return body_html.count('class="var-missing"')


PDF_CSS = """
@page {
  size: A4;
  margin: 22mm 20mm 22mm 20mm;
  @bottom-left { content: "%(number)s"; font-size: 8pt; color: #868D9C; }
  @bottom-right {
    content: "Página " counter(page) " de " counter(pages); font-size: 8pt; color: #868D9C;
  }
}
body { font-family: "DejaVu Sans", "Liberation Sans", Arial, sans-serif; font-size: 10pt;
       line-height: 1.55; color: #1A1D29; }
h1 { font-size: 15pt; font-weight: 600; text-align: center; margin: 0 0 14pt; }
h2 { font-size: 11.5pt; font-weight: 600; margin: 16pt 0 6pt; }
h3, h4 { font-size: 10.5pt; font-weight: 600; margin: 12pt 0 4pt; }
p { margin: 0 0 7pt; text-align: justify; }
ul, ol { margin: 0 0 8pt 16pt; padding: 0; }
blockquote { margin: 8pt 0; padding-left: 10pt; border-left: 2px solid #DCDFE5; color: #5B6172; }
table { width: 100%%; border-collapse: collapse; margin: 8pt 0; }
td, th { border: 1px solid #DCDFE5; padding: 4pt 6pt; }
hr { border: 0; border-top: 1px solid #DCDFE5; margin: 14pt 0; }
mark.var-missing { background: #FFFAEB; color: #B54708; }
"""


def _block_remote(url: str, *args: Any, **kwargs: Any) -> dict[str, Any]:
    # Nenhum recurso externo no PDF (só o que está no próprio HTML).
    raise ValueError(f"recurso externo bloqueado: {url[:60]}")


def to_pdf(contract: "Contract") -> bytes:
    from weasyprint import CSS, HTML  # import tardio: só carrega pango quando gera PDF

    document = (
        f"<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'>"
        f"<title>{html.escape(contract.number)} — {html.escape(contract.title)}</title></head>"
        f"<body>{sanitize_html(contract.body_html)}</body></html>"
    )
    css = CSS(string=PDF_CSS % {"number": html.escape(contract.number).replace('"', "")})
    pdf: bytes = HTML(string=document, url_fetcher=_block_remote).write_pdf(stylesheets=[css])
    return pdf
