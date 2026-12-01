from datetime import date, timedelta
from decimal import Decimal

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import today_local
from app.models import Contract, Task
from app.modules.contracts.service import add_months, run_alerts

URL = "/api/v1/contracts"

TEMPLATE = (
    "<h1>Contrato {{contrato.numero}}</h1>"
    "<p>Contratante: {{empresa.razao_social}}, CNPJ {{empresa.cnpj}}, por {{cliente.nome}}.</p>"
    "<p>Valor: {{valor}} ({{valor_extenso}}), mensal {{valor_mensal}}.</p>"
    "<p>Vigência: {{vigencia_inicio}} a {{vigencia_fim}}. Reajuste: {{indice_reajuste}}.</p>"
    "<p>{{cidade_data}}</p><p>Desconhecida: {{nao_existe}}</p>"
    '<script>alert(1)</script><p onclick="x()" style="text-align: center; color: red">ok</p>'
)


async def _setup(client: AsyncClient) -> tuple[dict, dict]:
    company = (
        await client.post(
            "/api/v1/companies",
            json={"name": "Bella", "legal_name": "Bella <Estética> Ltda", "cnpj": "11222333000181"},
        )
    ).json()
    contact = (
        await client.post("/api/v1/contacts", json={"name": "Ana", "company_id": company["id"]})
    ).json()
    template = (
        await client.post(
            "/api/v1/contract-templates",
            json={"name": "Padrão", "body_html": TEMPLATE, "contract_type": "recurring"},
        )
    ).json()
    return contact, template


async def test_template_is_sanitized(logged_client: AsyncClient) -> None:
    _, template = await _setup(logged_client)
    assert "<script>" not in template["body_html"]
    assert "onclick" not in template["body_html"]
    assert '<p style="text-align:center">ok</p>' in template["body_html"]  # só text-align passa
    variables = (await logged_client.get("/api/v1/contract-variables")).json()
    assert {"key": "valor_extenso", "label": "Valor total por extenso"} in variables


async def test_create_from_opportunity_with_template(logged_client: AsyncClient) -> None:
    contact, template = await _setup(logged_client)
    opp = (
        await logged_client.post(
            "/api/v1/opportunities",
            json={
                "title": "Gestão de tráfego",
                "contact_id": contact["id"],
                "value": "1500",
                "mrr": "800",
            },
        )
    ).json()
    start = today_local()
    res = await logged_client.post(
        URL,
        json={
            "opportunity_id": opp["id"],
            "template_id": template["id"],
            "start_date": start.isoformat(),
            "end_date": add_months(start, 12).isoformat(),
            "readjustment_index": "ipca",
        },
    )
    assert res.status_code == 201, res.text
    c = res.json()
    assert c["number"] == f"INT-{start.year}-0001"
    assert c["status"] == "draft"
    assert c["contract_type"] == "recurring"  # veio do template
    assert c["company"]["name"] == "Bella" and c["contact"]["name"] == "Ana"
    assert c["value"] == "1500.00" and c["monthly_value"] == "800.00"
    assert c["title"] == "Contrato de recorrência — Bella"
    assert c["opportunity"]["id"] == opp["id"]
    assert c["next_readjustment_date"] == add_months(start, 12).isoformat()
    body = c["body_html"]
    assert f"Contrato INT-{start.year}-0001" in body
    assert "Bella &lt;Estética&gt; Ltda" in body  # dado escapado
    assert "11.222.333/0001-81" in body
    assert "R$ 1.500,00 (mil e quinhentos reais)" in body
    assert "mensal R$ 800,00" in body
    assert "Patos de Minas," in body
    assert c["missing_variables"] == 1  # {{nao_existe}}
    assert c["allowed_status"] == ["sent", "signed", "canceled"]

    second = (await logged_client.post(URL, json={"contact_id": contact["id"]})).json()
    assert second["number"] == f"INT-{start.year}-0002"

    # contrato aparece na oportunidade e na timeline do contato
    assert (await logged_client.get(f"/api/v1/opportunities/{opp['id']}")).json()[
        "contracts_count"
    ] == 1
    tl = (await logged_client.get(f"/api/v1/contacts/{contact['id']}/timeline")).json()["items"]
    assert any(a["subject"].startswith(f"Contrato INT-{start.year}-0001 criado") for a in tl)


async def test_status_flow_installments_and_lock(logged_client: AsyncClient) -> None:
    contact, _ = await _setup(logged_client)
    first_due = date(2027, 1, 10)
    c = (
        await logged_client.post(
            URL,
            json={
                "contact_id": contact["id"],
                "contract_type": "recurring",
                "value": "1000",
                "installments_count": 2,
                "monthly_value": "500",
                "first_due_date": first_due.isoformat(),
                "start_date": "2027-01-01",
                "end_date": "2027-06-30",
            },
        )
    ).json()
    cid = c["id"]
    # editar o texto no rascunho gera versão nova
    res = await logged_client.patch(f"{URL}/{cid}", json={"body_html": "<p>Texto v2</p>"})
    assert res.json()["version"] == 2

    res = await logged_client.post(f"{URL}/{cid}/status", json={"status": "active"})
    assert res.status_code == 409 and res.json()["code"] == "invalid_transition"
    await logged_client.post(f"{URL}/{cid}/status", json={"status": "sent"})
    await logged_client.post(f"{URL}/{cid}/status", json={"status": "signed"})
    res = await logged_client.post(f"{URL}/{cid}/status", json={"status": "active"})
    c = res.json()
    assert c["status"] == "active" and c["signed_at"] and c["activated_at"]
    plan = [(i["due_date"], i["amount"], i["notes"]) for i in c["installments"]]
    # 2 parcelas de implantação + mensalidades de mar a jun (depois da implantação)
    assert plan[:2] == [
        ("2027-01-10", "500.00", "Implantação 1/2"),
        ("2027-02-10", "500.00", "Implantação 2/2"),
    ]
    assert [p[0] for p in plan[2:]] == ["2027-03-10", "2027-04-10", "2027-05-10", "2027-06-10"]
    assert all(p[1] == "500.00" for p in plan[2:])

    # assinado: texto travado
    res = await logged_client.patch(f"{URL}/{cid}", json={"body_html": "<p>outro</p>"})
    assert res.status_code == 409 and res.json()["code"] == "contract_locked"

    versions = (await logged_client.get(f"{URL}/{cid}/versions")).json()
    assert [v["version"] for v in versions] == [2, 1]

    # pagar parcela
    inst = c["installments"][0]
    res = await logged_client.patch(f"/api/v1/installments/{inst['id']}", json={"status": "paid"})
    assert res.json()["status"] == "paid"
    assert res.json()["paid_amount"] == "500.00"
    assert res.json()["paid_at"] == today_local().isoformat()
    assert (await logged_client.delete(f"/api/v1/installments/{inst['id']}")).status_code == 409

    # regerar com parcela paga é bloqueado
    res = await logged_client.post(f"{URL}/{cid}/installments/generate", params={"replace": True})
    assert res.status_code == 409

    # cancelar exige motivo e cancela parcelas pendentes
    res = await logged_client.post(f"{URL}/{cid}/status", json={"status": "canceled"})
    assert res.status_code == 422
    res = await logged_client.post(
        f"{URL}/{cid}/status", json={"status": "canceled", "reason": "Cliente desistiu"}
    )
    statuses = [i["status"] for i in res.json()["installments"]]
    assert statuses[0] == "paid" and set(statuses[1:]) == {"canceled"}
    assert res.json()["allowed_status"] == []


async def test_pdf(logged_client: AsyncClient) -> None:
    contact, template = await _setup(logged_client)
    c = (
        await logged_client.post(
            URL, json={"contact_id": contact["id"], "template_id": template["id"]}
        )
    ).json()
    res = await logged_client.get(f"{URL}/{c['id']}/pdf")
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    assert res.content.startswith(b"%PDF")
    assert c["number"] in res.headers["content-disposition"]


async def test_alerts_renewal_and_dashboard(logged_client: AsyncClient, db: AsyncSession) -> None:
    contact, _ = await _setup(logged_client)
    today = today_local()

    async def active(**data: object) -> dict:
        c = (await logged_client.post(URL, json={"contact_id": contact["id"], **data})).json()
        for s in ("signed", "active"):
            res = await logged_client.post(f"{URL}/{c['id']}/status", json={"status": s})
        return res.json()

    expiring = await active(
        contract_type="recurring",
        monthly_value="1000",
        start_date=(today - timedelta(days=300)).isoformat(),
        end_date=(today + timedelta(days=10)).isoformat(),
    )
    await active(
        contract_type="maintenance",
        monthly_value="250.50",
        start_date=today.isoformat(),
        end_date=(today + timedelta(days=200)).isoformat(),
        readjustment_index="igpm",
        next_readjustment_date=(today + timedelta(days=6)).isoformat(),
    )

    res = (await logged_client.post(f"{URL}/alerts/run")).json()
    assert res["tasks_created"] == 2
    assert res["renewing"] == 1
    # idempotente
    assert (await logged_client.post(f"{URL}/alerts/run")).json()["tasks_created"] == 0

    tasks = list((await db.execute(select(Task).where(Task.contract_id.is_not(None)))).scalars())
    titles = sorted(t.title for t in tasks)
    assert titles[0].startswith(f"Contrato {expiring['number']} vence em 10 dia(s)")
    assert titles[1].startswith("Reajuste (IGP-M)")
    assert {t.priority for t in tasks} == {"normal", "high"}

    dash = (await logged_client.get("/api/v1/dashboard/summary")).json()
    assert dash["mrr"] == "1250.50"
    assert dash["arr"] == "15006.00"
    assert dash["active_contracts"] == 2
    assert dash["expiring_30d"] == 1
    assert len(dash["revenue_by_month"]) == 12
    assert any(Decimal(m["expected"]) > 0 for m in dash["revenue_by_month"])

    listed = (await logged_client.get(URL, params={"expiring_days": 30})).json()
    assert [c["number"] for c in listed] == [expiring["number"]]
    assert listed[0]["days_to_end"] == 10

    # fim da vigência: sem renovação automática → encerra; com → renova
    contract = await db.get(Contract, __import__("uuid").UUID(expiring["id"]))
    assert contract is not None
    result = await run_alerts(db, today + timedelta(days=11))
    await db.commit()
    assert result["ended"] == 1

    renew = await active(
        contract_type="recurring",
        monthly_value="100",
        auto_renew=True,
        renewal_months=12,
        start_date=(today - timedelta(days=360)).isoformat(),
        end_date=(today + timedelta(days=1)).isoformat(),
    )
    result = await run_alerts(db, today + timedelta(days=3))
    await db.commit()
    assert result["renewed"] == 1
    after = (await logged_client.get(f"{URL}/{renew['id']}")).json()
    assert after["status"] == "active"
    assert after["end_date"] == add_months(today + timedelta(days=1), 12).isoformat()
    assert len(after["installments"]) > len(renew["installments"])
