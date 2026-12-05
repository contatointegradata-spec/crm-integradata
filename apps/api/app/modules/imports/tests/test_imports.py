from httpx import AsyncClient

URL = "/api/v1/imports"


async def test_contacts_dry_run_then_import(logged_client: AsyncClient) -> None:
    await logged_client.post(
        "/api/v1/custom-fields",
        json={
            "entity": "contact",
            "label": "Nicho",
            "field_type": "select",
            "options": ["Estética"],
        },
    )
    rows = [
        {
            "name": "Ana",
            "email": "ana@x.com",
            "phone": "(34) 99999-0000",
            "whatsapp": "sim",
            "company": "Clínica Bella",
            "status": "Cliente",
            "tags": "vip; patos",
            "cf_nicho": "estetica",
        },
        {"name": "Beto", "email": "beto@x"},  # e-mail inválido
        {"name": "", "email": "sem-nome@x.com"},  # sem nome
        {"name": "Ana de novo", "email": "ANA@x.com"},  # duplicado dentro do arquivo
        {"name": "Carla", "status": "Rei"},  # status desconhecido
    ]
    preview = (
        await logged_client.post(f"{URL}/contacts", json={"rows": rows, "tags": ["importado"]})
    ).json()
    assert preview["dry_run"] is True
    assert (preview["created"], preview["skipped"]) == (1, 1)
    assert [e["row"] for e in preview["errors"]] == [2, 3, 5]
    assert "email" in preview["errors"][0]["fields"]
    # nada gravado na pré-visualização
    assert (await logged_client.get("/api/v1/contacts")).json()["items"] == []
    assert (await logged_client.get("/api/v1/tags")).json() == []

    res = await logged_client.post(
        f"{URL}/contacts", json={"rows": rows, "dry_run": False, "tags": ["importado"]}
    )
    assert res.json()["created"] == 1
    ana = (await logged_client.get("/api/v1/contacts")).json()["items"][0]
    assert ana["status"] == "customer"
    assert ana["phones"][0]["is_whatsapp"] is True
    assert ana["company"]["name"] == "Clínica Bella"
    assert sorted(t["name"] for t in ana["tags"]) == ["importado", "patos", "vip"]
    assert ana["custom_fields"] == {"nicho": "Estética"}


async def test_contacts_update_on_duplicate(logged_client: AsyncClient) -> None:
    await logged_client.post(
        "/api/v1/contacts", json={"name": "Ana", "emails": [{"email": "ana@x.com"}]}
    )
    rows = [{"name": "Ana Souza", "email": "ana@x.com", "phone": "34988887777", "city": "Patos"}]
    res = await logged_client.post(
        f"{URL}/contacts", json={"rows": rows, "dry_run": False, "on_duplicate": "update"}
    )
    assert res.json()["updated"] == 1
    ana = (await logged_client.get("/api/v1/contacts")).json()["items"][0]
    assert ana["name"] == "Ana Souza"
    assert ana["city"] == "Patos"
    assert [p["phone"] for p in ana["phones"]] == ["+5534988887777"]
    assert [e["email"] for e in ana["emails"]] == ["ana@x.com"]


async def test_companies_import(logged_client: AsyncClient) -> None:
    rows = [
        {"name": "Integra", "cnpj": "11.222.333/0001-81", "size": "Microempresa", "state": "MG"},
        {"legal_name": "Só Razão Ltda"},
        {"name": "Repetida", "cnpj": "11222333000181"},
        {"name": "CNPJ ruim", "cnpj": "123"},
    ]
    res = (
        await logged_client.post(
            f"{URL}/companies", json={"rows": rows, "dry_run": False, "on_duplicate": "create"}
        )
    ).json()
    assert res["created"] == 2
    assert [e["row"] for e in res["errors"]] == [3, 4]
    names = [c["name"] for c in (await logged_client.get("/api/v1/companies")).json()["items"]]
    assert names == ["Integra", "Só Razão Ltda"]


async def test_companies_template_row_imports_without_tags(logged_client: AsyncClient) -> None:
    """A linha de exemplo de docs/modelos/empresas.csv (já mapeada) entra sem erro e sem tag."""
    row = {
        "name": "Clínica Exemplo",
        "legal_name": "CLINICA EXEMPLO LTDA",
        "cnpj": "11.222.333/0001-81",
        "email": "contato@clinicaexemplo.com.br",
        "phone": "(34) 99876-5432",
        "website": "clinicaexemplo.com.br",
        "instagram": "@clinicaexemplo",
        "segment": "Clínica médica",
        "size": "ME",
        "address": "Rua Major Gote, 100 - Centro",
        "city": "Patos de Minas",
        "state": "MG",
        "zip_code": "38700-001",
        "source": "Prospecção CNPJ",
        "tags": "",
        "notes": "CNAE 8630503 · aberta em 10/03/2026 · celular direto",
    }
    res = await logged_client.post(f"{URL}/companies", json={"rows": [row], "dry_run": False})
    assert res.status_code == 200, res.text
    assert res.json()["created"] == 1 and res.json()["errors"] == []
    items = (await logged_client.get("/api/v1/companies", params={"q": "Exemplo"})).json()["items"]
    company = (await logged_client.get(f"/api/v1/companies/{items[0]['id']}")).json()
    assert company["cnpj"] == "11222333000181" and company["size"] == "me"
    assert company["phone"] == "+5534998765432" and company["tags"] == []
