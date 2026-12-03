"""Contas de marketing: Integradata (casa) + clientes de tráfego.

Cria `marketing_accounts`, a conta "Integradata" (casa) e liga a ela a conexão, as
publicações, a mídia e os leads que já existiam. As colunas `account_id` ficam anuláveis para
a versão anterior do código continuar gravando durante um rollback.

Revision ID: 0013
Revises: 0012
"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCOPED = ("meta_connections", "social_posts", "media_assets", "meta_lead_events")


def upgrade() -> None:
    op.create_table(
        "marketing_accounts",
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("is_house", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=True),
        sa.Column("report_token", sa.String(length=64), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name=op.f("fk_marketing_accounts_company_id_companies"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_marketing_accounts")),
        sa.UniqueConstraint("company_id", name=op.f("uq_marketing_accounts_company_id")),
        sa.UniqueConstraint("report_token", name=op.f("uq_marketing_accounts_report_token")),
    )
    for table in SCOPED:
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("account_id", sa.Uuid(), nullable=True))
            batch.create_foreign_key(
                op.f(f"fk_{table}_account_id_marketing_accounts"),
                "marketing_accounts",
                ["account_id"],
                ["id"],
                ondelete="CASCADE",
            )
            if table == "meta_connections":
                batch.create_unique_constraint(op.f(f"uq_{table}_account_id"), ["account_id"])
            else:
                batch.create_index(op.f(f"ix_{table}_account_id"), ["account_id"])
    with op.batch_alter_table("meta_lead_events") as batch:
        batch.add_column(
            sa.Column(
                "data",
                sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
                nullable=True,
            )
        )

    # Conta da casa e dados que já existiam.
    house = uuid.uuid4()
    accounts = sa.table(
        "marketing_accounts",
        sa.column("id", sa.Uuid()),
        sa.column("name", sa.String()),
        sa.column("is_house", sa.Boolean()),
    )
    op.bulk_insert(accounts, [{"id": house, "name": "Integradata", "is_house": True}])
    for table in SCOPED:
        t = sa.table(table, sa.column("account_id", sa.Uuid()))
        op.execute(t.update().values(account_id=house))


def downgrade() -> None:
    with op.batch_alter_table("meta_lead_events") as batch:
        batch.drop_column("data")
    for table in SCOPED:
        with op.batch_alter_table(table) as batch:
            if table == "meta_connections":
                batch.drop_constraint(op.f(f"uq_{table}_account_id"), type_="unique")
            else:
                batch.drop_index(op.f(f"ix_{table}_account_id"))
            batch.drop_constraint(
                op.f(f"fk_{table}_account_id_marketing_accounts"), type_="foreignkey"
            )
            batch.drop_column("account_id")
    op.drop_table("marketing_accounts")
