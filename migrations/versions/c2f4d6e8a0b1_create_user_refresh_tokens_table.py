"""create user refresh tokens table

Revision ID: c2f4d6e8a0b1
Revises: b1e3d5f7a9c2
Create Date: 2026-11-16 18:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "c2f4d6e8a0b1"
down_revision: Union[str, None] = "b1e3d5f7a9c2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "user_refresh_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("family_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("is_revoked", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("replaced_by_token_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_user_refresh_tokens_user_id", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["replaced_by_token_id"], ["user_refresh_tokens.id"], name="fk_user_refresh_tokens_replaced_by", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_user_refresh_tokens"),
    )
    op.create_index("ix_user_refresh_tokens_expires_at", "user_refresh_tokens", ["expires_at"], unique=False)
    op.create_index("ix_user_refresh_tokens_family_id", "user_refresh_tokens", ["family_id"], unique=False)
    op.create_index("ix_user_refresh_tokens_token_hash", "user_refresh_tokens", ["token_hash"], unique=True)
    op.create_index("ix_user_refresh_tokens_user_id", "user_refresh_tokens", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_user_refresh_tokens_user_id", table_name="user_refresh_tokens")
    op.drop_index("ix_user_refresh_tokens_token_hash", table_name="user_refresh_tokens")
    op.drop_index("ix_user_refresh_tokens_family_id", table_name="user_refresh_tokens")
    op.drop_index("ix_user_refresh_tokens_expires_at", table_name="user_refresh_tokens")
    op.drop_table("user_refresh_tokens")
