"""Regras de autenticação: criar usuário, login, validar e encerrar sessão."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import (
    MIN_PASSWORD_LENGTH,
    generate_token,
    hash_password,
    hash_token,
    password_needs_rehash,
    verify_password,
)
from app.modules.auth.models import User, UserSession


def normalize_email(email: str) -> str:
    return email.strip().lower()


def utcnow() -> datetime:
    return datetime.now(UTC)


async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    result = await db.execute(
        select(User).where(User.email == normalize_email(email), User.deleted_at.is_(None))
    )
    return result.scalar_one_or_none()


async def create_user(
    db: AsyncSession, *, email: str, name: str, password: str, role: str = "member"
) -> User:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise AppError(
            422,
            "weak_password",
            f"A senha precisa ter pelo menos {MIN_PASSWORD_LENGTH} caracteres.",
        )
    if await get_user_by_email(db, email):
        raise AppError(409, "email_taken", "Já existe um usuário com este e-mail.")
    user = User(
        email=normalize_email(email),
        name=name.strip(),
        password_hash=hash_password(password),
        role=role,
    )
    db.add(user)
    await db.flush()
    return user


async def authenticate(db: AsyncSession, email: str, password: str) -> User | None:
    user = await get_user_by_email(db, email)
    # verify_password roda mesmo sem usuário, para o tempo de resposta ser parecido.
    ok = verify_password(user.password_hash if user else None, password)
    if not user or not ok or not user.is_active:
        return None
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    return user


async def create_session(
    db: AsyncSession, user: User, *, ip: str | None, user_agent: str | None
) -> tuple[UserSession, str]:
    """Cria a sessão e devolve (sessão, token em texto puro — só vai para o cookie)."""
    settings = get_settings()
    token = generate_token()
    now = utcnow()
    session = UserSession(
        user_id=user.id,
        token_hash=hash_token(token),
        csrf_token=generate_token(24),
        expires_at=now + timedelta(hours=settings.session_ttl_hours),
        ip=ip,
        user_agent=(user_agent or "")[:500] or None,
    )
    user.last_login_at = now
    db.add(session)
    await db.flush()
    return session, token


async def get_valid_session(db: AsyncSession, token: str) -> UserSession | None:
    result = await db.execute(
        select(UserSession)
        .join(User, User.id == UserSession.user_id)
        .where(
            UserSession.token_hash == hash_token(token),
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > utcnow(),
            User.is_active.is_(True),
            User.deleted_at.is_(None),
        )
    )
    return result.scalar_one_or_none()


async def revoke_session(db: AsyncSession, session: UserSession) -> None:
    session.revoked_at = utcnow()
    await db.flush()
