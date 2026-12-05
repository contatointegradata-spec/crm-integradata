"""Busca de leads por IA: pedido → critérios (Claude) → Google Places → filtros → nota (Claude).

Regras (briefing §6 e ADR-041):
- Só dados públicos de empresas, pela API oficial do Google (sem scraping).
- Nada é enviado ao lead: a "primeira mensagem" é sugestão para o vendedor.
- Importar usa a captura (fonte "busca-ia"): dedup, tarefa, automações e webhooks como sempre.
- Orçamento mensal (`LEADS_MONTHLY_BUDGET_USD`): ao atingir, a busca para com aviso.
"""

import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from urllib.parse import urlsplit

import httpx
import httpx2
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import text
from app.core.clock import today_local
from app.core.config import get_settings
from app.core.errors import AppError
from app.modules.auth.models import User
from app.modules.capture import service as capture_service
from app.modules.capture.models import CaptureSource
from app.modules.capture.schemas import SourceIn
from app.modules.contacts import service as contacts_service
from app.modules.contacts.models import Contact
from app.modules.leads import ai, places
from app.modules.leads.models import LeadPlaceCache, LeadResult, LeadSearch
from app.modules.leads.schemas import Criteria

SOURCE_SLUG = "busca-ia"
CACHE_DAYS = 30
# Preço aproximado do modelo padrão (US$ por milhão de tokens, entrada+saída média).
AI_USD_PER_MTOK = Decimal("8")

# Endereços que NÃO contam como site próprio (rede social, diretório, link na bio).
NOT_OWN_SITE = (
    "instagram.com",
    "facebook.com",
    "fb.com",
    "wa.me",
    "whatsapp.com",
    "linktr.ee",
    "linktree",
    "ifood.com.br",
    "goo.gl",
    "g.page",
    "google.com",
    "business.site",
    "tiktok.com",
    "youtube.com",
    "doctoralia.com.br",
    "booksy.com",
    "beacons.ai",
    "bio.link",
)


# --- Enriquecimento ------------------------------------------------------------------------


def classify_site(url: str | None) -> tuple[bool, str | None]:
    """(tem site próprio?, instagram)."""
    if not url:
        return False, None
    host = (urlsplit(url if "://" in url else f"https://{url}").hostname or "").lower()
    instagram = url if "instagram.com" in host else None
    own = bool(host) and not any(
        host == d or host.endswith("." + d) or d in host for d in NOT_OWN_SITE
    )
    return own, instagram


def is_mobile_br(e164: str | None) -> bool:
    """Celular brasileiro: +55 + DDD + 9 dígitos começando com 9 (provável WhatsApp)."""
    return bool(e164 and e164.startswith("+55") and len(e164) == 14 and e164[5] == "9")


def _component(place: dict[str, Any], kind: str, short: bool = False) -> str | None:
    for c in place.get("addressComponents") or []:
        if kind in (c.get("types") or []):
            return c.get("shortText" if short else "longText")
    return None


def to_result(place: dict[str, Any]) -> dict[str, Any]:
    phone_raw = place.get("internationalPhoneNumber") or place.get("nationalPhoneNumber")
    phone = text.normalize_phone(phone_raw) if phone_raw else None
    own, instagram = classify_site(place.get("websiteUri"))
    state = _component(place, "administrative_area_level_1", short=True)
    return {
        "place_id": place["id"],
        "name": (place.get("displayName") or {}).get("text") or "Sem nome",
        "address": place.get("formattedAddress"),
        "city": _component(place, "administrative_area_level_2"),
        "state": state.upper()[:2] if state else None,
        "phone": phone,
        "is_mobile": is_mobile_br(phone),
        "website": place.get("websiteUri"),
        "has_own_site": own,
        "instagram": instagram,
        "rating": place.get("rating"),
        "reviews": place.get("userRatingCount"),
        "maps_url": place.get("googleMapsUri"),
        "types": place.get("types") or [],
    }


def passes(r: dict[str, Any], c: Criteria) -> bool:
    f = c.filtros
    if f.sem_site and r["has_own_site"]:
        return False
    if f.tem_telefone and not r["phone"]:
        return False
    if f.tem_instagram and not r["instagram"]:
        return False
    if f.min_avaliacoes is not None and (r["reviews"] or 0) < f.min_avaliacoes:
        return False
    return not (f.nota_minima is not None and (r["rating"] or 0) < f.nota_minima)


# --- Custos --------------------------------------------------------------------------------


async def month_cost(db: AsyncSession) -> Decimal:
    first = today_local().replace(day=1)
    start = datetime(first.year, first.month, 1, tzinfo=UTC)
    total = await db.scalar(
        select(func.coalesce(func.sum(LeadSearch.cost_usd), 0)).where(
            LeadSearch.created_at >= start
        )
    )
    return Decimal(str(total or 0))


async def check_budget(db: AsyncSession) -> None:
    budget = get_settings().leads_monthly_budget_usd
    if budget and await month_cost(db) >= Decimal(str(budget)):
        raise AppError(
            402,
            "leads_budget_reached",
            f"O orçamento mensal da busca (US$ {budget:.2f}) acabou. Ajuste "
            "LEADS_MONTHLY_BUDGET_USD ou espere o próximo mês.",
        )


# --- Busca ---------------------------------------------------------------------------------


def resolve_source(source: str) -> str:
    """ "auto": Google Maps se a chave estiver configurada; senão a base de CNPJ (grátis)."""
    if source == "auto":
        return "places" if get_settings().google_places_api_key else "cnpj"
    return source


async def _places_cached(
    db: AsyncSession, query: str, limit: int, transport: httpx.AsyncBaseTransport | None
) -> tuple[list[dict[str, Any]], int]:
    key = hashlib.sha256(f"{query.casefold().strip()}|{limit}".encode()).hexdigest()
    cached = await db.scalar(select(LeadPlaceCache).where(LeadPlaceCache.query_key == key))
    now = datetime.now(UTC)
    if cached is not None:
        fetched = cached.fetched_at
        if fetched.tzinfo is None:  # SQLite
            fetched = fetched.replace(tzinfo=UTC)
        if now - fetched < timedelta(days=CACHE_DAYS):
            return cached.places, 0
    found, calls = await places.text_search(query, limit, transport=transport)
    if cached is None:
        db.add(LeadPlaceCache(query_key=key, places=found, fetched_at=now))
    else:
        cached.places, cached.fetched_at = found, now
    return found, calls


async def search(
    db: AsyncSession,
    prompt: str,
    user: User,
    *,
    qualify: bool = True,
    source: str = "places",
    ai_http: httpx2.AsyncClient | None = None,
    places_transport: httpx.AsyncBaseTransport | None = None,
) -> LeadSearch:
    if resolve_source(source) == "cnpj":
        from app.modules.leads import cnpj

        return await cnpj.search(db, prompt, user, qualify=qualify, ai_http=ai_http)
    await check_budget(db)
    settings = get_settings()
    criteria, tokens = await ai.interpret(prompt, http_client=ai_http)
    if criteria.pergunta:
        raise AppError(422, "needs_detail", criteria.pergunta)

    raw, calls = await _places_cached(db, criteria.consulta, criteria.limite, places_transport)
    rows = [to_result(p) for p in raw]
    kept = [r for r in rows if passes(r, criteria)]

    # Já é meu contato? (pelo telefone)
    phones = [r["phone"] for r in kept if r["phone"]]
    existing: dict[str, uuid.UUID] = {}
    if phones:
        for c in await contacts_service.find_by_emails_or_phones(db, [], phones):
            for p in c.phones:
                existing[p.phone] = c.id

    qualified = False
    if qualify and kept:
        brief = [
            {
                "place_id": r["place_id"],
                "nome": r["name"],
                "cidade": r["city"],
                "site_proprio": r["has_own_site"],
                "instagram": bool(r["instagram"]),
                "celular": r["is_mobile"],
                "nota": r["rating"],
                "avaliacoes": r["reviews"],
                "tipos": r["types"][:5],
            }
            for r in kept
        ]
        result, more = await ai.qualify(criteria, brief, http_client=ai_http)
        tokens += more
        by_id = {q.place_id: q for q in result.leads}
        for r in kept:
            q = by_id.get(r["place_id"])
            if q:
                r.update(score=q.score, reason=q.motivo, first_message=q.primeira_mensagem)
        qualified = True
        kept.sort(key=lambda r: -(r.get("score") or 0))

    cost = Decimal(str(settings.leads_places_cost_usd)) * calls + (
        AI_USD_PER_MTOK * tokens / Decimal(1_000_000)
    )
    record = LeadSearch(
        prompt=prompt,
        criteria=criteria.model_dump(),
        status="done",
        found=len(rows),
        results_count=len(kept),
        places_calls=calls,
        ai_tokens=tokens,
        cost_usd=cost.quantize(Decimal("0.0001")),
        qualified=qualified,
        created_by_id=user.id,
    )
    db.add(record)
    await db.flush()
    for r in kept:
        db.add(
            LeadResult(
                search_id=record.id,
                existing_contact_id=existing.get(r["phone"] or ""),
                status="new",
                **r,
            )
        )
    await db.flush()
    return record


async def get_search(db: AsyncSession, search_id: uuid.UUID) -> LeadSearch:
    found = await db.get(LeadSearch, search_id)
    if found is None:
        raise AppError(404, "not_found", "Busca não encontrada.")
    return found


async def results_of(db: AsyncSession, search_id: uuid.UUID) -> list[LeadResult]:
    stmt = (
        select(LeadResult)
        .where(LeadResult.search_id == search_id)
        .order_by(
            LeadResult.score.desc().nulls_last(),
            LeadResult.rank.desc().nulls_last(),  # só nas buscas por CNPJ
            LeadResult.name,
        )
    )
    return list((await db.execute(stmt)).scalars())


async def list_searches(db: AsyncSession, limit: int = 30) -> list[LeadSearch]:
    stmt = select(LeadSearch).order_by(LeadSearch.created_at.desc()).limit(limit)
    return list((await db.execute(stmt)).scalars())


# --- Importar ------------------------------------------------------------------------------


async def ensure_source(db: AsyncSession) -> CaptureSource:
    source = await db.scalar(select(CaptureSource).where(CaptureSource.slug == SOURCE_SLUG))
    if source is None:
        source, _ = await capture_service.create_source(
            db,
            SourceIn(
                name="Busca de leads (IA)",
                slug=SOURCE_SLUG,
                tag_names=["origem:busca-ia"],
                create_opportunity=False,
            ),
        )
        await db.commit()
    return source


async def import_results(
    db: AsyncSession, result_ids: list[uuid.UUID], *, create_opportunity: bool, user: User
) -> tuple[int, int, list[uuid.UUID]]:
    from app.modules.opportunities import service as opp_service
    from app.modules.opportunities.schemas import OpportunityIn

    source = await ensure_source(db)
    imported, skipped, contacts = 0, 0, []
    for rid in result_ids:
        r = await db.get(LeadResult, rid)
        # Resultado da base de CNPJ vai para Empresas (cnpj.import_companies), nunca para a
        # captura: a captura põe tag e dispara automações, e esses leads são analisados antes.
        if r is None or r.status == "imported" or not r.phone or r.cnpj:
            skipped += 1
            continue
        search_row = await db.get(LeadSearch, r.search_id)
        nicho = (search_row.criteria or {}).get("nicho") if search_row else None
        notes = [
            f"Encontrado pela busca de leads (Google Maps): {r.maps_url or ''}",
            f"Endereço: {r.address}" if r.address else "",
            f"Site: {r.website}" if r.website else "Sem site próprio",
            f"Nota {r.rating} ({r.reviews} avaliações)" if r.rating else "",
            f"Avaliação da IA ({r.score}/100): {r.reason}" if r.score is not None else "",
            f"Sugestão de primeira mensagem:\n{r.first_message}" if r.first_message else "",
        ]
        payload = {
            "name": r.name,
            "phone": r.phone,
            "company": r.name,
            "city": r.city,
            "state": r.state,
            "business_type": nicho,
            "message": "\n".join(n for n in notes if n),
            "utm_source": "busca-ia",
        }
        result_id = r.id
        event, _ = await capture_service.ingest(
            db, source, payload, idempotency_key=f"lead:{r.place_id}", ip=None
        )
        r = await db.get(LeadResult, result_id)
        contact = await db.get(Contact, event.contact_id) if event.contact_id else None
        if r is None or contact is None:
            skipped += 1
            continue
        # LGPD: dado público de empresa, contato por legítimo interesse (briefing §6).
        if not contact.legal_basis:
            contact.legal_basis = "legitimate_interest"
        if create_opportunity and event.opportunity_id is None:
            await opp_service.create_opportunity(
                db,
                OpportunityIn(
                    title=f"{r.name} · {nicho or 'Busca IA'}"[:200],
                    contact_id=contact.id,
                    owner_id=user.id,
                    source="Busca de leads (IA)",
                ),
                user,
            )
        r.status, r.contact_id = "imported", contact.id
        await db.commit()
        imported += 1
        contacts.append(contact.id)
    return imported, skipped, contacts
