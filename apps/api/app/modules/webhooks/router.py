import uuid

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.security import generate_token
from app.modules.audit.service import record_audit
from app.modules.auth.deps import require_session_admin
from app.modules.auth.models import User
from app.modules.webhooks import service
from app.modules.webhooks.models import WEBHOOK_EVENTS
from app.modules.webhooks.schemas import DeliveryOut, WebhookIn, WebhookOut, WebhookUpdate

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.get("/events", response_model=list[str], summary="Eventos disponíveis")
async def list_events(_: User = Depends(require_session_admin)) -> list[str]:
    return list(WEBHOOK_EVENTS)


@router.get("", response_model=list[WebhookOut], summary="Listar webhooks de saída")
async def list_endpoints(
    db: AsyncSession = Depends(get_db), _: User = Depends(require_session_admin)
) -> list[WebhookOut]:
    return [WebhookOut.model_validate(e) for e in await service.list_endpoints(db)]


@router.post("", response_model=WebhookOut, status_code=201, summary="Cadastrar webhook")
async def create_endpoint(
    data: WebhookIn, db: AsyncSession = Depends(get_db), user: User = Depends(require_session_admin)
) -> WebhookOut:
    endpoint = await service.create_endpoint(
        db, data.name, str(data.url), list(data.events), data.is_active
    )
    await record_audit(
        db, action="webhook.created", actor=user, entity_type="webhook", entity_id=endpoint.id
    )
    await db.commit()
    return WebhookOut.model_validate(endpoint)


@router.patch("/{endpoint_id}", response_model=WebhookOut, summary="Editar webhook")
async def update_endpoint(
    endpoint_id: uuid.UUID,
    data: WebhookUpdate,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_session_admin),
) -> WebhookOut:
    endpoint = await service.get_endpoint(db, endpoint_id)
    if data.name is not None:
        endpoint.name = data.name
    if data.url is not None:
        endpoint.url = str(data.url)
    if data.events is not None:
        endpoint.events = sorted(set(data.events))
    if data.is_active is not None:
        endpoint.is_active = data.is_active
    if data.rotate_secret:
        endpoint.secret = f"whsec_{generate_token(24)}"
    await record_audit(
        db, action="webhook.updated", actor=user, entity_type="webhook", entity_id=endpoint.id
    )
    await db.commit()
    return WebhookOut.model_validate(endpoint)


@router.delete("/{endpoint_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Excluir webhook")
async def delete_endpoint(
    endpoint_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_session_admin),
) -> Response:
    endpoint = await service.get_endpoint(db, endpoint_id)
    await db.delete(endpoint)
    await record_audit(
        db, action="webhook.deleted", actor=user, entity_type="webhook", entity_id=endpoint_id
    )
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{endpoint_id}/test", response_model=DeliveryOut, summary="Enviar evento de teste")
async def send_test(
    endpoint_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_session_admin),
) -> DeliveryOut:
    endpoint = await service.get_endpoint(db, endpoint_id)
    delivery = await service.send_test(db, endpoint)
    await db.commit()
    return DeliveryOut.model_validate(delivery)


@router.get(
    "/{endpoint_id}/deliveries", response_model=list[DeliveryOut], summary="Últimas entregas"
)
async def list_deliveries(
    endpoint_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_session_admin),
) -> list[DeliveryOut]:
    await service.get_endpoint(db, endpoint_id)
    return [DeliveryOut.model_validate(d) for d in await service.list_deliveries(db, endpoint_id)]


@router.post(
    "/deliveries/{delivery_id}/retry", response_model=DeliveryOut, summary="Reenviar agora"
)
async def retry_delivery(
    delivery_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: User = Depends(require_session_admin),
) -> DeliveryOut:
    delivery = await service.get_delivery(db, delivery_id)
    if delivery.status == "failed":
        delivery.attempts = 0  # nova rodada completa de tentativas
    delivery = await service.deliver(db, delivery)
    await db.commit()
    return DeliveryOut.model_validate(delivery)
