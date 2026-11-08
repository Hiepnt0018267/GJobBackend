"""add lifecycle metadata to the shared job taxonomy

Revision ID: a1d4f6b8c0e2
Revises: f9c3e5a7b2d4
Create Date: 2026-11-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "a1d4f6b8c0e2"
down_revision: str | None = "f9c3e5a7b2d4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for table_name in ("cv_industry_groups", "cv_job_positions"):
        op.add_column(
            table_name,
            sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        )
        op.add_column(
            table_name,
            sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        )


def downgrade() -> None:
    for table_name in ("cv_job_positions", "cv_industry_groups"):
        op.drop_column(table_name, "sort_order")
        op.drop_column(table_name, "is_active")
