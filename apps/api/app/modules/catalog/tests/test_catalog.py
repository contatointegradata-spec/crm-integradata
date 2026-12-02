from httpx import AsyncClient


async def test_services_crud_and_bulk(logged_client: AsyncClient) -> None:
    res = await logged_client.post(
        "/api/v1/services",
        json={"name": "Site institucional", "price_from": "1500.00", "duration": "2 semanas"},
    )
    assert res.status_code == 201, res.text
    assert res.json()["price_from"] == "1500.00"
    dup = await logged_client.post("/api/v1/services", json={"name": "site institucional"})
    assert dup.status_code == 409

    bulk = await logged_client.post(
        "/api/v1/services/bulk",
        json={
            "items": [
                {"name": "Site institucional", "description": "Site rápido e responsivo"},
                {"name": "Automação com n8n", "price_note": "sob consulta", "is_active": False},
            ]
        },
    )
    assert bulk.json() == {"created": 1, "updated": 1}

    all_items = (await logged_client.get("/api/v1/services")).json()
    assert len(all_items) == 2
    active = (await logged_client.get("/api/v1/services", params={"active": True})).json()
    assert [s["name"] for s in active] == ["Site institucional"]
    assert active[0]["description"] == "Site rápido e responsivo"

    sid = active[0]["id"]
    res = await logged_client.patch(f"/api/v1/services/{sid}", json={"is_active": False})
    assert res.json()["is_active"] is False
    assert (await logged_client.delete(f"/api/v1/services/{sid}")).status_code == 204
