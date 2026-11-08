"""add company new job notification idempotency unique index

Revision ID: f7d9e1a3c5b2
Revises: f6c8e0a2b4d1
Create Date: 2026-11-06
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "f7d9e1a3c5b2"
down_revision: str | None = "f6c8e0a2b4d1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Clean up any existing duplicate COMPANY_NEW_JOB notifications safely
    # keeping the earliest (oldest) notification record.
    op.execute(
        """
        DELETE FROM notifications n1
        USING notifications n2
        WHERE n1.type = 'COMPANY_NEW_JOB'
          AND n2.type = 'COMPANY_NEW_JOB'
          AND n1.user_id = n2.user_id
          AND n1.target_type = n2.target_type
          AND n1.target_id = n2.target_id
          AND (
              n1.created_at > n2.created_at
              OR (n1.created_at = n2.created_at AND n1.id > n2.id)
          )
        """
    )

    # 2. Create partial unique index scoped strictly to COMPANY_NEW_JOB
    # to protect idempotency without breaking other multi-event types
    op.create_index(
        "uq_notifications_company_new_job",
        "notifications",
        ["user_id", "type", "target_type", "target_id"],
        unique=True,
        postgresql_where=sa.text("type = 'COMPANY_NEW_JOB'"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_notifications_company_new_job",
        table_name="notifications",
    )

