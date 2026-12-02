"""O funil de leads do WhatsApp no pipeline "Prospecção (outbound)".

Antes era uma coluna "status" na planilha; agora são etapas do pipeline:
NOVO/ABORDADO → Novo lead · RESPONDEU → Primeiro contato · QUALIFICADO → Qualificado ·
reunião → Reunião agendada. As etapas são achadas pelo nome; se alguém renomear, cai no
primeiro pipeline (e na primeira etapa aberta).
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.pipelines import service as pipelines_service
from app.modules.pipelines.models import Pipeline, Stage

PIPELINE_NAME = "Prospecção (outbound)"
NEW = "Novo lead"
CONTACTED = "Primeiro contato"
QUALIFIED = "Qualificado"
MEETING = "Reunião agendada"

# Status da planilha antiga → etapa
SHEET_STATUS = {
    "NOVO": NEW,
    "ABORDADO": NEW,
    "RESPONDEU": CONTACTED,
    "QUALIFICADO": QUALIFIED,
    "FOLLOW_UP_ENVIADO": QUALIFIED,
    "AGENDADO": MEETING,
    "REUNIAO_AGENDADA": MEETING,
}


async def pipeline(db: AsyncSession) -> Pipeline:
    await pipelines_service.ensure_defaults(db)
    found = await db.scalar(select(Pipeline).where(Pipeline.name == PIPELINE_NAME))
    if found is None:
        found = (await pipelines_service.list_pipelines(db))[0]
    return found


async def stage(db: AsyncSession, name: str) -> Stage:
    """Etapa pelo nome no pipeline do funil (ou a primeira aberta, se não existir)."""
    p = await pipeline(db)
    stages = sorted(p.stages, key=lambda s: s.position)
    for s in stages:
        if s.name.casefold() == name.casefold():
            return s
    return next(s for s in stages if s.kind == "open")


def rank(s: Stage) -> int:
    """Posição para comparar "mais adiante no funil" (ganho/perdido contam como finais)."""
    return 10_000 if s.kind != "open" else s.position
