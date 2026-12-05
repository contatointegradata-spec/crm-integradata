"""Remove a busca de leads e o follow-up (o dono prospecta fora e importa planilha em Empresas).

Apaga as tabelas da busca (lead_searches, lead_results, lead_place_cache) e das cadências
(followup_cadences, followup_runs, followup_messages) e tira o evento "followup.due" dos
webhooks. ADR-063. Atenção: o código anterior não roda com este banco (as tabelas somem); o
downgrade recria as tabelas vazias.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-05 16:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _strip_followup_event() -> None:
    """Destinos que assinavam "followup.due" ficam só com os outros eventos."""
    conn = op.get_bind()
    endpoints = sa.table(
        "webhook_endpoints",
        sa.column("id", sa.Uuid()),
        sa.column("events", sa.JSON()),
    )
    for row in conn.execute(sa.select(endpoints.c.id, endpoints.c.events)).all():
        events = list(row.events or [])
        if "followup.due" in events:
            kept = [e for e in events if e != "followup.due"]
            conn.execute(endpoints.update().where(endpoints.c.id == row.id).values(events=kept))


def upgrade() -> None:
    _strip_followup_event()
    op.drop_table("followup_messages")
    op.drop_table("followup_runs")
    op.drop_table("followup_cadences")
    op.drop_table("lead_results")
    op.drop_table("lead_searches")
    op.drop_table("lead_place_cache")


def downgrade() -> None:
    # Recria as tabelas vazias, como em 0007 e 0009.
    op.create_table(
        "lead_place_cache",
        sa.Column("query_key", sa.String(length=300), nullable=False),
        sa.Column(
            "places",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lead_place_cache")),
        sa.UniqueConstraint("query_key", name=op.f("uq_lead_place_cache_query_key")),
    )
    op.create_table(
        "lead_searches",
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column(
            "criteria",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("found", sa.Integer(), nullable=False),
        sa.Column("results_count", sa.Integer(), nullable=False),
        sa.Column("places_calls", sa.Integer(), nullable=False),
        sa.Column("ai_tokens", sa.Integer(), nullable=False),
        sa.Column("cost_usd", sa.Numeric(precision=10, scale=4), nullable=False),
        sa.Column("qualified", sa.Boolean(), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name=op.f("fk_lead_searches_created_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lead_searches")),
    )
    op.create_table(
        "lead_results",
        sa.Column("search_id", sa.Uuid(), nullable=False),
        sa.Column("place_id", sa.String(length=200), nullable=False),
        sa.Column("name", sa.String(length=300), nullable=False),
        sa.Column("address", sa.String(length=500), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=True),
        sa.Column("state", sa.String(length=2), nullable=True),
        sa.Column("phone", sa.String(length=20), nullable=True),
        sa.Column("is_mobile", sa.Boolean(), nullable=False),
        sa.Column("website", sa.String(length=500), nullable=True),
        sa.Column("has_own_site", sa.Boolean(), nullable=False),
        sa.Column("instagram", sa.String(length=300), nullable=True),
        sa.Column("rating", sa.Float(), nullable=True),
        sa.Column("reviews", sa.Integer(), nullable=True),
        sa.Column("maps_url", sa.String(length=500), nullable=True),
        sa.Column(
            "types",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("score", sa.Integer(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("first_message", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("existing_contact_id", sa.Uuid(), nullable=True),
        sa.Column("contact_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["contact_id"],
            ["contacts.id"],
            name=op.f("fk_lead_results_contact_id_contacts"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["existing_contact_id"],
            ["contacts.id"],
            name=op.f("fk_lead_results_existing_contact_id_contacts"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["search_id"],
            ["lead_searches.id"],
            name=op.f("fk_lead_results_search_id_lead_searches"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lead_results")),
    )
    op.create_index(op.f("ix_lead_results_place_id"), "lead_results", ["place_id"], unique=False)
    op.create_index(op.f("ix_lead_results_search_id"), "lead_results", ["search_id"], unique=False)
    op.create_index(op.f("ix_lead_results_status"), "lead_results", ["status"], unique=False)
    op.create_table(
        "followup_cadences",
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("trigger", sa.String(length=30), nullable=False),
        sa.Column("trigger_stage_id", sa.Uuid(), nullable=True),
        sa.Column("remarketing_days", sa.Integer(), nullable=True),
        sa.Column(
            "steps",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("business_hours", sa.Boolean(), nullable=False),
        sa.Column("start_hour", sa.Integer(), nullable=False),
        sa.Column("end_hour", sa.Integer(), nullable=False),
        sa.Column(
            "weekdays",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["trigger_stage_id"],
            ["pipeline_stages.id"],
            name=op.f("fk_followup_cadences_trigger_stage_id_pipeline_stages"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_followup_cadences")),
    )
    op.create_index(
        op.f("ix_followup_cadences_trigger"), "followup_cadences", ["trigger"], unique=False
    )
    op.create_table(
        "followup_runs",
        sa.Column("cadence_id", sa.Uuid(), nullable=False),
        sa.Column("contact_id", sa.Uuid(), nullable=False),
        sa.Column("opportunity_id", sa.Uuid(), nullable=True),
        sa.Column("step_index", sa.Integer(), nullable=False),
        sa.Column("next_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("stop_reason", sa.String(length=100), nullable=True),
        sa.Column("dispatched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("last_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["cadence_id"],
            ["followup_cadences.id"],
            name=op.f("fk_followup_runs_cadence_id_followup_cadences"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["contact_id"],
            ["contacts.id"],
            name=op.f("fk_followup_runs_contact_id_contacts"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["opportunity_id"],
            ["opportunities.id"],
            name=op.f("fk_followup_runs_opportunity_id_opportunities"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_followup_runs")),
    )
    op.create_index(
        op.f("ix_followup_runs_cadence_id"), "followup_runs", ["cadence_id"], unique=False
    )
    op.create_index(
        op.f("ix_followup_runs_contact_id"), "followup_runs", ["contact_id"], unique=False
    )
    op.create_index(op.f("ix_followup_runs_next_at"), "followup_runs", ["next_at"], unique=False)
    op.create_index(op.f("ix_followup_runs_status"), "followup_runs", ["status"], unique=False)
    op.create_table(
        "followup_messages",
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("step_index", sa.Integer(), nullable=False),
        sa.Column("objective", sa.Text(), nullable=True),
        sa.Column("text", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["followup_runs.id"],
            name=op.f("fk_followup_messages_run_id_followup_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_followup_messages")),
    )
    op.create_index(
        op.f("ix_followup_messages_run_id"), "followup_messages", ["run_id"], unique=False
    )
