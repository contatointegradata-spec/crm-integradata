from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.conftest import ADMIN_EMAIL, ADMIN_PASSWORD
from app.core.security import hash_password, verify_password
from app.models import AuditLog, User, UserSession

LOGIN = "/api/v1/auth/login"
ME = "/api/v1/auth/me"
LOGOUT = "/api/v1/auth/logout"


def test_password_hash_roundtrip() -> None:
    h = hash_password("uma-senha-forte")
    assert h.startswith("$argon2")
    assert verify_password(h, "uma-senha-forte")
    assert not verify_password(h, "errada")
    assert not verify_password(None, "qualquer")


async def test_login_sets_httponly_cookie_and_returns_csrf(
    client: AsyncClient, admin: User
) -> None:
    res = await client.post(LOGIN, json={"email": ADMIN_EMAIL.upper(), "password": ADMIN_PASSWORD})
    assert res.status_code == 200
    body = res.json()
    assert body["user"]["email"] == ADMIN_EMAIL
    assert body["csrf_token"]
    cookie = res.headers["set-cookie"].lower()
    assert "crm_session=" in cookie
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "password_hash" not in res.text


async def test_login_wrong_password(client: AsyncClient, admin: User, db: AsyncSession) -> None:
    res = await client.post(LOGIN, json={"email": ADMIN_EMAIL, "password": "errada"})
    assert res.status_code == 401
    assert res.json()["code"] == "invalid_credentials"
    actions = (await db.execute(select(AuditLog.action))).scalars().all()
    assert "auth.login_failed" in actions


async def test_login_unknown_email_same_error(client: AsyncClient) -> None:
    res = await client.post(LOGIN, json={"email": "ninguem@x.com", "password": "abc"})
    assert res.status_code == 401
    assert res.json()["code"] == "invalid_credentials"


async def test_login_validation_error_format(client: AsyncClient) -> None:
    res = await client.post(LOGIN, json={"email": "nao-e-email", "password": ""})
    assert res.status_code == 422
    body = res.json()
    assert body["code"] == "validation_error"
    assert isinstance(body["details"], list)


async def test_login_rate_limited(client: AsyncClient, admin: User) -> None:
    # conftest define LOGIN_MAX_ATTEMPTS=3
    for _ in range(3):
        await client.post(LOGIN, json={"email": ADMIN_EMAIL, "password": "errada"})
    res = await client.post(LOGIN, json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert res.status_code == 429
    assert res.json()["code"] == "rate_limited"
    assert int(res.headers["retry-after"]) > 0


async def test_me_requires_auth(client: AsyncClient) -> None:
    res = await client.get(ME)
    assert res.status_code == 401
    assert res.json()["code"] == "not_authenticated"


async def test_me_returns_user(logged_client: AsyncClient) -> None:
    res = await logged_client.get(ME)
    assert res.status_code == 200
    assert res.json()["user"]["role"] == "admin"


async def test_logout_requires_csrf(logged_client: AsyncClient) -> None:
    token = logged_client.headers.pop("X-CSRF-Token")
    res = await logged_client.post(LOGOUT)
    assert res.status_code == 403
    assert res.json()["code"] == "csrf_failed"

    logged_client.headers["X-CSRF-Token"] = "token-errado"
    assert (await logged_client.post(LOGOUT)).status_code == 403

    logged_client.headers["X-CSRF-Token"] = token
    assert (await logged_client.post(LOGOUT)).status_code == 204


async def test_logout_revokes_session(logged_client: AsyncClient, db: AsyncSession) -> None:
    res = await logged_client.post(LOGOUT)
    assert res.status_code == 204
    session = (await db.execute(select(UserSession))).scalar_one()
    assert session.revoked_at is not None
    # O cookie antigo não vale mais, mesmo que o navegador o reenviasse.
    cookie = session.token_hash  # só o hash fica no banco
    assert len(cookie) == 64
    assert (await logged_client.get(ME)).status_code == 401


async def test_inactive_user_cannot_login(
    client: AsyncClient, admin: User, db: AsyncSession
) -> None:
    user = await db.get(User, admin.id)
    assert user is not None
    user.is_active = False
    await db.commit()
    res = await client.post(LOGIN, json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert res.status_code == 401
