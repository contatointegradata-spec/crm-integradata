from httpx import AsyncClient


async def _create_key(client: AsyncClient, scopes: list[str] | None = None) -> dict:
    body: dict = {"name": "n8n"}
    if scopes is not None:
        body["scopes"] = scopes
    res = await client.post("/api/v1/api-keys", json=body)
    assert res.status_code == 201, res.text
    return res.json()


def _as_bearer(client: AsyncClient, key: str) -> None:
    """Simula o n8n: sem cookie de sessão e sem CSRF, só o header Authorization."""
    client.cookies.clear()
    client.headers.pop("X-CSRF-Token", None)
    client.headers["Authorization"] = f"Bearer {key}"


async def test_key_is_shown_once_and_listed_without_secret(logged_client: AsyncClient) -> None:
    created = await _create_key(logged_client)
    assert created["key"].startswith(f"crm_{created['prefix']}_")
    listed = (await logged_client.get("/api/v1/api-keys")).json()
    assert listed[0]["prefix"] == created["prefix"]
    assert "key" not in listed[0]
    assert listed[0]["scopes"] == ["read", "write"]


async def test_bearer_key_reads_and_writes_without_csrf(logged_client: AsyncClient) -> None:
    created = await _create_key(logged_client)
    _as_bearer(logged_client, created["key"])
    assert (await logged_client.get("/api/v1/contacts")).status_code == 200
    res = await logged_client.post("/api/v1/contacts", json={"name": "Lead via n8n"})
    assert res.status_code == 201, res.text
    # Quem criou a chave vira o responsável.
    assert res.json()["owner"]["name"] == "Admin"


async def test_read_only_key_cannot_write(logged_client: AsyncClient) -> None:
    created = await _create_key(logged_client, ["read"])
    _as_bearer(logged_client, created["key"])
    assert (await logged_client.get("/api/v1/contacts")).status_code == 200
    res = await logged_client.post("/api/v1/contacts", json={"name": "X"})
    assert res.status_code == 403
    assert res.json()["code"] == "insufficient_scope"


async def test_revoked_or_invalid_key_is_refused(logged_client: AsyncClient) -> None:
    created = await _create_key(logged_client)
    assert (await logged_client.delete(f"/api/v1/api-keys/{created['id']}")).status_code == 204
    _as_bearer(logged_client, created["key"])
    res = await logged_client.get("/api/v1/contacts")
    assert res.status_code == 401
    assert res.json()["code"] == "invalid_api_key"
    _as_bearer(logged_client, "crm_naoexiste_123")
    assert (await logged_client.get("/api/v1/contacts")).status_code == 401


async def test_api_key_cannot_manage_keys_or_webhooks(logged_client: AsyncClient) -> None:
    created = await _create_key(logged_client)
    _as_bearer(logged_client, created["key"])
    assert (await logged_client.get("/api/v1/api-keys")).status_code == 401
    assert (await logged_client.get("/api/v1/webhooks")).status_code == 401
