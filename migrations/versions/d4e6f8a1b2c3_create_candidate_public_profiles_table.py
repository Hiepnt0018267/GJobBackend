"""create candidate public profiles table

Revision ID: d4e6f8a1b2c3
Revises: c2f4d6e8a0b1
Create Date: 2026-12-09 04:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "d4e6f8a1b2c3"
down_revision: Union[str, None] = "c2f4d6e8a0b1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


job_level_enum = postgresql.ENUM(
    "INTERN",
    "JUNIOR",
    "STAFF",
    "SENIOR",
    "LEAD",
    "MANAGER",
    "DIRECTOR",
    "EXECUTIVE",
    name="joblevel",
    create_type=False,
)

work_mode_enum = postgresql.ENUM(
    "ONSITE",
    "HYBRID",
    "REMOTE",
    name="workmode",
    create_type=False,
)


def upgrade() -> None:
    op.create_table(
        "candidate_public_profiles",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("is_public", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("headline", sa.String(length=160), nullable=True),
        sa.Column("industry_group_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("job_level", job_level_enum, nullable=True),
        sa.Column("experience_years", sa.Integer(), nullable=True),
        sa.Column("desired_location", sa.String(length=160), nullable=True),
        sa.Column("work_mode", work_mode_enum, nullable=True),
        sa.Column(
            "skills",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("public_cv_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "experience_years IS NULL OR (experience_years >= 0 AND experience_years <= 50)",
            name="ck_candidate_public_profiles_experience_years",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_candidate_public_profiles_user_id",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["industry_group_id"],
            ["cv_industry_groups.id"],
            name="fk_candidate_public_profiles_industry_group_id",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["public_cv_id"],
            ["cvs.id"],
            name="fk_candidate_public_profiles_public_cv_id",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("user_id", name="pk_candidate_public_profiles"),
    )
    op.create_index(
        "ix_candidate_public_profiles_public_updated",
        "candidate_public_profiles",
        ["is_public", "updated_at"],
        unique=False,
        postgresql_where=sa.text("is_public"),
    )
    op.create_index(
        "ix_candidate_public_profiles_industry_group_id",
        "candidate_public_profiles",
        ["industry_group_id"],
        unique=False,
    )
    op.create_index(
        "ix_candidate_public_profiles_public_cv_id",
        "candidate_public_profiles",
        ["public_cv_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_candidate_public_profiles_public_cv_id", table_name="candidate_public_profiles")
    op.drop_index("ix_candidate_public_profiles_industry_group_id", table_name="candidate_public_profiles")
    op.drop_index("ix_candidate_public_profiles_public_updated", table_name="candidate_public_profiles")
    op.drop_table("candidate_public_profiles")
