from httpx import AsyncClient


async def test_global_search(logged_client: AsyncClient) -> None:
    company = (
        await logged_client.post(
            "/api/v1/companies",
            json={"name": "Estética Bella", "segment": "Estética", "city": "Patos"},
        )
    ).json()
    await logged_client.post(
        "/api/v1/contacts", json={"name": "Isabela Rocha", "company_id": company["id"]}
    )
    await logged_client.post("/api/v1/tasks", json={"title": "Enviar proposta Bella"})

    res = (await logged_client.get("/api/v1/search", params={"q": "bella"})).json()
    assert [h["title"] for h in res["companies"]] == ["Estética Bella"]
    assert res["companies"][0]["subtitle"] == "Estética · Patos"
    # o contato aparece porque o nome da empresa entra na busca dele
    assert [h["title"] for h in res["contacts"]] == ["Isabela Rocha"]
    assert res["contacts"][0]["subtitle"] == "Estética Bella"
    assert [h["title"] for h in res["tasks"]] == ["Enviar proposta Bella"]

    empty = (await logged_client.get("/api/v1/search", params={"q": "zzzz"})).json()
    assert empty == {
        "contacts": [],
        "companies": [],
        "opportunities": [],
        "contracts": [],
        "tasks": [],
    }
