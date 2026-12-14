"""create connect conversations and messages tables

Revision ID: e5f7a9b2c3d4
Revises: d4e6f8a1b2c3
Create Date: 2026-12-13 11:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "e5f7a9b2c3d4"
down_revision: Union[str, None] = "d4e6f8a1b2c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    connect_source_enum = postgresql.ENUM(
        "TALENT_OUTREACH",
        "APPLICATION",
        name="connectsourcetype",
    )
    connect_status_enum = postgresql.ENUM(
        "PENDING",
        "ACCEPTED",
        "DECLINED",
        "CLOSED",
        name="connectconversationstatus",
    )

    op.create_table(
        "connect_conversations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("source_type", connect_source_enum, nullable=False),
        sa.Column("status", connect_status_enum, nullable=False),
        sa.Column("recruiter_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("candidate_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("application_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("job_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("cv_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("last_message_preview", sa.String(length=280), nullable=True),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_message_sender_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("recruiter_id <> candidate_id", name="ck_connect_distinct_participants"),
        sa.ForeignKeyConstraint(["recruiter_id"], ["users.id"], name="fk_connect_conv_recruiter_id", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["candidate_id"], ["users.id"], name="fk_connect_conv_candidate_id", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["application_id"], ["job_applications.id"], name="fk_connect_conv_application_id", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], name="fk_connect_conv_job_id", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["cv_id"], ["cvs.id"], name="fk_connect_conv_cv_id", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["last_message_sender_id"], ["users.id"], name="fk_connect_conv_last_sender_id", ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_connect_conversations"),
        sa.UniqueConstraint("application_id", name="uq_connect_conversations_application_id"),
    )
    op.create_index("ix_connect_conversations_recruiter_id", "connect_conversations", ["recruiter_id"], unique=False)
    op.create_index("ix_connect_conversations_candidate_id", "connect_conversations", ["candidate_id"], unique=False)
    op.create_index("ix_connect_conversations_job_id", "connect_conversations", ["job_id"], unique=False)
    op.create_index(
        "uq_connect_outreach_pair",
        "connect_conversations",
        ["recruiter_id", "candidate_id"],
        unique=True,
        postgresql_where=sa.text("source_type = 'TALENT_OUTREACH'"),
    )
    op.create_index(
        "ix_connect_conversations_recruiter_last",
        "connect_conversations",
        ["recruiter_id", "last_message_at", "updated_at"],
        unique=False,
    )
    op.create_index(
        "ix_connect_conversations_candidate_last",
        "connect_conversations",
        ["candidate_id", "last_message_at", "updated_at"],
        unique=False,
    )

    op.create_table(
        "connect_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("sender_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("char_length(btrim(content)) > 0", name="ck_connect_messages_not_blank"),
        sa.ForeignKeyConstraint(["conversation_id"], ["connect_conversations.id"], name="fk_connect_msg_conv_id", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["sender_id"], ["users.id"], name="fk_connect_msg_sender_id", ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_connect_messages"),
    )
    op.create_index("ix_connect_messages_conversation_id", "connect_messages", ["conversation_id"], unique=False)
    op.create_index("ix_connect_messages_sender_id", "connect_messages", ["sender_id"], unique=False)
    op.create_index("ix_connect_messages_conv_created", "connect_messages", ["conversation_id", "created_at", "id"], unique=False)
    op.create_index(
        "ix_connect_messages_unread",
        "connect_messages",
        ["conversation_id", "sender_id"],
        unique=False,
        postgresql_where=sa.text("read_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_connect_messages_unread", table_name="connect_messages")
    op.drop_index("ix_connect_messages_conv_created", table_name="connect_messages")
    op.drop_index("ix_connect_messages_sender_id", table_name="connect_messages")
    op.drop_index("ix_connect_messages_conversation_id", table_name="connect_messages")
    op.drop_table("connect_messages")

    op.drop_index("ix_connect_conversations_candidate_last", table_name="connect_conversations")
    op.drop_index("ix_connect_conversations_recruiter_last", table_name="connect_conversations")
    op.drop_index("uq_connect_outreach_pair", table_name="connect_conversations")
    op.drop_index("ix_connect_conversations_job_id", table_name="connect_conversations")
    op.drop_index("ix_connect_conversations_candidate_id", table_name="connect_conversations")
    op.drop_index("ix_connect_conversations_recruiter_id", table_name="connect_conversations")
    op.drop_table("connect_conversations")

    sa.Enum(name="connectconversationstatus").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="connectsourcetype").drop(op.get_bind(), checkfirst=True)
