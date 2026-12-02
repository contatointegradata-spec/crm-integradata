from httpx import AsyncClient


async def test_reports_funnel_sources_and_owners(logged_client: AsyncClient) -> None:
    contact = (
        await logged_client.post("/api/v1/contacts", json={"name": "Ana", "source": "Site"})
    ).json()
    pipeline = (await logged_client.get("/api/v1/pipelines")).json()[0]
    won_stage = next(s for s in pipeline["stages"] if s["kind"] == "won")
    a = (
        await logged_client.post(
            "/api/v1/opportunities",
            json={"title": "A", "contact_id": contact["id"], "value": "1000.00", "source": "Site"},
        )
    ).json()
    await logged_client.post(
        "/api/v1/opportunities", json={"title": "B", "value": "500.00", "source": "Indicação"}
    )
    res = await logged_client.post(
        f"/api/v1/opportunities/{a['id']}/move", json={"stage_id": won_stage["id"]}
    )
    assert res.status_code == 200, res.text

    rep = (await logged_client.get("/api/v1/dashboard/reports")).json()
    assert rep["new_leads"] == 1 and rep["new_opportunities"] == 2
    assert rep["won"] == 1 and rep["won_value"] == "1000.00" and rep["win_rate"] == 100.0
    site = next(r for r in rep["by_source"] if r["source"] == "Site")
    assert site["leads"] == 1 and site["opportunities"] == 1 and site["won"] == 1
    first = rep["funnel"][0]
    assert first["name"] == pipeline["stages"][0]["name"]
    assert first["reached"] == 2  # o ganho passou (implicitamente) por todas as abertas
    assert first["open_now"] == 1
    owner = rep["by_owner"][0]
    assert owner["name"] == "Admin" and owner["won"] == 1 and owner["open"] == 1

    bad = await logged_client.get(
        "/api/v1/dashboard/reports", params={"date_from": "2026-12-10", "date_to": "2026-12-01"}
    )
    assert bad.status_code == 400
