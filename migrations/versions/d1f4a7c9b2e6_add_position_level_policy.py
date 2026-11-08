"""add position level policy to job positions

Revision ID: d1f4a7c9b2e6
Revises: c3f6a8d0e2b4
Create Date: 2026-11-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "d1f4a7c9b2e6"
down_revision: str | None = "c3f6a8d0e2b4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    joblevel_enum = postgresql.ENUM(name="joblevel", create_type=False)

    op.add_column(
        "cv_job_positions",
        sa.Column("default_level", joblevel_enum, nullable=True),
    )

    op.create_table(
        "cv_job_position_allowed_levels",
        sa.Column(
            "job_position_id",
            sa.UUID(),
            sa.ForeignKey("cv_job_positions.id", ondelete="CASCADE"),
            primary_key=True,
            nullable=False,
        ),
        sa.Column(
            "level",
            joblevel_enum,
            primary_key=True,
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_table("cv_job_position_allowed_levels")
    op.drop_column("cv_job_positions", "default_level")

