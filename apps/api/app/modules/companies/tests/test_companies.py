from httpx import AsyncClient

URL = "/api/v1/companies"
CNPJ = "11.222.333/0001-81"


async def test_create_validates_and_normalizes(logged_client: AsyncClient) -> None:
    res = await logged_client.post(
        URL,
        json={
            "name": "Clínica Bella",
            "cnpj": CNPJ,
            "website": "clinicabella.com.br",
            "instagram": "https://instagram.com/clinicabella/",
            "phone": "(34) 3821-0000",
            "zip_code": "38700000",
            "state": "mg",
            "size": "me",
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["cnpj"] == "11222333000181"
    assert body["website"] == "https://clinicabella.com.br"
    assert body["instagram"] == "clinicabella"
    assert body["phone"] == "+553438210000"
    assert body["zip_code"] == "38700-000"
    assert body["state"] == "MG"

    res = await logged_client.post(URL, json={"name": "Outra", "cnpj": "11222333000181"})
    assert res.status_code == 409
    assert res.json()["code"] == "duplicate_cnpj"

    res = await logged_client.post(URL, json={"name": "X", "cnpj": "11.222.333/0001-00"})
    assert res.status_code == 422
    assert res.json()["details"][0]["msg"] == "CNPJ inválido."


async def test_search_by_cnpj_and_contacts_count(logged_client: AsyncClient) -> None:
    company = (await logged_client.post(URL, json={"name": "Integra", "cnpj": CNPJ})).json()
    await logged_client.post("/api/v1/contacts", json={"name": "Ana", "company_id": company["id"]})
    for q in ("11222333", "11.222.333/0001-81", "integra"):
        items = (await logged_client.get(URL, params={"q": q})).json()["items"]
        assert [c["name"] for c in items] == ["Integra"], q
        assert items[0]["contacts_count"] == 1

    contacts = (
        await logged_client.get("/api/v1/contacts", params={"company_id": company["id"]})
    ).json()["items"]
    assert [c["name"] for c in contacts] == ["Ana"]


async def test_update_delete_restore_timeline(logged_client: AsyncClient) -> None:
    company = (await logged_client.post(URL, json={"name": "Integra"})).json()
    contact = (
        await logged_client.post(
            "/api/v1/contacts", json={"name": "Ana", "company_id": company["id"]}
        )
    ).json()
    await logged_client.post(
        "/api/v1/activities",
        json={"kind": "call", "subject": "Ligação de apresentação", "contact_id": contact["id"]},
    )
    res = await logged_client.patch(f"{URL}/{company['id']}", json={"segment": "Saúde", "name": ""})
    assert res.status_code == 422  # nome não pode ficar vazio
    res = await logged_client.patch(f"{URL}/{company['id']}", json={"segment": "Saúde"})
    assert res.json()["segment"] == "Saúde"

    timeline = (await logged_client.get(f"{URL}/{company['id']}/timeline")).json()["items"]
    call = next(a for a in timeline if a["kind"] == "call")
    assert call["contact_name"] == "Ana"

    assert (await logged_client.delete(f"{URL}/{company['id']}")).status_code == 204
    assert (await logged_client.get(f"{URL}/{company['id']}")).status_code == 404
    assert (await logged_client.post(f"{URL}/{company['id']}/restore")).status_code == 200


async def test_export(logged_client: AsyncClient) -> None:
    await logged_client.post(URL, json={"name": "Integra", "cnpj": CNPJ})
    content = (await logged_client.get(f"{URL}/export.csv")).content.decode()
    assert "Integra;;11.222.333/0001-81" in content
