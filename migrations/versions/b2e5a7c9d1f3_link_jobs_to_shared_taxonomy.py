"""link jobs to the shared industry and position taxonomy

Revision ID: b2e5a7c9d1f3
Revises: a1d4f6b8c0e2
Create Date: 2026-11-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "b2e5a7c9d1f3"
down_revision: str | None = "a1d4f6b8c0e2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "jobs",
        sa.Column("industry_group_id", sa.UUID(), nullable=True),
    )
    op.add_column(
        "jobs",
        sa.Column("job_position_id", sa.UUID(), nullable=True),
    )
    op.create_foreign_key(
        "fk_jobs_industry_group_id_cv_industry_groups",
        "jobs",
        "cv_industry_groups",
        ["industry_group_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_jobs_job_position_id_cv_job_positions",
        "jobs",
        "cv_job_positions",
        ["job_position_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_jobs_industry_group_id",
        "jobs",
        ["industry_group_id"],
        unique=False,
    )
    op.create_index(
        "ix_jobs_job_position_id",
        "jobs",
        ["job_position_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_jobs_job_position_id", table_name="jobs")
    op.drop_index("ix_jobs_industry_group_id", table_name="jobs")
    op.drop_constraint(
        "fk_jobs_job_position_id_cv_job_positions",
        "jobs",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_jobs_industry_group_id_cv_industry_groups",
        "jobs",
        type_="foreignkey",
    )
    op.drop_column("jobs", "job_position_id")
    op.drop_column("jobs", "industry_group_id")
