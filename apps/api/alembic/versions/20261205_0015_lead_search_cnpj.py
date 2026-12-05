"""Busca de leads pela base de CNPJ (Receita): origem da busca e campos da empresa.

Só adiciona colunas opcionais (ou com padrão), então a versão anterior do código continua
funcionando com o banco migrado (rollback do deploy volta só o código).

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-05 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "lead_searches",
        sa.Column("source", sa.String(length=10), server_default="places", nullable=False),
    )
    with op.batch_alter_table("lead_results") as batch:
        batch.add_column(sa.Column("cnpj", sa.String(length=14), nullable=True))
        batch.add_column(sa.Column("legal_name", sa.String(length=300), nullable=True))
        batch.add_column(sa.Column("email", sa.String(length=320), nullable=True))
        batch.add_column(sa.Column("phone2", sa.String(length=20), nullable=True))
        batch.add_column(sa.Column("cnae", sa.String(length=7), nullable=True))
        batch.add_column(sa.Column("cnae_label", sa.String(length=300), nullable=True))
        batch.add_column(sa.Column("size", sa.String(length=10), nullable=True))
        batch.add_column(sa.Column("opened_on", sa.Date(), nullable=True))
        batch.add_column(sa.Column("rank", sa.Integer(), nullable=True))
        batch.add_column(sa.Column(
                "signals",
                sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
                nullable=True,
            ))
        batch.add_column(sa.Column("existing_company_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("company_id", sa.Uuid(), nullable=True))
        batch.create_foreign_key(
            "fk_lead_results_existing_company_id_companies",
            "companies",
            ["existing_company_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_foreign_key(
            "fk_lead_results_company_id_companies",
            "companies",
            ["company_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_index("ix_lead_results_cnpj", ["cnpj"])


def downgrade() -> None:
    with op.batch_alter_table("lead_results") as batch:
        batch.drop_index("ix_lead_results_cnpj")
        batch.drop_constraint("fk_lead_results_company_id_companies", type_="foreignkey")
        batch.drop_constraint("fk_lead_results_existing_company_id_companies", type_="foreignkey")
        for col in (
            "company_id",
            "existing_company_id",
            "signals",
            "rank",
            "opened_on",
            "size",
            "cnae_label",
            "cnae",
            "phone2",
            "email",
            "legal_name",
            "cnpj",
        ):
            batch.drop_column(col)
    op.drop_column("lead_searches", "source")
