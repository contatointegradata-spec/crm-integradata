"""Busca de leads pela base de CNPJ da Receita Federal (gratuita) e cadastro em Empresas.

pedido -> Claude escolhe cidade + atividades (CNAE, da lista oficial) + filtros
       -> consulta local na base (cnpj_base: só ativas, cópia mensal)
       -> sinais de contato: celular, e-mail/telefone de contador, DDD de fora, empresa nova
       -> ordem pelos sinais; Claude dá nota e mensagem para as 40 melhores (opcional)
       -> você escolhe -> "Cadastrar em Empresas": SEM tag, SEM contato, SEM oportunidade.
          Cadastrar uma empresa não dispara automação nem webhook (só nota na linha do tempo e
          auditoria), então nenhum fluxo do n8n começa sozinho (ADR-063).
"""

import asyncio
import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import text
from app.core.clock import today_local
from app.core.errors import AppError
from app.modules.audit.service import record_audit
from app.modules.auth.models import User
from app.modules.companies import service as companies_service
from app.modules.companies.models import Company
from app.modules.companies.schemas import CompanyIn
from app.modules.contacts import service as contacts_service
from app.modules.leads import ai, cnpj_base
from app.modules.leads.models import LeadResult, LeadSearch
from app.modules.leads.schemas import CnpjCriteria

DEFAULT_CITY, DEFAULT_UF = "Patos de Minas", "MG"
QUALIFY_MAX = 40  # a IA avalia só as N melhores pela ordem dos sinais (custo)
SHARED_MIN = 3  # mesmo e-mail/telefone em 3+ empresas da cidade = provável contador
SOURCE_LABEL = "Busca de leads (CNPJ)"

# Códigos dos sinais (o front tem os textos).
SIGNALS = (
    "celular",  # celular de 9 dígitos (provável WhatsApp)
    "celular_9",  # número antigo de 8 dígitos: o 9 foi incluído
    "email_contador",  # o e-mail parece de escritório de contabilidade
    "contato_compartilhado",  # telefone/e-mail repetido em várias empresas da cidade
    "ddd_de_fora",  # DDD diferente do da cidade
    "aberta_recente",  # aberta há menos de 1 ano
    "mei",
    "filial",
)
SIZES = ("mei", "me", "epp", "demais")
SIZE_LABELS = {
    "mei": "MEI",
    "me": "Microempresa",
    "epp": "Empresa de pequeno porte",
    "demais": "Demais portes",
}
PORTE = {"01": "me", "03": "epp", "05": "demais"}
ACCOUNTANT_HINTS = (
    "contab", "contador", "contadora", "escritorio", "assessoria", "fiscal", "tributar",
    "consultoria", "consultor",
)  # fmt: skip
FREE_MAIL = (
    "gmail.com", "hotmail.com", "outlook.com", "yahoo.com", "yahoo.com.br", "bol.com.br",
    "uol.com.br", "terra.com.br", "live.com", "icloud.com", "msn.com", "ig.com.br",
)  # fmt: skip


# --- Normalização de cada empresa ----------------------------------------------------------


def parse_phone(ddd: Any, number: Any) -> tuple[str | None, bool, bool]:
    """(E.164, é celular?, o 9 foi incluído?). Números inválidos viram None.

    A base guarda muitos celulares antigos com 8 dígitos (antes do 9º dígito, 2016); começar
    com 6-9 era faixa de celular, então incluímos o 9 e marcamos o sinal "celular_9".
    """
    d = text.digits(str(ddd or "")).lstrip("0")
    n = text.digits(str(number or ""))
    if len(d) != 2 or not n:
        return None, False, False
    added = False
    if len(n) == 8:
        if n[0] in "6789":
            n, added = "9" + n, True
        elif n[0] not in "2345":  # fixo começa com 2 a 5
            return None, False, False
    elif len(n) != 9 or n[0] != "9":
        return None, False, False
    e164 = text.normalize_phone(d + n)
    if not e164:
        return None, False, False
    return e164, text.is_br_mobile(e164), added


def _date(raw: Any) -> date | None:
    d = text.digits(str(raw or ""))
    if len(d) != 8:
        return None
    try:
        return date(int(d[:4]), int(d[4:6]), int(d[6:]))
    except ValueError:
        return None


def _address(row: dict[str, Any]) -> str | None:
    street = " ".join(p for p in (row.get("tipo_logradouro"), row.get("logradouro")) if p)
    parts = [street, row.get("numero"), row.get("complemento"), row.get("bairro")]
    out = ", ".join(str(p).strip() for p in parts if p and str(p).strip())
    out = " ".join(out.split())
    return out[:300] or None


def size_of(row: dict[str, Any]) -> str | None:
    if row.get("mei"):
        return "mei"
    return PORTE.get(str(row.get("porte") or ""))


def email_kind(email: str | None, cnae: str) -> str | None:
    """ "provavel_contador", "gratuito" (gmail etc.) ou "dominio_proprio"."""
    if not email:
        return None
    if any(h in email for h in ACCOUNTANT_HINTS) and not cnae.startswith("692"):
        return "provavel_contador"
    domain = email.rsplit("@", 1)[-1]
    return "gratuito" if domain in FREE_MAIL else "dominio_proprio"


def to_result(
    row: dict[str, Any], *, labels: dict[str, str], city: str, uf: str, local_ddd: str | None
) -> dict[str, Any]:
    cnae = str(row.get("cnae") or "")
    p1, mob1, add1 = parse_phone(row.get("ddd1"), row.get("tel1"))
    p2, mob2, add2 = parse_phone(row.get("ddd2"), row.get("tel2"))
    if p2 == p1:
        p2 = None
    # O celular vai primeiro: é o que importa para WhatsApp.
    if p2 and mob2 and not mob1:
        p1, p2, mob1, mob2, add1, add2 = p2, p1, mob2, mob1, add2, add1
    email = (row.get("email") or "").strip().lower() or None
    if email and not text.normalize_email_address(email):
        email = None
    kind = email_kind(email, cnae)
    shared_email = email is not None and int(row.get("email_shared") or 0) >= SHARED_MIN
    shared_phone = int(row.get("tel1_shared") or 0) >= SHARED_MIN or (
        int(row.get("tel2_shared") or 0) >= SHARED_MIN
    )
    opened = _date(row.get("inicio"))
    size = size_of(row)

    signals: list[str] = []
    if mob1 or mob2:
        signals.append("celular")
    if (add1 and mob1) or (add2 and mob2):
        signals.append("celular_9")
    if kind == "provavel_contador":
        signals.append("email_contador")
    if shared_email or shared_phone:
        signals.append("contato_compartilhado")
    ddds = {p[3:5] for p in (p1, p2) if p}
    if local_ddd and ddds and local_ddd not in ddds:
        signals.append("ddd_de_fora")
    if opened and (today_local() - opened).days <= 365:
        signals.append("aberta_recente")
    if size == "mei":
        signals.append("mei")
    if row.get("matriz") is False:
        signals.append("filial")

    # Ordem: contato direto vale mais que contato de contador; empresa nova é bom sinal.
    rank = 0
    if mob1 or mob2:
        rank += 15 if shared_phone else 40
    elif p1:
        rank += 5 if shared_phone else 20
    if email:
        rank += 3 if (kind == "provavel_contador" or shared_email) else 15
    if "ddd_de_fora" in signals:
        rank -= 10
    if opened:
        age = (today_local() - opened).days
        rank += 10 if age <= 365 else 5 if age <= 3 * 365 else 0
    if row.get("matriz") is not False:
        rank += 3

    cnpj = str(row.get("cnpj") or "")
    name = (row.get("nome_fantasia") or "").strip() or (row.get("razao_social") or "").strip()
    return {
        "place_id": f"cnpj:{cnpj}",
        "cnpj": cnpj,
        "name": (name or "(sem nome cadastrado)")[:300],
        "legal_name": ((row.get("razao_social") or "").strip() or None),
        "address": _address(row),
        "city": city,
        "state": uf,
        "phone": p1,
        "phone2": p2,
        "is_mobile": bool(mob1),
        "email": email,
        "cnae": cnae[:7] or None,
        "cnae_label": (labels.get(cnae) or "")[:300] or None,
        "size": size,
        "opened_on": opened,
        "signals": signals,
        "rank": rank,
        # Para o filtro "sem contador": tem algum contato que não parece do contador?
        "_clean_contact": bool(
            (p1 and not shared_phone)
            or (email and kind != "provavel_contador" and not shared_email)
        ),
        "_zip": text.digits(str(row.get("cep") or ""))[:8] or None,
        "_email_kind": kind,
        "_bairro": row.get("bairro"),
    }


def passes(r: dict[str, Any], c: CnpjCriteria) -> bool:
    f = c.filtros
    if f.com_telefone and not (r["phone"] or r["phone2"]):
        return False
    if f.com_celular and "celular" not in r["signals"]:
        return False
    if f.com_email and not r["email"]:
        return False
    if f.sem_contador and not r["_clean_contact"]:
        return False
    portes = [p for p in f.portes if p in SIZES]
    return not (portes and r["size"] not in portes)


# --- Critérios -----------------------------------------------------------------------------


def resolve_cnaes(
    prefixes: list[str], catalog: list[tuple[str, str]]
) -> tuple[list[str], list[dict[str, str]]]:
    """Fica só com prefixos que existem na lista oficial (a IA pode inventar código)."""
    clean: list[str] = []
    for p in prefixes:
        d = text.digits(str(p))[:7]
        if len(d) >= 2 and any(code.startswith(d) for code, _ in catalog) and d not in clean:
            clean.append(d)
    # Remove prefixos cobertos por outro mais curto (ex.: 8630 já cobre 8630501).
    clean = [p for p in clean if not any(o != p and p.startswith(o) for o in clean)]
    covered = [
        {"codigo": code, "descricao": label}
        for code, label in catalog
        if any(code.startswith(p) for p in clean)
    ]
    return clean, covered


def _iso_to_receita(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10]).strftime("%Y%m%d")
    except ValueError:
        return None


# --- Busca ---------------------------------------------------------------------------------


async def search(
    db: AsyncSession,
    prompt: str,
    user: User,
    *,
    qualify: bool = True,
    ai_http: Any = None,
) -> LeadSearch:
    from app.modules.leads.service import AI_USD_PER_MTOK, check_budget

    # Mesma ordem de erros da busca pelo Google: primeiro a chave da IA, depois a base.
    ai.ensure_configured()
    await check_budget(db)
    base = cnpj_base.require_current()
    folder = base["path"]
    catalog, _ = await asyncio.to_thread(cnpj_base.lookup_tables, folder)
    criteria, tokens = await ai.interpret_cnpj(prompt, catalog, http_client=ai_http)
    if criteria.pergunta:
        raise AppError(422, "needs_detail", criteria.pergunta)

    city = (criteria.cidade or "").strip() or DEFAULT_CITY
    uf = (criteria.uf or "").strip().upper() or DEFAULT_UF
    if uf not in text.UF_LIST:
        raise AppError(422, "invalid_uf", f'Não reconheci o estado "{uf}".')
    codes, similar = cnpj_base.municipality_codes(folder, city)
    if not codes:
        hint = f" Você quis dizer: {', '.join(similar)}?" if similar else ""
        raise AppError(422, "city_not_found", f'Não achei a cidade "{city}" na Receita.{hint}')
    prefixes, covered = resolve_cnaes(criteria.cnaes, catalog)
    if not prefixes:
        raise AppError(
            422,
            "needs_detail",
            "Não consegui ligar o pedido a uma atividade da Receita (CNAE). Diga o tipo de "
            "negócio, ex.: clínicas, academias, imobiliárias.",
        )
    criteria.cnaes = prefixes

    f = criteria.filtros
    rows, local_ddd = await asyncio.to_thread(
        cnpj_base.query_city,
        folder,
        uf=uf,
        municipios=codes,
        cnae_prefixes=prefixes,
        secondary=f.incluir_cnae_secundario,
        opened_from=_iso_to_receita(f.aberta_desde),
        opened_to=_iso_to_receita(f.aberta_ate),
        bairro=(f.bairro or "").strip() or None,
        name_contains=(f.nome_contem or "").strip() or None,
    )
    labels = dict(catalog)
    all_rows = [to_result(r, labels=labels, city=city, uf=uf, local_ddd=local_ddd) for r in rows]
    kept = [r for r in all_rows if passes(r, criteria)]
    kept.sort(key=lambda r: (-r["rank"], r["name"]))
    kept = kept[: criteria.limite]

    # Já está no CRM? (empresa pelo CNPJ; contato pelo telefone/e-mail)
    existing_company: dict[str, uuid.UUID] = {}
    cnpjs = [r["cnpj"] for r in kept]
    for i in range(0, len(cnpjs), 500):
        found = await db.execute(
            select(Company.cnpj, Company.id).where(
                Company.cnpj.in_(cnpjs[i : i + 500]), Company.deleted_at.is_(None)
            )
        )
        existing_company.update({c: cid for c, cid in found.all() if c})
    existing_contact: dict[str, uuid.UUID] = {}
    phones = sorted({p for r in kept for p in (r["phone"], r["phone2"]) if p})
    if phones:
        for c in await contacts_service.find_by_emails_or_phones(db, [], phones):
            for p in c.phones:
                existing_contact[p.phone] = c.id

    qualified = False
    if qualify and kept:
        brief = [
            {
                "place_id": r["place_id"],
                "nome": r["name"],
                "razao_social": r["legal_name"],
                "atividade": r["cnae_label"],
                "porte": SIZE_LABELS.get(r["size"] or ""),
                "aberta_em": r["opened_on"].isoformat() if r["opened_on"] else None,
                "bairro": r["_bairro"],
                "celular": "celular" in r["signals"],
                "telefone": bool(r["phone"]),
                "email": r["_email_kind"],
                "provavel_contador": "contato_compartilhado" in r["signals"]
                or "email_contador" in r["signals"],
            }
            for r in kept[:QUALIFY_MAX]
        ]
        result, more = await ai.qualify(criteria, brief, http_client=ai_http, source="cnpj")
        tokens += more
        by_id = {q.place_id: q for q in result.leads}
        for r in kept:
            q = by_id.get(r["place_id"])
            if q:
                r.update(score=q.score, reason=q.motivo, first_message=q.primeira_mensagem)
        qualified = True

    cost = AI_USD_PER_MTOK * tokens / Decimal(1_000_000)
    summary = f"{criteria.nicho} em {city} - {uf} · {len(covered)} atividade(s) da Receita"
    record = LeadSearch(
        prompt=prompt,
        source="cnpj",
        criteria={
            **criteria.model_dump(),
            "cidade": city,
            "uf": uf,
            "consulta": summary,
            "competencia": base.get("competencia"),
            "cnaes_resolvidos": covered[:80],
        },
        status="done",
        found=len(rows),
        results_count=len(kept),
        places_calls=0,
        ai_tokens=tokens,
        cost_usd=cost.quantize(Decimal("0.0001")),
        qualified=qualified,
        created_by_id=user.id,
    )
    db.add(record)
    await db.flush()
    for r in kept:
        contact_id = existing_contact.get(r["phone"] or "") or existing_contact.get(
            r["phone2"] or ""
        )
        db.add(
            LeadResult(
                search_id=record.id,
                status="new",
                existing_company_id=existing_company.get(r["cnpj"]),
                existing_contact_id=contact_id,
                **{k: v for k, v in r.items() if not k.startswith("_")},
            )
        )
    await db.flush()
    return record


# --- Cadastrar em Empresas -----------------------------------------------------------------


def _notes(r: LeadResult, competencia: str | None) -> str:
    lines = [f"Encontrada na busca de leads pela base de CNPJ da Receita ({competencia or '-'})."]
    if r.cnae:
        lines.append(f"Atividade principal: {r.cnae} - {r.cnae_label or ''}".rstrip(" -"))
    extra = []
    if r.opened_on:
        extra.append(f"aberta em {r.opened_on.strftime('%d/%m/%Y')}")
    if r.size:
        extra.append(SIZE_LABELS.get(r.size, r.size))
    if extra:
        lines.append(" · ".join(extra).capitalize())
    if r.phone2:
        lines.append(f"Outro telefone: {r.phone2}")
    signals = r.signals or []
    if "contato_compartilhado" in signals or "email_contador" in signals:
        lines.append(
            "Atenção: telefone/e-mail podem ser do escritório de contabilidade. "
            "Confirme antes de contatar."
        )
    if "celular_9" in signals:
        lines.append("Celular antigo na Receita: o 9º dígito foi incluído.")
    if "ddd_de_fora" in signals:
        lines.append("Telefone com DDD de outra região.")
    if r.score is not None:
        lines.append(f"Avaliação da IA ({r.score}/100): {r.reason or ''}")
    if r.first_message:
        lines.append(f"Sugestão de primeira mensagem:\n{r.first_message}")
    return "\n".join(lines)[:10000]


def _company_in(r: LeadResult, segment: str | None, competencia: str | None) -> CompanyIn:
    values: dict[str, Any] = {
        "name": r.name[:200],
        "legal_name": (r.legal_name or "")[:200] or None,
        "cnpj": r.cnpj,
        "email": r.email,
        "phone": r.phone,
        "segment": (segment or "")[:100] or None,
        "size": r.size if r.size in ("mei", "me", "epp") else None,
        "address": r.address,
        "city": r.city,
        "state": r.state,
        "source": SOURCE_LABEL,
        "notes": _notes(r, competencia),
    }
    # Um campo ruim (ex.: e-mail malformado na Receita) não pode impedir o cadastro:
    # descarta só o campo recusado e tenta de novo.
    for _ in range(len(values)):
        try:
            return CompanyIn(**values)
        except ValidationError as exc:
            bad = {str(e["loc"][0]) for e in exc.errors() if e.get("loc")}
            bad.discard("name")
            if not bad or not bad & set(values):
                raise
            for key in bad:
                values.pop(key, None)
    return CompanyIn(**values)


async def import_companies(
    db: AsyncSession, result_ids: list[uuid.UUID], *, user: User
) -> tuple[int, int, int, list[uuid.UUID]]:
    """(criadas, já existiam, ignoradas, ids das empresas). Sem tags: nada dispara fluxo."""
    imported = existing = skipped = 0
    company_ids: list[uuid.UUID] = []
    searches: dict[uuid.UUID, LeadSearch | None] = {}
    for rid in dict.fromkeys(result_ids):
        r = await db.get(LeadResult, rid)
        if r is None or not r.cnpj or r.status != "new":
            skipped += 1
            continue
        if r.search_id not in searches:
            searches[r.search_id] = await db.get(LeadSearch, r.search_id)
        parent = searches[r.search_id]
        crit = (parent.criteria if parent is not None else None) or {}
        found = await companies_service.find_by_cnpj(db, r.cnpj)
        if found is not None:
            r.status, r.company_id, r.existing_company_id = "imported", found.id, found.id
            existing += 1
            company_ids.append(found.id)
            await db.commit()
            continue
        segment = str(crit.get("nicho") or "").strip().capitalize() or None
        company = await companies_service.create_company(
            db, _company_in(r, segment, crit.get("competencia")), user
        )
        await record_audit(
            db,
            action="company.created",
            actor=user,
            entity_type="company",
            entity_id=company.id,
            changes={"origem": "busca-cnpj", "cnpj": r.cnpj},
        )
        r.status, r.company_id = "imported", company.id
        await db.commit()
        imported += 1
        company_ids.append(company.id)
    return imported, existing, skipped, company_ids
