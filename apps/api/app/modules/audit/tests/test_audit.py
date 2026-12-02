from httpx import AsyncClient

from app.conftest import ADMIN_EMAIL, ADMIN_PASSWORD


async def test_audit_log_lists_and_filters(logged_client: AsyncClient) -> None:
    await logged_client.post("/api/v1/contacts", json={"name": "Ana"})
    res = await logged_client.get("/api/v1/audit")
    assert res.status_code == 200
    actions = [i["action"] for i in res.json()["items"]]
    assert "auth.login" in actions and "contact.created" in actions
    only = (await logged_client.get("/api/v1/audit", params={"action": "contact."})).json()
    assert {i["action"] for i in only["items"]} == {"contact.created"}
    assert only["items"][0]["actor"]["name"] == "Admin"
    page = (await logged_client.get("/api/v1/audit", params={"limit": 1})).json()
    assert len(page["items"]) == 1 and page["next_cursor"]


async def test_change_password(logged_client: AsyncClient) -> None:
    wrong = await logged_client.post(
        "/api/v1/auth/password",
        json={"current_password": "errada", "new_password": "outra-senha-forte"},
    )
    assert wrong.status_code == 400
    short = await logged_client.post(
        "/api/v1/auth/password",
        json={"current_password": ADMIN_PASSWORD, "new_password": "curta"},
    )
    assert short.status_code == 422
    ok = await logged_client.post(
        "/api/v1/auth/password",
        json={"current_password": ADMIN_PASSWORD, "new_password": "outra-senha-forte"},
    )
    assert ok.status_code == 204
    assert (await logged_client.get("/api/v1/auth/me")).status_code == 200  # sessão atual segue
    relog = await logged_client.post(
        "/api/v1/auth/login", json={"email": ADMIN_EMAIL, "password": "outra-senha-forte"}
    )
    assert relog.status_code == 200
