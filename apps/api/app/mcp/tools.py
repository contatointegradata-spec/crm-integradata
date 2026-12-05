"""Tools, resources e prompts do MCP. Tudo passa pelos services do CRM (mesmas regras e
validações da tela) e toda escrita fica na auditoria como `mcp.<tool>`.

Regras (ADR-040):
- Escrita exige API Key com escopo `write`.
- Nada destrutivo: não há excluir, nem ativar campanha (só pausar, com `confirm=true`).
- As respostas são enxutas (campos principais + `url` no CRM) para caber bem no contexto.
"""

import functools
import uuid
from collections.abc import Awaitable, Callable
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from sqlalchemy import select

from app.core.clock import today_local
from app.core.config import get_settings
from app.core.errors import AppError
from app.mcp.context import session
from app.modules.activities import service as activities_service
from app.modules.activities.schemas import ActivityIn
from app.modules.audit.service import record_audit
from app.modules.contacts import service as contacts_service
from app.modules.contacts.models import Contact
from app.modules.contacts.schemas import ContactIn, EmailIn, PhoneIn
from app.modules.contracts import service as contracts_service
from app.modules.contracts.models import Contract
from app.modules.opportunities import service as opp_service
from app.modules.opportunities.models import Opportunity
from app.modules.opportunities.schemas import MoveIn, OpportunityIn
from app.modules.pipelines import service as pipelines_service
from app.modules.tags.service import resolve_tags
from app.modules.tasks import service as tasks_service
from app.modules.tasks.schemas import TaskIn
from app.modules.webhooks.service import _jsonable

READ = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False)


def _url(path: str) -> str:
    return get_settings().public_url.rstrip("/") + path


def _uuid(value: str, what: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(value))
    except ValueError as exc:
        raise ToolError(f"{what}: id inválido ({value}).") from exc


def _opt_uuid(value: str | None, what: str) -> uuid.UUID | None:
    return _uuid(value, what) if value else None


def errors_as_tool_errors[**P, R](fn: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
    """Erros do CRM (AppError) viram mensagens claras para o modelo, em vez de 'erro interno'."""

    @functools.wraps(fn)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return await fn(*args, **kwargs)
        except AppError as exc:
            raise ToolError(exc.message) from exc

    return wrapper


# --- Projeções enxutas ---------------------------------------------------------------------


def contact_brief(c: Contact) -> dict[str, Any]:
    return {
        "id": str(c.id),
        "name": c.name,
        "status": c.status,
        "company": c.company.name if c.company else None,
        "city": c.city,
        "state": c.state,
        "phones": [p.phone for p in c.phones],
        "emails": [e.email for e in c.emails],
        "tags": [t.name for t in c.tags],
        "source": c.source,
        "last_activity_at": c.last_activity_at.isoformat() if c.last_activity_at else None,
        "url": _url(f"/contatos/{c.id}"),
    }


def opp_brief(o: Opportunity) -> dict[str, Any]:
    return _jsonable(
        {
            "id": o.id,
            "title": o.title,
            "status": o.status,
            "pipeline": o.pipeline.name if o.pipeline else None,
            "stage": o.stage.name if o.stage else None,
            "value": o.value,
            "mrr": o.mrr,
            "expected_close_date": o.expected_close_date,
            "contact": {"id": o.contact.id, "name": o.contact.name} if o.contact else None,
            "owner": o.owner.name if o.owner else None,
            "source": o.source,
            "url": _url(f"/pipeline/{o.id}"),
        }
    )


def contract_brief(c: Contract) -> dict[str, Any]:
    return _jsonable(
        {
            "id": c.id,
            "number": c.number,
            "title": c.title,
            "status": c.status,
            "type": c.contract_type,
            "value": c.value,
            "monthly_value": c.monthly_value,
            "start_date": c.start_date,
            "end_date": c.end_date,
            "days_to_end": contracts_service.days_to_end(c),
            "url": _url(f"/contratos/{c.id}"),
        }
    )


async def _audit(
    db: Any, user: Any, tool: str, entity: str, entity_id: Any, **changes: Any
) -> None:
    await record_audit(
        db,
        action=f"mcp.{tool}",
        actor=user,
        entity_type=entity,
        entity_id=entity_id,
        changes=_jsonable(changes) if changes else None,
    )


# --- Registro -------------------------------------------------------------------------------


def register(server: MCPServer) -> None:
    # ---------------- Leitura ----------------

    @server.tool(annotations=READ)
    @errors_as_tool_errors
    async def search_contacts(query: str = "", status: str | None = None, limit: int = 10) -> dict:
        """Busca contatos por nome, telefone, e-mail ou empresa (sem acento/maiúsculas).

        status: lead | prospect | customer | inactive (opcional). limit: até 50.
        """
        async with session() as (db, _):
            filters = contacts_service.ContactFilters(
                q=query or None, status=[status] if status else []
            )
            rows, _cursor = await contacts_service.list_contacts(
                db, filters, sort="-created_at", cursor=None, limit=max(1, min(limit, 50))
            )
            return {"contacts": [contact_brief(c) for c in rows]}

    @server.tool(annotations=READ)
    @errors_as_tool_errors
    async def get_contact(contact_id: str) -> dict:
        """Ficha do contato com as últimas 10 atividades, oportunidades e tarefas abertas."""
        async with session() as (db, _):
            c = await contacts_service.get_contact(db, _uuid(contact_id, "contato"))
            acts, _ = await activities_service.timeline(db, contact_id=c.id, cursor=None, limit=10)
            opps = await opp_service.list_opportunities(
                db, opp_service.OppFilters(contact_id=c.id), sort="-created_at", limit=20
            )
            tasks = await tasks_service.list_tasks(
                db, tasks_service.TaskFilters(contact_id=c.id), limit=20
            )
            return {
                **contact_brief(c),
                "notes": c.notes,
                "timeline": [
                    _jsonable(
                        {
                            "kind": a.kind,
                            "subject": a.subject,
                            "body": (a.body or "")[:500],
                            "occurred_at": a.occurred_at,
                        }
                    )
                    for a in acts
                ],
                "opportunities": [opp_brief(o) for o in opps],
                "open_tasks": [
                    _jsonable({"id": t.id, "title": t.title, "due_date": t.due_date}) for t in tasks
                ],
            }

    @server.tool(annotations=READ)
    @errors_as_tool_errors
    async def list_pipelines() -> dict:
        """Pipelines e suas etapas (ids e nomes), para usar em create/move de oportunidades."""
        async with session() as (db, _):
            return {
                "pipelines": [
                    {
                        "id": str(p.id),
                        "name": p.name,
                        "stages": [
                            {"id": str(s.id), "name": s.name, "kind": s.kind}
                            for s in sorted(p.stages, key=lambda s: s.position)
                        ],
                    }
                    for p in await pipelines_service.list_pipelines(db)
                ]
            }

    @server.tool(annotations=READ)
    @errors_as_tool_errors
    async def list_opportunities(
        status: str = "open", query: str = "", pipeline_id: str | None = None, limit: int = 20
    ) -> dict:
        """Oportunidades. status: open | won | lost | all. Ordena pelas mais recentes."""
        async with session() as (db, _):
            f = opp_service.OppFilters(
                status=None if status == "all" else status,
                q=query or None,
                pipeline_id=_uuid(pipeline_id, "pipeline") if pipeline_id else None,
            )
            rows = await opp_service.list_opportunities(
                db, f, sort="-created_at", limit=max(1, min(limit, 100))
            )
            return {"opportunities": [opp_brief(o) for o in rows]}

    @server.tool(annotations=READ)
    @errors_as_tool_errors
    async def list_tasks(due: str = "open", limit: int = 30) -> dict:
        """Tarefas abertas. due: open (todas) | overdue | today | week."""
        async with session() as (db, _):
            f = tasks_service.TaskFilters(due=None if due == "open" else due)
            rows = await tasks_service.list_tasks(db, f, limit=max(1, min(limit, 100)))
            return {
                "tasks": [
                    _jsonable(
                        {
                            "id": t.id,
                            "title": t.title,
                            "kind": t.kind,
                            "priority": t.priority,
                            "due_date": t.due_date,
                            "overdue": tasks_service.is_overdue(t),
                            "contact": t.contact.name if t.contact else None,
                        }
                    )
                    for t in rows
                ]
            }

    @server.tool(annotations=READ)
    @errors_as_tool_errors
    async def list_contracts(query: str = "", expiring_days: int | None = None) -> dict:
        """Contratos. expiring_days=30 lista os que vencem nos próximos 30 dias."""
        async with session() as (db, _):
            f = contracts_service.ContractFilters(q=query or None, expiring_days=expiring_days)
            rows = await contracts_service.list_contracts(db, f, sort="-created_at", limit=50)
            return {"contracts": [contract_brief(c) for c in rows]}

    @server.tool(annotations=READ)
    @errors_as_tool_errors
    async def get_contract(contract_id: str) -> dict:
        """Detalhe do contrato com as parcelas."""
        async with session() as (db, _):
            c = await contracts_service.get_contract(db, _uuid(contract_id, "contrato"))
            return {
                **contract_brief(c),
                "installments": [
                    _jsonable(
                        {
                            "number": i.number,
                            "due_date": i.due_date,
                            "amount": i.amount,
                            "status": i.status,
                        }
                    )
                    for i in c.installments
                ],
            }

    @server.tool(annotations=READ)
    @errors_as_tool_errors
    async def get_dashboard_summary() -> dict:
        """Resumo financeiro e comercial: MRR, contratos a vencer, parcelas, pipeline e receita."""
        from app.modules.dashboard.router import summary

        async with session() as (db, user):
            return _jsonable((await summary(db=db, _=user)).model_dump())

    @server.tool(annotations=READ)
    @errors_as_tool_errors
    async def get_marketing_summary(days: int = 30) -> dict:
        """Marketing (Meta): investimento, leads, CPL e ROAS real por campanha no período."""
        from app.modules.marketing.service import summary

        async with session() as (db, _):
            to = today_local()
            data = await summary(db, to - timedelta(days=max(1, min(days, 365)) - 1), to)
            data.pop("days", None)  # série diária: muito longa para o contexto
            return _jsonable(data)

    # ---------------- Escrita ----------------

    @server.tool(annotations=WRITE)
    @errors_as_tool_errors
    async def create_contact(
        name: str,
        phone: str | None = None,
        email: str | None = None,
        company: str | None = None,
        city: str | None = None,
        state: str | None = None,
        notes: str | None = None,
        tags: list[str] | None = None,
        source: str = "MCP",
    ) -> dict:
        """Cria um contato (status lead). Recusa se já existir alguém com o mesmo telefone/e-mail
        — nesse caso use o contato existente."""
        async with session(write=True) as (db, user):
            tag_objs = await resolve_tags(db, names=tags or [])
            contact = await contacts_service.create_contact(
                db,
                ContactIn(
                    name=name,
                    company_name=company,
                    city=city,
                    state=state,
                    notes=notes,
                    source=source,
                    owner_id=user.id,
                    emails=[EmailIn(email=email, is_primary=True)] if email else [],
                    phones=(
                        [PhoneIn(phone=phone, is_whatsapp=True, is_primary=True)] if phone else []
                    ),
                    tag_ids=[t.id for t in tag_objs],
                ),
                user,
            )
            await _audit(db, user, "create_contact", "contact", contact.id, name=name)
            await db.commit()
            return contact_brief(await contacts_service.get_contact(db, contact.id))

    @server.tool(annotations=WRITE)
    @errors_as_tool_errors
    async def add_note(
        text: str, contact_id: str | None = None, opportunity_id: str | None = None
    ) -> dict:
        """Registra uma nota na timeline de um contato e/ou oportunidade."""
        async with session(write=True) as (db, user):
            activity = await activities_service.create_activity(
                db,
                ActivityIn(
                    kind="note",
                    body=text,
                    contact_id=_opt_uuid(contact_id, "contato"),
                    opportunity_id=_uuid(opportunity_id, "oportunidade")
                    if opportunity_id
                    else None,
                ),
                user,
            )
            await _audit(db, user, "add_note", "activity", activity.id)
            await db.commit()
            return {"ok": True, "activity_id": str(activity.id)}

    @server.tool(annotations=WRITE)
    @errors_as_tool_errors
    async def create_task(
        title: str,
        due_date: str | None = None,
        contact_id: str | None = None,
        opportunity_id: str | None = None,
        kind: str = "todo",
        priority: str = "normal",
        description: str | None = None,
    ) -> dict:
        """Cria uma tarefa. due_date no formato AAAA-MM-DD (padrão: hoje).

        kind: todo | call | meeting | follow_up | email | whatsapp.
        priority: low | normal | high.
        """
        async with session(write=True) as (db, user):
            try:
                due = date.fromisoformat(due_date) if due_date else today_local()
            except ValueError as exc:
                raise ToolError("due_date deve estar no formato AAAA-MM-DD.") from exc
            task = await tasks_service.create_task(
                db,
                TaskIn(
                    title=title,
                    description=description,
                    kind=kind,
                    priority=priority,
                    due_date=due,
                    contact_id=_opt_uuid(contact_id, "contato"),
                    opportunity_id=_uuid(opportunity_id, "oportunidade")
                    if opportunity_id
                    else None,
                ),
                user,
            )
            await _audit(db, user, "create_task", "task", task.id, title=title)
            await db.commit()
            return _jsonable({"ok": True, "task_id": task.id, "due_date": task.due_date})

    @server.tool(annotations=WRITE)
    @errors_as_tool_errors
    async def create_opportunity(
        title: str,
        contact_id: str | None = None,
        value: str | None = None,
        mrr: str | None = None,
        pipeline_id: str | None = None,
        stage_id: str | None = None,
        notes: str | None = None,
    ) -> dict:
        """Cria uma oportunidade. value/mrr em reais como texto decimal (ex.: "1500.00").
        Sem pipeline/etapa: primeiro pipeline, primeira etapa aberta."""
        async with session(write=True) as (db, user):
            try:
                value_d = Decimal(value) if value else None
                mrr_d = Decimal(mrr) if mrr else None
            except ArithmeticError as exc:
                raise ToolError("value/mrr devem ser números decimais, ex.: 1500.00") from exc
            opp = await opp_service.create_opportunity(
                db,
                OpportunityIn(
                    title=title,
                    contact_id=_opt_uuid(contact_id, "contato"),
                    value=value_d,
                    mrr=mrr_d,
                    pipeline_id=_uuid(pipeline_id, "pipeline") if pipeline_id else None,
                    stage_id=_uuid(stage_id, "etapa") if stage_id else None,
                    notes=notes,
                    owner_id=user.id,
                    source="MCP",
                ),
                user,
            )
            await _audit(db, user, "create_opportunity", "opportunity", opp.id, title=title)
            await db.commit()
            return opp_brief(await opp_service.get_opportunity(db, opp.id))

    @server.tool(annotations=WRITE)
    @errors_as_tool_errors
    async def move_opportunity_stage(
        opportunity_id: str,
        stage: str,
        lost_reason: str | None = None,
    ) -> dict:
        """Move a oportunidade para outra etapa do mesmo pipeline. `stage` aceita o id ou o
        nome da etapa (ex.: "Reunião agendada"). Para "Perdido", informe lost_reason."""
        async with session(write=True) as (db, user):
            opp = await opp_service.get_opportunity(db, _uuid(opportunity_id, "oportunidade"))
            pipeline = await pipelines_service.get_pipeline(db, opp.pipeline_id)
            target = next(
                (
                    s
                    for s in pipeline.stages
                    if str(s.id) == stage or s.name.casefold() == stage.strip().casefold()
                ),
                None,
            )
            if target is None:
                names = ", ".join(s.name for s in pipeline.stages)
                raise ToolError(f"Etapa não encontrada. Etapas deste pipeline: {names}.")
            previous = opp.stage.name if opp.stage else None
            await opp_service.move_opportunity(
                db, opp, MoveIn(stage_id=target.id, lost_reason=lost_reason), user
            )
            await _audit(
                db,
                user,
                "move_opportunity_stage",
                "opportunity",
                opp.id,
                de=previous,
                para=target.name,
            )
            await db.commit()
            return opp_brief(await opp_service.get_opportunity(db, opp.id))

    @server.tool(annotations=WRITE)
    @errors_as_tool_errors
    async def pause_campaign(campaign_id: str, confirm: bool = False) -> dict:
        """Pausa uma campanha da Meta (nunca ativa). Exige confirm=true: confirme com a pessoa
        antes, dizendo o nome da campanha."""
        if not confirm:
            raise ToolError("Confirme com a pessoa e chame de novo com confirm=true.")
        from app.modules.marketing import campaigns as campaigns_service

        async with session(write=True) as (db, user):
            campaign = await campaigns_service.get_campaign(db, campaign_id)
            await campaigns_service.set_status(db, campaign, "PAUSED")
            await _audit(
                db, user, "pause_campaign", "meta_campaign", campaign.id, name=campaign.name
            )
            await db.commit()
            return {"ok": True, "name": campaign.name, "status": campaign.status}

    @server.tool(annotations=WRITE)
    @errors_as_tool_errors
    async def search_leads(prompt: str, qualify: bool = True, source: str = "auto") -> dict:
        """Busca empresas para prospectar com IA, ex.: "clínicas de estética em Patos de Minas".
        source: "cnpj" = base pública da Receita (grátis: CNPJ, razão social, telefone, e-mail,
        porte, data de abertura); "places" = Google Maps (pago: site, avaliações); "auto" = Google
        se configurado, senão CNPJ. Gasta créditos de IA. Devolve nota 0-100, motivo e primeira
        mensagem sugerida. Não importa nada: use import_leads depois."""
        from app.modules.leads import service as leads_service

        if source not in ("auto", "places", "cnpj"):
            raise ToolError('source deve ser "auto", "places" ou "cnpj".')
        async with session(write=True) as (db, user):
            found = await leads_service.search(db, prompt, user, qualify=qualify, source=source)
            await _audit(db, user, "search_leads", "lead_search", found.id, prompt=prompt)
            await db.commit()
            results = await leads_service.results_of(db, found.id)
            return _jsonable(
                {
                    "search_id": found.id,
                    "source": found.source,
                    "criteria": found.criteria,
                    "found": found.found,
                    "cost_usd": found.cost_usd,
                    "results": [
                        {
                            "result_id": r.id,
                            "name": r.name,
                            "city": r.city,
                            "phone": r.phone,
                            "has_own_site": r.has_own_site,
                            "rating": r.rating,
                            "reviews": r.reviews,
                            "score": r.score,
                            "reason": r.reason,
                            "first_message": r.first_message,
                            "already_contact": r.existing_contact_id is not None,
                            # Base de CNPJ
                            "cnpj": r.cnpj,
                            "email": r.email,
                            "activity": r.cnae_label,
                            "opened_on": r.opened_on,
                            "signals": r.signals,
                            "already_company": r.existing_company_id is not None,
                        }
                        for r in results
                    ],
                }
            )

    @server.tool(annotations=WRITE)
    @errors_as_tool_errors
    async def import_leads(
        result_ids: list[str], create_opportunity: bool = False, confirm: bool = False
    ) -> dict:
        """Importa resultados de search_leads. Do Google Maps: viram contatos (empresa + tag
        origem:busca-ia + tarefa de primeiro contato). Da base de CNPJ: viram só Empresas, sem
        tag (não disparam automação), para a pessoa analisar. Exige confirm=true: confirme a
        lista com a pessoa antes. Nada é enviado aos leads."""
        if not confirm:
            raise ToolError("Confirme com a pessoa quais importar e chame com confirm=true.")
        from app.modules.leads import cnpj as leads_cnpj
        from app.modules.leads import service as leads_service
        from app.modules.leads.models import LeadResult

        ids = [_uuid(r, "resultado") for r in result_ids]
        async with session(write=True) as (db, user):
            rows = (await db.execute(select(LeadResult).where(LeadResult.id.in_(ids)))).scalars()
            cnpj_ids = {r.id for r in rows if r.cnpj}
            imported, skipped, contacts = await leads_service.import_results(
                db,
                [i for i in ids if i not in cnpj_ids],
                create_opportunity=create_opportunity,
                user=user,
            )
            created, existing, skipped_c, companies = await leads_cnpj.import_companies(
                db, [i for i in ids if i in cnpj_ids], user=user
            )
            await _audit(db, user, "import_leads", "lead_search", None, imported=imported + created)
            await db.commit()
            return _jsonable(
                {
                    "imported": imported,
                    "skipped": skipped + skipped_c,
                    "contact_ids": contacts,
                    "companies_created": created,
                    "companies_existing": existing,
                    "company_ids": companies,
                }
            )

    # ---------------- Resources ----------------

    @server.resource("crm://pipelines", name="pipelines", mime_type="application/json")
    async def pipelines_resource() -> dict:
        """Pipelines e etapas."""
        return await list_pipelines()

    @server.resource(
        "crm://dashboard/summary", name="dashboard-summary", mime_type="application/json"
    )
    async def dashboard_resource() -> dict:
        """Resumo financeiro e comercial."""
        return await get_dashboard_summary()

    @server.resource("crm://contact/{contact_id}", name="contact", mime_type="application/json")
    async def contact_resource(contact_id: str) -> dict:
        """Ficha de um contato."""
        return await get_contact(contact_id)

    @server.resource("crm://contract/{contract_id}", name="contract", mime_type="application/json")
    async def contract_resource(contract_id: str) -> dict:
        """Detalhe de um contrato."""
        return await get_contract(contract_id)

    # ---------------- Prompts ----------------

    @server.prompt(name="resumir_conta", title="Resumir conta")
    def resumir_conta(contact_id: str) -> str:
        return (
            f"Use get_contact com contact_id={contact_id}. Resuma em português: quem é, empresa, "
            "histórico recente, oportunidades e tarefas abertas. Termine com os 3 próximos passos "
            "mais importantes."
        )

    @server.prompt(name="preparar_follow_up", title="Preparar follow-up")
    def preparar_follow_up(contact_id: str) -> str:
        return (
            f"Use get_contact com contact_id={contact_id}. Escreva uma mensagem curta de follow-up "
            "para WhatsApp, em português, cordial e objetiva, retomando o último assunto. Não "
            "envie nada: só proponha o texto e, se eu aprovar, registre com add_note."
        )

    @server.prompt(name="revisar_pipeline", title="Revisar pipeline da semana")
    def revisar_pipeline() -> str:
        return (
            "Use list_opportunities (status=open) e list_tasks (due=overdue). Aponte oportunidades "
            "paradas, tarefas atrasadas e as 5 ações mais importantes da semana, em português."
        )
