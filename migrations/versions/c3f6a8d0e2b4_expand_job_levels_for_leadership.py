"""expand job levels for director and executive roles

Revision ID: c3f6a8d0e2b4
Revises: b2e5a7c9d1f3
Create Date: 2026-11-01
"""

from collections.abc import Sequence

from alembic import op


revision: str = "c3f6a8d0e2b4"
down_revision: str | None = "b2e5a7c9d1f3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "ALTER TYPE joblevel ADD VALUE IF NOT EXISTS 'DIRECTOR' AFTER 'MANAGER'"
    )
    op.execute(
        "ALTER TYPE joblevel ADD VALUE IF NOT EXISTS 'EXECUTIVE' AFTER 'DIRECTOR'"
    )


def downgrade() -> None:
    bind = op.get_bind()
    in_use = bind.exec_driver_sql(
        "SELECT count(*) FROM jobs WHERE level::text IN ('DIRECTOR', 'EXECUTIVE')"
    ).scalar_one()
    if in_use:
        raise RuntimeError(
            "Cannot remove DIRECTOR/EXECUTIVE while jobs still use those levels."
        )

    op.execute("ALTER TYPE joblevel RENAME TO joblevel_with_leadership")
    op.execute(
        "CREATE TYPE joblevel AS ENUM "
        "('INTERN', 'JUNIOR', 'STAFF', 'SENIOR', 'LEAD', 'MANAGER')"
    )
    op.execute(
        "ALTER TABLE jobs ALTER COLUMN level TYPE joblevel "
        "USING level::text::joblevel"
    )
    op.execute("DROP TYPE joblevel_with_leadership")
