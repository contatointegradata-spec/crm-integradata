import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import generate_token, hash_token
from app.modules.api_keys.models import ApiKey
from app.modules.auth.models import User

KEY_PREFIX = "crm_"
# Evita uma escrita no banco a cada requisição: o "último uso" é atualizado no máximo 1x/min.
LAST_USED_RESOLUTION = timedelta(minutes=1)


def _new_key() -> tuple[str, str]:
    prefix = secrets.token_hex(4)  # 8 caracteres, visível na tela
    return prefix, f"{KEY_PREFIX}{prefix}_{generate_token(32)}"


async def list_keys(db: AsyncSession) -> list[ApiKey]:
    stmt = select(ApiKey).order_by(ApiKey.revoked_at.is_not(None), ApiKey.created_at.desc())
    return list((await db.execute(stmt)).scalars())


async def create_key(
    db: AsyncSession, name: str, scopes: list[str], actor: User
) -> tuple[ApiKey, str]:
    prefix, key = _new_key()
    api_key = ApiKey(
        name=name,
        prefix=prefix,
        key_hash=hash_token(key),
        scopes=sorted(set(scopes)),
        created_by_id=actor.id,
    )
    db.add(api_key)
    await db.flush()
    await db.refresh(api_key, ["created_by"])
    return api_key, key


async def get_key(db: AsyncSession, key_id: uuid.UUID) -> ApiKey:
    api_key = await db.get(ApiKey, key_id)
    if not api_key:
        raise AppError(404, "not_found", "Chave não encontrada.")
    return api_key


async def revoke_key(db: AsyncSession, api_key: ApiKey) -> None:
    if api_key.revoked_at is None:
        api_key.revoked_at = datetime.now(UTC)
        await db.flush()


async def authenticate(db: AsyncSession, raw_key: str) -> tuple[ApiKey, User] | None:
    """Valida uma chave recebida no header `Authorization: Bearer ...`.

    Devolve a chave e o usuário em nome de quem ela age, ou None se for inválida,
    revogada ou se o criador estiver inativo/excluído.
    """
    if not raw_key.startswith(KEY_PREFIX):
        return None
    api_key = (
        await db.execute(select(ApiKey).where(ApiKey.key_hash == hash_token(raw_key)))
    ).scalar_one_or_none()
    if api_key is None or api_key.revoked_at is not None:
        return None
    user = api_key.created_by
    if user is None or not user.is_active or user.deleted_at is not None:
        return None
    now = datetime.now(UTC)
    last = api_key.last_used_at
    if last is not None and last.tzinfo is None:  # SQLite (testes) devolve sem fuso
        last = last.replace(tzinfo=UTC)
    if last is None or now - last > LAST_USED_RESOLUTION:
        api_key.last_used_at = now
        await db.commit()
    return api_key, user
