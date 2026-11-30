from httpx import AsyncClient


async def _contact(client: AsyncClient, **data: object) -> dict:
    res = await client.post("/api/v1/contacts?allow_duplicate=true", json=data)
    assert res.status_code == 201, res.text
    return res.json()


async def test_contact_duplicates_and_merge(logged_client: AsyncClient) -> None:
    tag = (await logged_client.post("/api/v1/tags", json={"name": "vip"})).json()
    a = await _contact(logged_client, name="Ana Souza", emails=[{"email": "ana@x.com"}])
    b = await _contact(
        logged_client,
        name="Ana S.",
        emails=[{"email": "ana@x.com"}, {"email": "ana2@x.com"}],
        phones=[{"phone": "34999990000"}],
        city="Patos de Minas",
        tag_ids=[tag["id"]],
        consent_status="opt_out",
    )
    c = await _contact(logged_client, name="ana souza")  # mesmo nome
    await _contact(logged_client, name="Outra Pessoa")
    await logged_client.post(
        "/api/v1/activities", json={"kind": "note", "body": "nota da B", "contact_id": b["id"]}
    )
    await logged_client.post("/api/v1/tasks", json={"title": "Tarefa da C", "contact_id": c["id"]})

    groups = (await logged_client.get("/api/v1/duplicates/contacts")).json()
    assert len(groups) == 1
    assert {i["id"] for i in groups[0]["items"]} == {a["id"], b["id"], c["id"]}
    assert "email" in groups[0]["reasons"]
    assert "name" in groups[0]["reasons"]

    res = await logged_client.post(
        "/api/v1/contacts/merge", json={"target_id": a["id"], "source_ids": [b["id"], c["id"]]}
    )
    assert res.status_code == 200, res.text
    merged = res.json()
    assert merged["name"] == "Ana Souza"
    assert [e["email"] for e in merged["emails"]] == ["ana@x.com", "ana2@x.com"]
    assert merged["phones"][0]["phone"] == "+5534999990000"
    assert merged["city"] == "Patos de Minas"
    assert merged["consent_status"] == "opt_out"  # opt-out sempre vence
    assert [t["name"] for t in merged["tags"]] == ["vip"]

    assert (await logged_client.get(f"/api/v1/contacts/{b['id']}")).status_code == 404
    timeline = (await logged_client.get(f"/api/v1/contacts/{a['id']}/timeline")).json()["items"]
    assert timeline[0]["subject"].startswith("Mesclado com:")
    assert any(item["body"] == "nota da B" for item in timeline)
    tasks = (await logged_client.get("/api/v1/tasks", params={"contact_id": a["id"]})).json()
    assert [t["title"] for t in tasks] == ["Tarefa da C"]
    assert (await logged_client.get("/api/v1/duplicates/contacts")).json() == []


async def test_company_duplicates_and_merge(logged_client: AsyncClient) -> None:
    url = "/api/v1/companies"
    a = (await logged_client.post(url, json={"name": "Clínica Bella", "city": "Patos"})).json()
    b = (
        await logged_client.post(
            url, json={"name": "clinica bella", "city": "Patos", "cnpj": "11222333000181"}
        )
    ).json()
    await logged_client.post(url, json={"name": "Clínica Bella", "city": "Uberlândia"})
    contact = (
        await logged_client.post("/api/v1/contacts", json={"name": "Ana", "company_id": b["id"]})
    ).json()

    groups = (await logged_client.get("/api/v1/duplicates/companies")).json()
    assert len(groups) == 1
    assert {i["id"] for i in groups[0]["items"]} == {a["id"], b["id"]}

    merged = (
        await logged_client.post(
            f"{url}/merge", json={"target_id": a["id"], "source_ids": [b["id"]]}
        )
    ).json()
    assert merged["cnpj"] == "11222333000181"
    moved = (await logged_client.get(f"/api/v1/contacts/{contact['id']}")).json()
    assert moved["company"]["id"] == a["id"]

    res = await logged_client.post(
        f"{url}/merge", json={"target_id": a["id"], "source_ids": [a["id"]]}
    )
    assert res.status_code == 422
