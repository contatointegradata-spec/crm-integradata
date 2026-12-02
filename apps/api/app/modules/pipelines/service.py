import uuid

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.modules.opportunities.models import Opportunity
from app.modules.pipelines.models import Pipeline, Stage
from app.modules.pipelines.schemas import PipelineIn, StageIn, StageUpdate

# Pipelines iniciais do briefing. Criados na primeira vez que alguém abre o pipeline.
DEFAULT_PIPELINES: list[tuple[str, list[tuple[str, str, int, str]]]] = [
    (
        "Prospecção (outbound)",
        [
            ("Novo lead", "info", 10, "open"),
            ("Primeiro contato", "neutral", 20, "open"),
            # Conversou no WhatsApp e demonstrou interesse real (ver modules/conversations).
            ("Qualificado", "info", 30, "open"),
            ("Reunião agendada", "brand", 40, "open"),
            ("Proposta enviada", "warning", 60, "open"),
            ("Negociação", "warning", 80, "open"),
            ("Ganho", "success", 100, "won"),
            ("Perdido", "danger", 0, "lost"),
        ],
    ),
    (
        "Projetos/Vendas",
        [
            ("Briefing", "info", 20, "open"),
            ("Proposta", "brand", 50, "open"),
            ("Negociação", "warning", 75, "open"),
            ("Fechado (ganho)", "success", 100, "won"),
            ("Perdido", "danger", 0, "lost"),
        ],
    ),
]

GENERIC_STAGES = [
    StageIn(name="Novo", color="info", probability=10),
    StageIn(name="Em andamento", color="brand", probability=50),
    StageIn(name="Ganho", color="success", probability=100, kind="won"),
    StageIn(name="Perdido", color="danger", probability=0, kind="lost"),
]


async def ensure_defaults(db: AsyncSession) -> None:
    if await db.scalar(select(func.count()).select_from(Pipeline)):
        return
    for position, (name, stages) in enumerate(DEFAULT_PIPELINES):
        pipeline = Pipeline(name=name, position=position, is_archived=False)
        pipeline.stages = [
            Stage(name=n, color=c, probability=p, kind=k, position=i)
            for i, (n, c, p, k) in enumerate(stages)
        ]
        db.add(pipeline)
    await db.flush()


async def list_pipelines(db: AsyncSession, include_archived: bool = False) -> list[Pipeline]:
    await ensure_defaults(db)
    stmt = select(Pipeline).order_by(Pipeline.position, Pipeline.created_at)
    if not include_archived:
        stmt = stmt.where(Pipeline.is_archived.is_(False))
    return list((await db.execute(stmt)).scalars())


async def get_pipeline(db: AsyncSession, pipeline_id: uuid.UUID) -> Pipeline:
    pipeline = await db.get(Pipeline, pipeline_id)
    if not pipeline:
        raise AppError(404, "not_found", "Pipeline não encontrado.")
    return pipeline


async def get_stage(db: AsyncSession, stage_id: uuid.UUID) -> Stage:
    stage = await db.get(Stage, stage_id)
    if not stage:
        raise AppError(404, "not_found", "Etapa não encontrada.")
    return stage


async def create_pipeline(db: AsyncSession, data: PipelineIn) -> Pipeline:
    await ensure_defaults(db)  # os padrões nascem antes do primeiro pipeline criado à mão
    stages = data.stages or GENERIC_STAGES
    if not any(s.kind == "open" for s in stages):
        raise AppError(
            422, "open_stage_required", "O pipeline precisa de ao menos uma etapa aberta."
        )
    position = await db.scalar(select(func.coalesce(func.max(Pipeline.position), -1))) or 0
    pipeline = Pipeline(name=data.name, position=position + 1, is_archived=False)
    pipeline.stages = [
        Stage(name=s.name, color=s.color, probability=s.probability, kind=s.kind, position=i)
        for i, s in enumerate(stages)
    ]
    db.add(pipeline)
    await db.flush()
    return pipeline


async def count_opportunities(
    db: AsyncSession,
    *,
    pipeline_id: uuid.UUID | None = None,
    stage_id: uuid.UUID | None = None,
) -> int:
    stmt = select(func.count()).select_from(Opportunity).where(Opportunity.deleted_at.is_(None))
    if pipeline_id:
        stmt = stmt.where(Opportunity.pipeline_id == pipeline_id)
    if stage_id:
        stmt = stmt.where(Opportunity.stage_id == stage_id)
    return int(await db.scalar(stmt) or 0)


async def add_stage(db: AsyncSession, pipeline: Pipeline, data: StageIn) -> Stage:
    # Nova etapa aberta entra antes das finais (ganho/perdido); final vai para o fim.
    stages = list(pipeline.stages)
    insert_at = len(stages)
    if data.kind == "open":
        insert_at = next((i for i, s in enumerate(stages) if s.kind != "open"), len(stages))
    stage = Stage(
        pipeline_id=pipeline.id,
        name=data.name,
        color=data.color,
        probability=data.probability,
        kind=data.kind,
    )
    stages.insert(insert_at, stage)
    for i, s in enumerate(stages):
        s.position = i
    db.add(stage)
    await db.flush()
    await db.refresh(pipeline, ["stages"])
    return stage


async def update_stage(db: AsyncSession, stage: Stage, data: StageUpdate) -> Stage:
    values = data.model_dump(exclude_unset=True, exclude_none=True)
    if values.get("kind") and values["kind"] != stage.kind:
        pipeline = await get_pipeline(db, stage.pipeline_id)
        others_open = [s for s in pipeline.stages if s.kind == "open" and s.id != stage.id]
        if stage.kind == "open" and not others_open:
            raise AppError(
                422, "open_stage_required", "O pipeline precisa de ao menos uma etapa aberta."
            )
        # Oportunidades nessa etapa passam a ter o novo status (aberta/ganha/perdida).
        await db.execute(
            update(Opportunity)
            .where(Opportunity.stage_id == stage.id)
            .values(status=values["kind"])
            .execution_options(synchronize_session=False)
        )
    for key, value in values.items():
        setattr(stage, key, value)
    await db.flush()
    return stage


async def delete_stage(db: AsyncSession, stage: Stage, move_to: uuid.UUID | None) -> None:
    pipeline = await get_pipeline(db, stage.pipeline_id)
    if stage.kind == "open" and sum(1 for s in pipeline.stages if s.kind == "open") == 1:
        raise AppError(
            422, "open_stage_required", "O pipeline precisa de ao menos uma etapa aberta."
        )
    in_use = await count_opportunities(db, stage_id=stage.id)
    if in_use:
        target = await get_stage(db, move_to) if move_to else None
        if not target or target.pipeline_id != stage.pipeline_id or target.id == stage.id:
            raise AppError(
                409,
                "stage_in_use",
                f"Há {in_use} oportunidade(s) nesta etapa. Escolha para onde movê-las.",
                details={"count": in_use},
            )
        await db.execute(
            update(Opportunity)
            .where(Opportunity.stage_id == stage.id)
            .values(stage_id=target.id, status=target.kind)
            .execution_options(synchronize_session=False)
        )
    pipeline.stages.remove(stage)
    for i, s in enumerate(pipeline.stages):
        s.position = i
    await db.flush()


async def reorder_stages(db: AsyncSession, pipeline: Pipeline, stage_ids: list[uuid.UUID]) -> None:
    by_id = {s.id: s for s in pipeline.stages}
    if set(stage_ids) != set(by_id):
        raise AppError(422, "invalid_order", "Envie todas as etapas do pipeline, na nova ordem.")
    for i, sid in enumerate(stage_ids):
        by_id[sid].position = i
    await db.flush()
    await db.refresh(pipeline, ["stages"])
