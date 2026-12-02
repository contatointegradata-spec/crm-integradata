"""Etapa "Qualificado" no pipeline "Prospecção (outbound)" (funil do WhatsApp no CRM).

Migração de dados: insere a etapa entre "Primeiro contato" e "Reunião agendada", se o pipeline
existir e ainda não tiver a etapa. O downgrade move as oportunidades dela de volta para
"Primeiro contato" e remove a etapa. Compatível com a versão anterior do código.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-02
"""
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision: str = '0008'
down_revision: str | None = '0007'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PIPELINE = "Prospecção (outbound)"


def _ids(bind: sa.Connection) -> tuple[object, dict[str, tuple[object, int]]] | None:
    pipeline_id = bind.execute(
        sa.text("SELECT id FROM pipelines WHERE name = :n"), {"n": PIPELINE}
    ).scalar()
    if pipeline_id is None:
        return None
    rows = bind.execute(
        sa.text("SELECT id, name, position FROM pipeline_stages WHERE pipeline_id = :p"),
        {"p": pipeline_id},
    ).all()
    return pipeline_id, {name: (sid, pos) for sid, name, pos in rows}


def upgrade() -> None:
    bind = op.get_bind()
    found = _ids(bind)
    if found is None:
        return  # pipeline ainda não criado: o padrão novo já inclui a etapa
    pipeline_id, stages = found
    if "Qualificado" in stages or "Primeiro contato" not in stages:
        return
    position = stages["Primeiro contato"][1] + 1
    bind.execute(
        sa.text(
            "UPDATE pipeline_stages SET position = position + 1 "
            "WHERE pipeline_id = :p AND position >= :pos"
        ),
        {"p": pipeline_id, "pos": position},
    )
    now = datetime.now(UTC)
    bind.execute(
        sa.text(
            "INSERT INTO pipeline_stages "
            "(id, pipeline_id, name, color, probability, kind, position, created_at, updated_at) "
            "VALUES (:id, :p, 'Qualificado', 'info', 30, 'open', :pos, :now, :now)"
        ),
        {"id": uuid.uuid4(), "p": pipeline_id, "pos": position, "now": now},
    )


def downgrade() -> None:
    bind = op.get_bind()
    found = _ids(bind)
    if found is None:
        return
    pipeline_id, stages = found
    if "Qualificado" not in stages:
        return
    qualified_id, position = stages["Qualificado"]
    if "Primeiro contato" in stages:
        bind.execute(
            sa.text("UPDATE opportunities SET stage_id = :to WHERE stage_id = :from_"),
            {"to": stages["Primeiro contato"][0], "from_": qualified_id},
        )
    bind.execute(
        sa.text("DELETE FROM pipeline_stages WHERE id = :id"), {"id": qualified_id}
    )
    bind.execute(
        sa.text(
            "UPDATE pipeline_stages SET position = position - 1 "
            "WHERE pipeline_id = :p AND position > :pos"
        ),
        {"p": pipeline_id, "pos": position},
    )
