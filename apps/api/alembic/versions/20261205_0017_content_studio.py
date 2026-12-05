"""Estúdio de conteúdo: perfil de marca por conta e textos das artes nos posts (ADR-065).

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-05 21:30:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql')


revision: str = '0017'
down_revision: str | None = '0016'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'marketing_content_profiles',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('account_id', sa.Uuid(), nullable=False),
        sa.Column('brand_name', sa.String(length=120), nullable=False),
        sa.Column('handle', sa.String(length=60), nullable=False),
        sa.Column('about', sa.Text(), nullable=False),
        sa.Column('audience', sa.Text(), nullable=False),
        sa.Column('offer', sa.Text(), nullable=False),
        sa.Column('pillars', JSON, nullable=False),
        sa.Column('tone', sa.String(length=300), nullable=False),
        sa.Column('cta', sa.String(length=300), nullable=False),
        sa.Column('instructions', sa.Text(), nullable=False),
        sa.Column('color_bg', sa.String(length=7), nullable=False),
        sa.Column('color_fg', sa.String(length=7), nullable=False),
        sa.Column('color_accent', sa.String(length=7), nullable=False),
        sa.Column('channels', JSON, nullable=False),
        sa.Column('post_times', JSON, nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['account_id'], ['marketing_accounts.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('account_id'),
    )
    op.add_column('social_posts', sa.Column('studio', JSON, nullable=True))


def downgrade() -> None:
    op.drop_column('social_posts', 'studio')
    op.drop_table('marketing_content_profiles')
