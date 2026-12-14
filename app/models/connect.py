import enum
import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class ConnectSourceType(str, enum.Enum):
    TALENT_OUTREACH = "TALENT_OUTREACH"
    APPLICATION = "APPLICATION"


class ConnectConversationStatus(str, enum.Enum):
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    DECLINED = "DECLINED"
    CLOSED = "CLOSED"


class ConnectConversation(Base):
    """Recruiter–Candidate conversation created via talent outreach or job application."""

    __tablename__ = "connect_conversations"
    __table_args__ = (
        CheckConstraint("recruiter_id <> candidate_id", name="ck_connect_distinct_participants"),
        Index(
            "uq_connect_outreach_pair",
            "recruiter_id",
            "candidate_id",
            unique=True,
            postgresql_where=text("source_type = 'TALENT_OUTREACH'"),
        ),
        Index(
            "ix_connect_conversations_recruiter_last",
            "recruiter_id",
            "last_message_at",
            "updated_at",
        ),
        Index(
            "ix_connect_conversations_candidate_last",
            "candidate_id",
            "last_message_at",
            "updated_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    source_type: Mapped[ConnectSourceType] = mapped_column(
        Enum(ConnectSourceType, name="connectsourcetype"),
        nullable=False,
    )
    status: Mapped[ConnectConversationStatus] = mapped_column(
        Enum(ConnectConversationStatus, name="connectconversationstatus"),
        nullable=False,
        default=ConnectConversationStatus.PENDING,
    )
    recruiter_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    candidate_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    application_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("job_applications.id", ondelete="SET NULL"),
        nullable=True,
        unique=True,
    )
    job_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("jobs.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    cv_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cvs.id", ondelete="SET NULL"),
        nullable=True,
    )
    last_message_preview: Mapped[Optional[str]] = mapped_column(String(280), nullable=True)
    last_message_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_message_sender_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    responded_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )

    recruiter: Mapped["User"] = relationship(foreign_keys=[recruiter_id])
    candidate: Mapped["User"] = relationship(foreign_keys=[candidate_id])
    application: Mapped[Optional["JobApplication"]] = relationship()
    job: Mapped[Optional["Job"]] = relationship()
    cv: Mapped[Optional["CV"]] = relationship()
    messages: Mapped[list["ConnectMessage"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ConnectMessage.created_at.asc()",
    )


class ConnectMessage(Base):
    """Individual message inside a GJob Connect conversation."""

    __tablename__ = "connect_messages"
    __table_args__ = (
        CheckConstraint(
            "char_length(btrim(content)) > 0 OR attachment_storage_key IS NOT NULL",
            name="ck_connect_messages_content_or_attachment",
        ),
        Index("ix_connect_messages_conv_created", "conversation_id", "created_at", "id"),
        Index(
            "ix_connect_messages_unread",
            "conversation_id",
            "sender_id",
            postgresql_where=text("read_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("connect_conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sender_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    attachment_storage_key: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    attachment_filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    attachment_mime_type: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    attachment_size: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    read_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )

    conversation: Mapped["ConnectConversation"] = relationship(back_populates="messages")
    sender: Mapped["User"] = relationship()
