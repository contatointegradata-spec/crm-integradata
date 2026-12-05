"""Automações simples: gatilho → condições → ações.

Como funciona:
1. Um service chama `emit_event(...)` (o mesmo dos webhooks). Além das entregas de webhook,
   `enqueue` cria uma `AutomationRun` pendente para cada regra ativa daquele gatilho,
   na mesma transação (se a operação der rollback, a execução some junto).
2. O worker (`deliver_webhooks`, a cada minuto e logo após o evento) chama `run_pending`:
   confere as condições e executa as ações em ordem.
3. Gatilhos de agenda (tarefa atrasada, contrato a vencer) são criados pelo job diário
   `scan_scheduled`, no máximo uma vez por regra, registro e dia.

Uma ação pode gerar outro evento (ex.: "mover etapa"). Essas execuções em cascata herdam
`depth + 1`, e paramos em MAX_DEPTH para não entrar em ciclo.
"""

import logging
import re
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.core.config import get_settings
from app.core.errors import AppError
from app.modules.audit.service import record_audit
from app.modules.auth.models import User
from app.modules.automations.models import Automation, AutomationRun
from app.modules.automations.schemas import AutomationIn, AutomationUpdate
from app.modules.contacts.models import Contact
from app.modules.contracts.models import Contract
from app.modules.opportunities.models import Opportunity
from app.modules.opportunities.schemas import MoveIn
from app.modules.pipelines.models import Stage
from app.modules.tags.service import resolve_tags
from app.modules.tasks.models import Task
from app.modules.tasks.schemas import TaskIn

logger = logging.getLogger("app.automations")
MAX_DEPTH = 3
EXPIRING_DAYS = 30

# Rótulos e campos que a tela oferece nas condições de cada gatilho.
TRIGGERS: dict[str, dict[str, Any]] = {
    "lead.captured": {
        "label": "Lead capturado (site, n8n, formulário, Meta)",
        "fields": [
            ("source.slug", "Fonte (identificador)"),
            ("status", "Resultado (created/updated)"),
            ("business_type", "Tipo de negócio"),
            ("contact.city", "Cidade"),
            ("contact.tags", "Tags do contato"),
            ("tracking.utm_campaign", "Campanha (utm_campaign)"),
            ("tracking.utm_source", "Origem (utm_source)"),
        ],
    },
    "contact.created": {
        "label": "Contato criado",
        "fields": [
            ("source", "Origem"),
            ("status", "Status"),
            ("city", "Cidade"),
            ("state", "UF"),
            ("tags", "Tags"),
        ],
    },
    "opportunity.created": {
        "label": "Oportunidade criada",
        "fields": [("pipeline.name", "Pipeline"), ("stage.name", "Etapa"), ("source", "Origem")],
    },
    "opportunity.stage_changed": {
        "label": "Oportunidade mudou de etapa",
        "fields": [
            ("stage.name", "Nova etapa"),
            ("previous_stage.name", "Etapa anterior"),
            ("status", "Situação (open/won/lost)"),
            ("pipeline.name", "Pipeline"),
            ("contact.tags", "Tags do contato"),
        ],
    },
    "task.overdue": {
        "label": "Tarefa atrasada (verificado todo dia)",
        "fields": [("title", "Título"), ("priority", "Prioridade"), ("kind", "Tipo")],
    },
    "contract.expiring": {
        "label": f"Contrato vence em até {EXPIRING_DAYS} dias (verificado todo dia)",
        "fields": [
            ("title", "Título"),
            ("contract_type", "Tipo"),
            ("days_left", "Dias até vencer"),
        ],
    },
    "company.tagged": {
        "label": "Tag adicionada à empresa",
        "fields": [
            ("tag.name", "Tag adicionada"),
            ("company.segment", "Segmento"),
            ("company.city", "Cidade"),
            ("company.state", "UF"),
            ("company.tags", "Tags da empresa"),
        ],
    },
}


# --- Cadastro ------------------------------------------------------------------------------


async def list_automations(db: AsyncSession) -> list[Automation]:
    return list((await db.execute(select(Automation).order_by(Automation.name))).scalars())


async def get_automation(db: AsyncSession, automation_id: uuid.UUID) -> Automation:
    found = await db.get(Automation, automation_id)
    if not found:
        raise AppError(404, "not_found", "Automação não encontrada.")
    return found


async def _validate_actions(db: AsyncSession, actions: list[dict[str, Any]]) -> None:
    from app.modules.webhooks.service import UnsafeUrlError, check_url

    for action in actions:
        kind, params = action["type"], action.get("params") or {}
        if kind == "create_task" and not str(params.get("title") or "").strip():
            raise AppError(422, "invalid_action", "Informe o título da tarefa.")
        if kind == "add_tag" and not str(params.get("tag") or "").strip():
            raise AppError(422, "invalid_action", "Informe a tag.")
        if kind == "move_stage":
            try:
                stage = await db.get(Stage, uuid.UUID(str(params.get("stage_id"))))
            except ValueError:
                stage = None
            if stage is None:
                raise AppError(422, "invalid_action", "Escolha a etapa de destino.")
        if kind == "assign_owner":
            try:
                user = await db.get(User, uuid.UUID(str(params.get("user_id"))))
            except ValueError:
                user = None
            if user is None:
                raise AppError(422, "invalid_action", "Escolha o responsável.")
        if kind == "call_webhook":
            try:
                await check_url(str(params.get("url") or ""))
            except UnsafeUrlError as exc:
                raise AppError(422, "invalid_action", str(exc)) from exc
        if kind == "prospect_whatsapp":
            from app.modules.prospecting.models import Niche

            niche_id = _uuid(params.get("niche_id"))
            if niche_id is None or await db.get(Niche, niche_id) is None:
                raise AppError(422, "invalid_action", "Escolha o nicho da prospecção.")


async def create_automation(db: AsyncSession, data: AutomationIn) -> Automation:
    values = data.model_dump(mode="json")
    await _validate_actions(db, values["actions"])
    automation = Automation(
        name=values["name"],
        trigger=values["trigger"],
        conditions=values.get("conditions") or [],
        actions=values["actions"],
        is_active=values.get("is_active") if values.get("is_active") is not None else True,
        runs_count=0,
    )
    db.add(automation)
    await db.flush()
    return automation


async def update_automation(
    db: AsyncSession, automation: Automation, data: AutomationUpdate
) -> None:
    values = data.model_dump(mode="json", exclude_unset=True)
    for key in ("name", "trigger", "actions", "is_active"):
        if key in values and values[key] is None:
            values.pop(key)
    if "conditions" in values and values["conditions"] is None:
        values["conditions"] = []
    if "actions" in values:
        await _validate_actions(db, values["actions"])
    for key, value in values.items():
        setattr(automation, key, value)
    await db.flush()


async def list_runs(
    db: AsyncSession, automation_id: uuid.UUID | None, limit: int = 50
) -> list[AutomationRun]:
    stmt = select(AutomationRun).order_by(AutomationRun.created_at.desc()).limit(limit)
    if automation_id:
        stmt = stmt.where(AutomationRun.automation_id == automation_id)
    return list((await db.execute(stmt)).scalars())


# --- Enfileirar ----------------------------------------------------------------------------


async def enqueue(
    db: AsyncSession, event: str, data: dict[str, Any], *, dedupe_key: str | None = None
) -> int:
    """Cria execuções pendentes para as regras ativas do gatilho (chamado pelo emit_event)."""
    depth = int(db.info.get("automation_depth", 0))
    if depth >= MAX_DEPTH:
        logger.warning("cascata de automações interrompida", extra={"event": event})
        return 0
    automations = list(
        (
            await db.execute(
                select(Automation).where(
                    Automation.trigger == event, Automation.is_active.is_(True)
                )
            )
        ).scalars()
    )
    created = 0
    for automation in automations:
        key = f"{automation.id}:{dedupe_key}" if dedupe_key else None
        if key and await db.scalar(select(AutomationRun.id).where(AutomationRun.dedupe_key == key)):
            continue
        db.add(
            AutomationRun(
                automation_id=automation.id,
                event=event,
                payload=data,
                status="pending",
                depth=depth,
                dedupe_key=key,
            )
        )
        created += 1
    if created:
        await db.flush()
        db.info["webhooks_pending"] = True  # o mesmo "chute" do worker cobre as automações
    return created


async def scan_scheduled(db: AsyncSession) -> dict[str, int]:
    """Job diário: tarefas atrasadas e contratos perto do fim viram execuções pendentes."""
    from app.modules.webhooks.service import _jsonable

    today = today_local()
    triggers = set(
        (
            await db.execute(
                select(Automation.trigger).where(
                    Automation.is_active.is_(True),
                    Automation.trigger.in_(("task.overdue", "contract.expiring")),
                )
            )
        ).scalars()
    )
    counts = {"task.overdue": 0, "contract.expiring": 0}
    if "task.overdue" in triggers:
        tasks = (
            await db.execute(
                select(Task).where(
                    Task.status == "open", Task.due_date < today, Task.deleted_at.is_(None)
                )
            )
        ).scalars()
        for t in tasks:
            data = _jsonable(
                {
                    "id": t.id,
                    "title": t.title,
                    "priority": t.priority,
                    "kind": t.kind,
                    "due_date": t.due_date,
                    "contact_id": t.contact_id,
                    "opportunity_id": t.opportunity_id,
                    "assignee_id": t.assignee_id,
                }
            )
            counts["task.overdue"] += await enqueue(
                db, "task.overdue", data, dedupe_key=f"task:{t.id}:{today}"
            )
    if "contract.expiring" in triggers:
        contracts = (
            await db.execute(
                select(Contract).where(
                    Contract.deleted_at.is_(None),
                    Contract.status.in_(("active", "renewing")),
                    Contract.end_date.is_not(None),
                    Contract.end_date >= today,
                    Contract.end_date <= today + timedelta(days=EXPIRING_DAYS),
                )
            )
        ).scalars()
        for c in contracts:
            if c.end_date is None:  # já filtrado na consulta; satisfaz o mypy
                continue
            data = _jsonable(
                {
                    "id": c.id,
                    "number": c.number,
                    "title": c.title,
                    "contract_type": c.contract_type,
                    "end_date": c.end_date,
                    "days_left": (c.end_date - today).days,
                    "contact_id": c.contact_id,
                    "opportunity_id": c.opportunity_id,
                }
            )
            # Uma vez por contrato e data de término (não repete todo dia).
            counts["contract.expiring"] += await enqueue(
                db, "contract.expiring", data, dedupe_key=f"contract:{c.id}:{c.end_date}"
            )
    return counts


# --- Condições ----------------------------------------------------------------------------


def get_path(data: Any, path: str) -> Any:
    for part in path.split("."):
        if not isinstance(data, dict):
            return None
        data = data.get(part)
    return data


def _norm(value: Any) -> str:
    return str(value).strip().casefold() if value is not None else ""


def check(condition: dict[str, Any], data: dict[str, Any]) -> bool:
    value = get_path(data, condition["field"])
    op, expected = condition["op"], _norm(condition.get("value"))
    empty = value in (None, "", [], {})
    if op == "is_empty":
        return empty
    if op == "not_empty":
        return not empty
    if isinstance(value, list):
        items = [_norm(v.get("name") if isinstance(v, dict) else v) for v in value]
        has = expected in items
        return {"equals": has, "contains": has, "not_equals": not has, "not_contains": not has}[op]
    actual = _norm(value)
    return {
        "equals": actual == expected,
        "not_equals": actual != expected,
        "contains": expected in actual,
        "not_contains": expected not in actual,
    }[op]


_TEMPLATE = re.compile(r"\{\{\s*([a-z_.]+)\s*\}\}")


def render(template: str, data: dict[str, Any]) -> str:
    """Troca {{contact.name}}, {{stage.name}}... pelos valores do evento."""
    return _TEMPLATE.sub(lambda m: str(get_path(data, m.group(1)) or ""), template)


# --- Ações --------------------------------------------------------------------------------


def _uuid(value: Any) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value)) if value else None
    except ValueError:
        return None


def subjects(event: str, data: dict[str, Any]) -> tuple[uuid.UUID | None, uuid.UUID | None]:
    """(contato, oportunidade) relacionados ao evento."""
    if event == "contact.created":
        return _uuid(data.get("id")), None
    if event.startswith("opportunity."):
        return _uuid(get_path(data, "contact.id")), _uuid(data.get("id"))
    if event == "lead.captured":
        return _uuid(get_path(data, "contact.id")), _uuid(data.get("opportunity_id"))
    return _uuid(data.get("contact_id")), _uuid(data.get("opportunity_id"))


async def _actor(db: AsyncSession) -> User:
    admin = await db.scalar(
        select(User)
        .where(User.role == "admin", User.is_active.is_(True), User.deleted_at.is_(None))
        .order_by(User.created_at)
        .limit(1)
    )
    if admin is None:
        raise AppError(422, "no_actor", "Não há administrador ativo para executar a automação.")
    return admin


async def _run_action(
    db: AsyncSession,
    action: dict[str, Any],
    run: AutomationRun,
    actor: User,
    transport: httpx.AsyncBaseTransport | None,
) -> str:
    from app.modules.opportunities import service as opp_service
    from app.modules.tasks import service as task_service

    kind, params = action["type"], action.get("params") or {}
    data = run.payload
    contact_id, opp_id = subjects(run.event, data)
    contact = await db.get(Contact, contact_id) if contact_id else None
    opp = await db.get(Opportunity, opp_id) if opp_id else None

    if kind == "create_task":
        due_days = int(params.get("due_days") or 0)
        task = await task_service.create_task(
            db,
            TaskIn(
                title=render(str(params["title"]), data)[:200] or "Tarefa da automação",
                description=render(str(params.get("description") or ""), data) or None,
                priority=params.get("priority") or "normal",
                kind=params.get("kind") or "todo",
                due_date=today_local() + timedelta(days=max(0, min(due_days, 365))),
                assignee_id=_uuid(params.get("assignee_id")) or actor.id,
                contact_id=contact.id if contact else None,
                opportunity_id=opp.id if opp else None,
            ),
            actor,
        )
        return f"tarefa criada ({task.title})"

    if kind == "add_tag":
        if contact is None:
            return "sem contato: tag ignorada"
        tags = await resolve_tags(db, names=[str(params["tag"])])
        await db.refresh(contact, ["tags"])
        new = [t for t in tags if t not in contact.tags]
        contact.tags.extend(new)
        await db.flush()
        return f"tag {params['tag']} adicionada" if new else "contato já tinha a tag"

    if kind == "move_stage":
        if opp is None:
            return "sem oportunidade: etapa não alterada"
        stage_id = _uuid(params.get("stage_id"))
        if stage_id is None or stage_id == opp.stage_id:
            return "já está na etapa"
        await opp_service.move_opportunity(
            db, opp, MoveIn(stage_id=stage_id, lost_reason=params.get("lost_reason")), actor
        )
        return "oportunidade movida"

    if kind == "assign_owner":
        user_id = _uuid(params.get("user_id"))
        changed = []
        if opp is not None and user_id:
            opp.owner_id = user_id
            changed.append("oportunidade")
        if contact is not None and user_id:
            contact.owner_id = user_id
            changed.append("contato")
        await db.flush()
        return "responsável definido: " + (", ".join(changed) or "nada a alterar")

    if kind == "call_webhook":
        from app.modules.webhooks.service import UnsafeUrlError, _jsonable, check_url

        url = str(params["url"])
        try:
            await check_url(url)
        except UnsafeUrlError as exc:
            raise AppError(422, "unsafe_url", str(exc)) from exc
        body = {"automation_run_id": str(run.id), "event": run.event, "data": data}
        async with httpx.AsyncClient(
            timeout=get_settings().webhook_timeout_seconds, transport=transport
        ) as client:
            res = await client.post(url, json=_jsonable(body))
        if res.status_code >= 400:
            raise AppError(502, "webhook_failed", f"Webhook respondeu {res.status_code}.")
        return f"webhook chamado ({res.status_code})"

    if kind == "prospect_whatsapp":
        from app.modules.prospecting.service import enqueue_company

        company_id, niche_id = _uuid(get_path(data, "company.id")), _uuid(params.get("niche_id"))
        if company_id is None or niche_id is None:
            return "sem empresa: prospecção ignorada (use o gatilho de tag em empresa)"
        _, note = await enqueue_company(db, company_id, niche_id)
        return note

    return f"ação desconhecida: {kind}"


async def execute(
    db: AsyncSession, run: AutomationRun, *, transport: httpx.AsyncBaseTransport | None = None
) -> None:
    automation = await db.get(Automation, run.automation_id)
    now = datetime.now(UTC)
    if automation is None or not automation.is_active:
        run.status, run.detail = "skipped", "automação desativada"
    elif not all(check(c, run.payload) for c in automation.conditions or []):
        run.status, run.detail = "skipped", "condições não atendidas"
    else:
        db.info["automation_depth"] = run.depth + 1
        notes: list[str] = []
        try:
            actor = await _actor(db)
            async with db.begin_nested():  # ações parciais não ficam gravadas se uma falhar
                for action in automation.actions:
                    notes.append(await _run_action(db, action, run, actor, transport))
            run.status = "success"
            await record_audit(
                db,
                action="automation.executed",
                entity_type="automation",
                entity_id=automation.id,
                changes={"run_id": str(run.id), "event": run.event},
            )
        except Exception as exc:
            run.status = "error"
            notes.append(exc.message if isinstance(exc, AppError) else f"erro inesperado: {exc}")
            if not isinstance(exc, AppError):
                logger.exception("falha na automação", extra={"automation": str(automation.id)})
        finally:
            db.info["automation_depth"] = 0
        run.detail = "; ".join(notes)[:2000]
    run.finished_at = now
    if automation is not None:
        automation.runs_count += 1
        automation.last_run_at = now
        automation.last_status = run.status
    await db.flush()


async def run_pending(db: AsyncSession, limit: int = 50) -> dict[str, int]:
    """Processa as execuções pendentes (usado pelo worker)."""
    stmt = (
        select(AutomationRun)
        .where(AutomationRun.status == "pending")
        .order_by(AutomationRun.created_at)
        .limit(limit)
        .with_for_update(skip_locked=True)
    )
    counts = {"success": 0, "skipped": 0, "error": 0}
    for run in list((await db.execute(stmt)).scalars()):
        await execute(db, run)
        counts[run.status] = counts.get(run.status, 0) + 1
    return counts
