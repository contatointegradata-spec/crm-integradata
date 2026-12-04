from fastapi import APIRouter, Depends, Request

from app.core.config import get_settings
from app.core.db import get_db
from app.modules.assistant import service
from app.modules.assistant.schemas import ChatIn, ChatOut, StatusOut
from app.modules.auth.deps import get_current_user
from app.modules.auth.models import User

router = APIRouter(prefix="/assistant", tags=["assistant"])


@router.get("/status", response_model=StatusOut, summary="IA configurada e tools disponíveis")
async def status(user: User = Depends(get_current_user)) -> StatusOut:
    tools = await service.tool_definitions(user)
    return StatusOut(
        configured=service.configured(),
        model=get_settings().assistant_model,
        tools=[
            {
                "name": t["name"],
                "label": service.LABELS.get(t["name"], t["name"]),
                "read_only": t["read_only"],
            }
            for t in tools
        ],
    )


@router.post("/chat", response_model=ChatOut, summary="Conversa com o assistente")
async def chat(data: ChatIn, request: Request, user: User = Depends(get_current_user)) -> ChatOut:
    # As tools abrem a própria sessão do banco (mesma fábrica das rotas; os testes a trocam).
    provider = request.app.dependency_overrides.get(get_db, get_db)
    result = await service.chat(data.messages, data.approve, user, provider)
    return ChatOut.model_validate(result)
