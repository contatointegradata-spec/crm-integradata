"""Dados fictícios em pt-BR para desenvolvimento (`make seed`). Só roda com o banco vazio."""

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.modules.activities.schemas import ActivityIn
from app.modules.activities.service import create_activity
from app.modules.auth.models import User
from app.modules.companies.schemas import CompanyIn
from app.modules.companies.service import create_company
from app.modules.contacts.models import Contact
from app.modules.contacts.schemas import ContactIn
from app.modules.contacts.service import create_contact
from app.modules.tags.service import resolve_tags
from app.modules.tasks.schemas import TaskIn
from app.modules.tasks.service import create_task

COMPANIES = [
    {
        "name": "Clínica Bella Estética",
        "segment": "Estética",
        "city": "Patos de Minas",
        "state": "MG",
        "instagram": "@clinicabella",
        "phone": "(34) 3821-1000",
        "size": "me",
    },
    {
        "name": "Padaria Pão Nosso",
        "segment": "Alimentação",
        "city": "Patos de Minas",
        "state": "MG",
        "website": "paonosso.com.br",
        "size": "epp",
    },
    {
        "name": "Odonto Sorriso",
        "segment": "Odontologia",
        "city": "Uberlândia",
        "state": "MG",
        "cnpj": "11.222.333/0001-81",
        "size": "me",
    },
    {
        "name": "AgroVale Insumos",
        "segment": "Agronegócio",
        "city": "Patos de Minas",
        "state": "MG",
        "website": "agrovale.com.br",
        "size": "medio",
    },
]

CONTACTS = [
    (
        "Mariana Costa",
        "Sócia",
        0,
        "customer",
        "mariana@clinicabella.com.br",
        "34999110001",
        ["vip"],
    ),
    ("Rafael Nunes", "Gerente", 1, "prospect", "rafael@paonosso.com.br", "34999110002", []),
    ("Dra. Juliana Prado", "Diretora clínica", 2, "lead", None, "34999110003", ["indicação"]),
    ("Carlos Henrique", "Comprador", 3, "lead", "carlos@agrovale.com.br", None, ["agro"]),
    ("Beatriz Lima", "Marketing", 0, "customer", "bia@clinicabella.com.br", "34999110005", []),
    ("Lucas Ferreira", None, None, "partner", "lucas@freela.dev", "34999110006", ["parceiro"]),
]


async def seed_crm_data(db: AsyncSession, admin: User) -> None:
    if await db.scalar(select(func.count()).select_from(Contact)):
        print("Seed: já há contatos, dados de exemplo não foram recriados.")
        return
    companies = [await create_company(db, CompanyIn(**c), admin) for c in COMPANIES]
    contacts = []
    for name, job, company_idx, status, email, phone, tags in CONTACTS:
        tag_objs = await resolve_tags(db, names=tags)
        contact = await create_contact(
            db,
            ContactIn(
                name=name,
                job_title=job,
                company_id=companies[company_idx].id if company_idx is not None else None,
                status=status,
                source="seed",
                emails=[{"email": email}] if email else [],
                phones=[{"phone": phone, "is_whatsapp": True}] if phone else [],
                tag_ids=[t.id for t in tag_objs],
                legal_basis="legitimate_interest",
            ),
            admin,
        )
        contacts.append(contact)

    await create_activity(
        db,
        ActivityIn(
            kind="call",
            subject="Apresentação da Integradata",
            body="Interesse em site novo e tráfego pago.",
            contact_id=contacts[1].id,
        ),
        admin,
    )
    today = today_local()
    for title, kind, days, idx in [
        ("Enviar proposta de site", "follow_up", 0, 1),
        ("Ligar para a Dra. Juliana", "call", -1, 2),
        ("Reunião de alinhamento mensal", "meeting", 2, 0),
        ("Revisar automação do n8n", "todo", None, None),
    ]:
        await create_task(
            db,
            TaskIn(
                title=title,
                kind=kind,
                due_date=today + timedelta(days=days) if days is not None else None,
                contact_id=contacts[idx].id if idx is not None else None,
            ),
            admin,
        )
    await db.commit()
    print(f"Seed: {len(companies)} empresas, {len(contacts)} contatos e 4 tarefas de exemplo.")
    await seed_pipeline_and_contracts(db, admin, contacts)


async def seed_pipeline_and_contracts(
    db: AsyncSession, admin: User, contacts: list[Contact]
) -> None:
    """Oportunidades em várias etapas, um template e um contrato ativo com parcelas."""
    from pathlib import Path

    from app.modules.contracts.models import ContractTemplate
    from app.modules.contracts.render import sanitize_html
    from app.modules.contracts.schemas import ContractIn
    from app.modules.contracts.service import change_status, create_contract
    from app.modules.opportunities.schemas import MoveIn, OpportunityIn
    from app.modules.opportunities.service import create_opportunity, move_opportunity
    from app.modules.pipelines.service import list_pipelines

    pipelines = await list_pipelines(db)
    stages = {s.name: s for s in pipelines[0].stages}
    today = today_local()
    deals = [
        ("Site institucional", 0, "4800", None, "Reunião agendada", 20),
        ("Tráfego pago mensal", 1, None, "1500", "Proposta enviada", 10),
        ("Automação de agendamentos (n8n)", 2, "3500", "350", "Negociação", 5),
        ("Dashboard de vendas", 3, "6000", None, "Primeiro contato", 45),
        ("Gestão de redes sociais", 0, None, "1200", "Novo lead", 30),
    ]
    opps = []
    for title, idx, value, mrr, stage, days in deals:
        opp = await create_opportunity(
            db,
            OpportunityIn(
                title=title,
                contact_id=contacts[idx].id,
                stage_id=stages[stage].id,
                value=value,
                mrr=mrr,
                expected_close_date=today + timedelta(days=days),
                source="seed",
            ),
            admin,
        )
        opps.append(opp)
    await move_opportunity(db, opps[1], MoveIn(stage_id=stages["Ganho"].id), admin)

    body = (Path(__file__).parent / "modules/contracts/starter_template.html").read_text("utf-8")
    template = ContractTemplate(
        name="Prestação de serviços (modelo inicial)",
        contract_type="recurring",
        body_html=sanitize_html(body),
    )
    db.add(template)
    await db.flush()
    contract = await create_contract(
        db,
        ContractIn(
            opportunity_id=opps[1].id,
            template_id=template.id,
            payment_method="pix",
            first_due_date=today.replace(day=10),
            start_date=today.replace(day=1),
            end_date=today.replace(day=1) + timedelta(days=364),
            readjustment_index="ipca",
        ),
        admin,
    )
    for status in ("sent", "signed", "active"):
        await change_status(db, contract, status, admin)
    await db.commit()
    print(f"Seed: {len(opps)} oportunidades, 1 template e o contrato {contract.number} ativo.")
