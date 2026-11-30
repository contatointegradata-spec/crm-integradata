from httpx import AsyncClient


async def test_tags_crud_with_usage(logged_client: AsyncClient) -> None:
    tag = (
        await logged_client.post("/api/v1/tags", json={"name": " VIP ", "color": "brand"})
    ).json()
    assert tag["name"] == "VIP"
    res = await logged_client.post("/api/v1/tags", json={"name": "vip"})
    assert res.status_code == 409
    await logged_client.post("/api/v1/contacts", json={"name": "Ana", "tag_ids": [tag["id"]]})
    tags = (await logged_client.get("/api/v1/tags")).json()
    assert tags[0]["contacts_count"] == 1

    res = await logged_client.patch(f"/api/v1/tags/{tag['id']}", json={"name": "Cliente VIP"})
    assert res.json()["name"] == "Cliente VIP"
    assert (await logged_client.delete(f"/api/v1/tags/{tag['id']}")).status_code == 204
    contact = (await logged_client.get("/api/v1/contacts")).json()["items"][0]
    assert contact["tags"] == []


async def test_custom_fields_definitions_and_validation(logged_client: AsyncClient) -> None:
    url = "/api/v1/custom-fields"
    res = await logged_client.post(
        url, json={"entity": "company", "label": "Nº de funcionários", "field_type": "number"}
    )
    assert res.json()["key"] == "no_de_funcionarios"
    await logged_client.post(
        url,
        json={
            "entity": "company",
            "label": "Serviços",
            "field_type": "multiselect",
            "options": ["Site", "Tráfego", "Automação"],
        },
    )
    await logged_client.post(
        url, json={"entity": "company", "label": "Cliente desde", "field_type": "date"}
    )
    res = await logged_client.post(
        url, json={"entity": "company", "label": "Sem opções", "field_type": "select"}
    )
    assert res.status_code == 422

    company = await logged_client.post(
        "/api/v1/companies",
        json={
            "name": "Integra",
            "custom_fields": {
                "no_de_funcionarios": "12",
                "servicos": "site, trafego",
                "cliente_desde": "01/03/2025",
            },
        },
    )
    assert company.status_code == 201, company.text
    assert company.json()["custom_fields"] == {
        "no_de_funcionarios": 12,
        "servicos": ["Site", "Tráfego"],
        "cliente_desde": "2025-03-01",
    }
    res = await logged_client.post(
        "/api/v1/companies",
        json={"name": "X", "custom_fields": {"servicos": "Padaria", "cliente_desde": "ontem"}},
    )
    assert res.status_code == 422
    assert set(res.json()["details"]) == {"servicos", "cliente_desde"}

    fields = (await logged_client.get(url, params={"entity": "company"})).json()
    assert len(fields) == 3
    res = await logged_client.patch(f"{url}/{fields[0]['id']}", json={"required": True})
    assert res.json()["required"] is True
    res = await logged_client.post("/api/v1/companies", json={"name": "Sem campo obrigatório"})
    assert res.status_code == 422
