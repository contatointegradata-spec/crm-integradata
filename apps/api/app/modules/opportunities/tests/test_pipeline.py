from datetime import timedelta

from httpx import AsyncClient

from app.core.clock import today_local

URL = "/api/v1/opportunities"


async def _pipelines(client: AsyncClient) -> list[dict]:
    res = await client.get("/api/v1/pipelines")
    assert res.status_code == 200
    return res.json()


def _stage(pipeline: dict, name: str) -> dict:
    return next(s for s in pipeline["stages"] if s["name"] == name)


async def test_default_pipelines_created_once(logged_client: AsyncClient) -> None:
    first = await _pipelines(logged_client)
    assert [p["name"] for p in first] == ["Prospecção (outbound)", "Projetos/Vendas"]
    assert [s["kind"] for s in first[0]["stages"]][-2:] == ["won", "lost"]
    assert len(await _pipelines(logged_client)) == 2


async def test_create_move_win_lose(logged_client: AsyncClient) -> None:
    pipeline = (await _pipelines(logged_client))[0]
    contact = (
        await logged_client.post(
            "/api/v1/contacts", json={"name": "Ana", "company_name": "Clínica Bella"}
        )
    ).json()
    res = await logged_client.post(
        URL,
        json={
            "title": "Site + tráfego",
            "contact_id": contact["id"],
            "value": "4500.00",
            "mrr": "1200",
            "products": ["Site", " Tráfego pago ", ""],
        },
    )
    assert res.status_code == 201, res.text
    opp = res.json()
    assert opp["stage"]["name"] == "Novo lead"  # primeira etapa aberta do 1º pipeline
    assert opp["company"]["name"] == "Clínica Bella"  # herdada do contato
    assert opp["owner"]["name"] == "Admin"
    assert opp["products"] == ["Site", "Tráfego pago"]
    assert opp["value"] == "4500.00"

    # mover para "Proposta enviada"
    res = await logged_client.post(
        f"{URL}/{opp['id']}/move", json={"stage_id": _stage(pipeline, "Proposta enviada")["id"]}
    )
    assert res.json()["opportunity"]["stage"]["name"] == "Proposta enviada"
    assert res.json()["suggest_contract"] is False

    # perder sem motivo → erro; com motivo → ok
    lost = _stage(pipeline, "Perdido")["id"]
    res = await logged_client.post(f"{URL}/{opp['id']}/move", json={"stage_id": lost})
    assert res.status_code == 422
    assert res.json()["code"] == "lost_reason_required"
    res = await logged_client.post(
        f"{URL}/{opp['id']}/move", json={"stage_id": lost, "lost_reason": "Preço"}
    )
    body = res.json()["opportunity"]
    assert body["status"] == "lost" and body["lost_reason"] == "Preço"
    assert body["closed_at"] is not None

    # reabrir e ganhar → sugere contrato
    won = _stage(pipeline, "Ganho")["id"]
    res = await logged_client.patch(f"{URL}/{opp['id']}", json={"stage_id": won})
    assert res.json()["suggest_contract"] is True
    assert res.json()["opportunity"]["status"] == "won"
    assert res.json()["opportunity"]["lost_reason"] is None

    # timeline do contato registra a jornada
    timeline = (await logged_client.get(f"/api/v1/contacts/{contact['id']}/timeline")).json()
    subjects = [a["subject"] for a in timeline["items"]]
    assert subjects[0].startswith(
        "Oportunidade ganha: Site + tráfego (R$ 4.500,00 + R$ 1.200,00/mês)"
    )
    assert "Oportunidade perdida: Site + tráfego — Preço" in subjects
    opp_timeline = (await logged_client.get(f"{URL}/{opp['id']}/timeline")).json()["items"]
    assert len(opp_timeline) == 4  # criada, etapa, perdida, ganha

    assert len((await logged_client.get(URL, params={"status": "won"})).json()) == 1
    assert (await logged_client.get(URL, params={"q": "bella"})).json()[0]["id"] == opp["id"]


async def test_kanban_ordering(logged_client: AsyncClient) -> None:
    pipeline = (await _pipelines(logged_client))[0]
    ids = []
    for title in ("A", "B", "C"):
        ids.append((await logged_client.post(URL, json={"title": title})).json()["id"])
    # C antes de A
    await logged_client.post(
        f"{URL}/{ids[2]}/move", json={"stage_id": pipeline["stages"][0]["id"], "before_id": ids[0]}
    )
    titles = [o["title"] for o in (await logged_client.get(URL)).json()]
    assert titles == ["C", "A", "B"]
    # B para o meio de C e A
    await logged_client.post(
        f"{URL}/{ids[1]}/move", json={"stage_id": pipeline["stages"][0]["id"], "before_id": ids[0]}
    )
    assert [o["title"] for o in (await logged_client.get(URL)).json()] == ["C", "B", "A"]


async def test_forecast(logged_client: AsyncClient) -> None:
    pipeline = (await _pipelines(logged_client))[0]
    next_month = today_local() + timedelta(days=40)
    await logged_client.post(
        URL,
        json={
            "title": "X",
            "value": "1000",
            "stage_id": _stage(pipeline, "Proposta enviada")["id"],  # 60%
            "expected_close_date": next_month.isoformat(),
        },
    )
    await logged_client.post(
        URL, json={"title": "Y", "mrr": "500", "stage_id": _stage(pipeline, "Negociação")["id"]}
    )
    fc = (await logged_client.get(f"{URL}/forecast", params={"pipeline_id": pipeline["id"]})).json()
    assert fc["open_count"] == 2
    assert fc["open_value"] == "1000.00"
    assert fc["weighted_value"] == "600.00"
    assert fc["weighted_mrr"] == "400.00"
    assert fc["no_date_count"] == 1
    assert fc["by_month"][0]["month"] == next_month.strftime("%Y-%m")
    assert [s["name"] for s in fc["by_stage"]] == ["Proposta enviada", "Negociação"]


async def test_pipeline_and_stage_settings(logged_client: AsyncClient) -> None:
    res = await logged_client.post("/api/v1/pipelines", json={"name": "Parcerias"})
    pipeline = res.json()
    assert [s["name"] for s in pipeline["stages"]] == ["Novo", "Em andamento", "Ganho", "Perdido"]

    stage = (
        await logged_client.post(
            f"/api/v1/pipelines/{pipeline['id']}/stages",
            json={"name": "Contrato", "probability": 90, "color": "brand"},
        )
    ).json()
    pipeline = next(p for p in await _pipelines(logged_client) if p["id"] == pipeline["id"])
    # etapa aberta entra antes das finais
    assert [s["name"] for s in pipeline["stages"]] == [
        "Novo",
        "Em andamento",
        "Contrato",
        "Ganho",
        "Perdido",
    ]
    opp = (await logged_client.post(URL, json={"title": "P", "stage_id": stage["id"]})).json()
    res = await logged_client.delete(f"/api/v1/stages/{stage['id']}")
    assert res.status_code == 409 and res.json()["code"] == "stage_in_use"
    first = pipeline["stages"][0]["id"]
    assert (
        await logged_client.delete(f"/api/v1/stages/{stage['id']}", params={"move_to": first})
    ).status_code == 204
    assert (await logged_client.get(f"{URL}/{opp['id']}")).json()["stage"]["id"] == first

    res = await logged_client.delete(f"/api/v1/pipelines/{pipeline['id']}")
    assert res.status_code == 409
    res = await logged_client.patch(
        f"/api/v1/pipelines/{pipeline['id']}", json={"is_archived": True}
    )
    assert res.json()["is_archived"] is True
    assert len(await _pipelines(logged_client)) == 2

    order = [s["id"] for s in reversed(pipeline["stages"]) if s["id"] != stage["id"]]
    res = await logged_client.put(
        f"/api/v1/pipelines/{pipeline['id']}/stage-order", json={"stage_ids": order}
    )
    assert [s["id"] for s in res.json()["stages"]] == order
