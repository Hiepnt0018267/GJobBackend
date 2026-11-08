"""backfill canonical job level from legacy experience_level

Revision ID: e5f7a9c1b3d5
Revises: d1f4a7c9b2e6
Create Date: 2026-11-02
"""

from collections.abc import Sequence

from alembic import op


revision: str = "e5f7a9c1b3d5"
down_revision: str | None = "d1f4a7c9b2e6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()

    # 1. Log pre-migration statistics
    total_scanned = bind.exec_driver_sql(
        "SELECT count(*) FROM jobs"
    ).scalar_one()

    already_had_level = bind.exec_driver_sql(
        "SELECT count(*) FROM jobs WHERE level IS NOT NULL"
    ).scalar_one()

    needs_review_count = bind.exec_driver_sql(
        "SELECT count(*) FROM jobs WHERE level IS NULL AND experience_level IN ('ENTRY'::experiencelevel, 'MID'::experiencelevel)"
    ).scalar_one()

    # 2. Idempotent deterministic updates strictly following Product Owner approved policy:
    # SENIOR -> SENIOR, LEAD -> LEAD, MANAGER -> MANAGER (only when level IS NULL)
    result_senior = bind.exec_driver_sql(
        "UPDATE jobs SET level = 'SENIOR'::joblevel WHERE level IS NULL AND experience_level = 'SENIOR'::experiencelevel"
    )
    result_lead = bind.exec_driver_sql(
        "UPDATE jobs SET level = 'LEAD'::joblevel WHERE level IS NULL AND experience_level = 'LEAD'::experiencelevel"
    )
    result_manager = bind.exec_driver_sql(
        "UPDATE jobs SET level = 'MANAGER'::joblevel WHERE level IS NULL AND experience_level = 'MANAGER'::experiencelevel"
    )

    total_backfilled = (
        (result_senior.rowcount or 0)
        + (result_lead.rowcount or 0)
        + (result_manager.rowcount or 0)
    )

    print(
        f"[MIGRATION e5f7a9c1b3d5] Scanned {total_scanned} jobs: "
        f"{already_had_level} already had level, {total_backfilled} backfilled, "
        f"{needs_review_count} flagged as NEEDS_REVIEW (ENTRY/MID kept as NULL)."
    )


def downgrade() -> None:
    # Safe downgrade: Non-destructive to protect jobs created directly with standard level
    print(
        "[MIGRATION e5f7a9c1b3d5 DOWNGRADE] Downgrade completed safely without destructive column data nullification."
    )

