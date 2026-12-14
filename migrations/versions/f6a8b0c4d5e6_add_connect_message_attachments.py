"""add connect message attachment columns

Revision ID: f6a8b0c4d5e6
Revises: e5f7a9b2c3d4
Create Date: 2026-12-13 16:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f6a8b0c4d5e6"
down_revision: Union[str, Sequence[str], None] = "e5f7a9b2c3d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "connect_messages",
        sa.Column("attachment_storage_key", sa.String(length=500), nullable=True),
    )
    op.add_column(
        "connect_messages",
        sa.Column("attachment_filename", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "connect_messages",
        sa.Column("attachment_mime_type", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "connect_messages",
        sa.Column("attachment_size", sa.Integer(), nullable=True),
    )
    op.drop_constraint("ck_connect_messages_not_blank", "connect_messages", type_="check")
    op.create_check_constraint(
        "ck_connect_messages_content_or_attachment",
        "connect_messages",
        "char_length(btrim(content)) > 0 OR attachment_storage_key IS NOT NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_connect_messages_content_or_attachment", "connect_messages", type_="check"
    )
    op.create_check_constraint(
        "ck_connect_messages_not_blank",
        "connect_messages",
        "char_length(btrim(content)) > 0",
    )
    op.drop_column("connect_messages", "attachment_size")
    op.drop_column("connect_messages", "attachment_mime_type")
    op.drop_column("connect_messages", "attachment_filename")
    op.drop_column("connect_messages", "attachment_storage_key")
