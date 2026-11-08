"""create user feedbacks table

Revision ID: b1e3d5f7a9c2
Revises: f7d9e1a3c5b2
Create Date: 2026-11-06 20:25:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "b1e3d5f7a9c2"
down_revision: Union[str, None] = "f7d9e1a3c5b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "user_feedbacks",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("topic", sa.String(length=50), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="NEW", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("rating >= 1 AND rating <= 5", name="ck_user_feedbacks_rating_range"),
        sa.CheckConstraint("char_length(btrim(content)) > 0 AND char_length(content) <= 1000", name="ck_user_feedbacks_content_length"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_user_feedbacks_user_id", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_user_feedbacks"),
    )
    op.create_index("ix_user_feedbacks_status_created_at", "user_feedbacks", ["status", "created_at"], unique=False)
    op.create_index("ix_user_feedbacks_topic", "user_feedbacks", ["topic"], unique=False)
    op.create_index("ix_user_feedbacks_user_id", "user_feedbacks", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_user_feedbacks_user_id", table_name="user_feedbacks")
    op.drop_index("ix_user_feedbacks_topic", table_name="user_feedbacks")
    op.drop_index("ix_user_feedbacks_status_created_at", table_name="user_feedbacks")
    op.drop_table("user_feedbacks")

