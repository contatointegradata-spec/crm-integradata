from httpx import AsyncClient


async def test_healthz(client: AsyncClient) -> None:
    res = await client.get("/healthz")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}
    assert res.headers["x-request-id"]
    assert res.headers["x-content-type-options"] == "nosniff"


async def test_healthz_keeps_incoming_request_id(client: AsyncClient) -> None:
    res = await client.get("/healthz", headers={"X-Request-ID": "abc123"})
    assert res.headers["x-request-id"] == "abc123"


async def test_readyz_checks_database(client: AsyncClient) -> None:
    res = await client.get("/readyz")
    assert res.status_code == 200
    assert res.json()["checks"] == {"database": "ok"}


async def test_unknown_route_uses_standard_error(client: AsyncClient) -> None:
    res = await client.get("/api/v1/nao-existe")
    assert res.status_code == 404
    assert res.json() == {
        "code": "not_found",
        "message": "Recurso não encontrado.",
        "details": None,
    }
