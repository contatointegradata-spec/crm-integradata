import uuid

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.modules.api_keys import service
from app.modules.api_keys.schemas import ApiKeyCreated, ApiKeyIn, ApiKeyOut
from app.modules.audit.service import record_audit
from app.modules.auth.deps import require_session_admin
from app.modules.auth.models import User

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


@router.get("", response_model=list[ApiKeyOut], summary="Listar API Keys")
async def list_keys(
    db: AsyncSession = Depends(get_db), _: User = Depends(require_session_admin)
) -> list[ApiKeyOut]:
    return [ApiKeyOut.model_validate(k) for k in await service.list_keys(db)]


@router.post("", response_model=ApiKeyCreated, status_code=201, summary="Criar API Key")
async def create_key(
    data: ApiKeyIn, db: AsyncSession = Depends(get_db), user: User = Depends(require_session_admin)
) -> ApiKeyCreated:
    api_key, raw = await service.create_key(db, data.name, list(data.scopes), user)
    await record_audit(
        db, action="api_key.created", actor=user, entity_type="api_key", entity_id=api_key.id
    )
    await db.commit()
    return ApiKeyCreated.model_validate(
        {**ApiKeyOut.model_validate(api_key).model_dump(), "key": raw}
    )


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Revogar API Key")
async def revoke_key(
    key_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_session_admin),
) -> Response:
    api_key = await service.get_key(db, key_id)
    await service.revoke_key(db, api_key)
    await record_audit(
        db, action="api_key.revoked", actor=user, entity_type="api_key", entity_id=api_key.id
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
