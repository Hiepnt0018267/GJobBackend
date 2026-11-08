"""create candidate company follows

Revision ID: f6c8e0a2b4d1
Revises: e5f7a9c1b3d5
Create Date: 2026-11-04
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "f6c8e0a2b4d1"
down_revision: str | None = "e5f7a9c1b3d5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "candidate_company_follows",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("candidate_id", sa.UUID(), nullable=False),
        sa.Column("recruiter_profile_id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["candidate_id"],
            ["users.id"],
            name="fk_candidate_company_follows_candidate",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["recruiter_profile_id"],
            ["recruiter_profiles.id"],
            name="fk_candidate_company_follows_profile",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "candidate_id",
            "recruiter_profile_id",
            name="uq_candidate_company_follows_candidate_profile",
        ),
    )
    op.create_index(
        "ix_candidate_company_follows_candidate_created_at",
        "candidate_company_follows",
        ["candidate_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_candidate_company_follows_recruiter_profile_id",
        "candidate_company_follows",
        ["recruiter_profile_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_candidate_company_follows_recruiter_profile_id",
        table_name="candidate_company_follows",
    )
    op.drop_index(
        "ix_candidate_company_follows_candidate_created_at",
        table_name="candidate_company_follows",
    )
    op.drop_table("candidate_company_follows")
