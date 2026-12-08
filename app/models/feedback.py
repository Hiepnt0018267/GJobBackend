import uuid
from datetime import datetime, timezone
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class FeedbackTopic(StrEnum):
    CV_TOOL = "CV_TOOL"
    AI_MATCHING = "AI_MATCHING"
    JOB_SEARCH = "JOB_SEARCH"
    JOB_NOTIFICATION = "JOB_NOTIFICATION"
    JOB_POSTING = "JOB_POSTING"
    CANDIDATE_MANAGEMENT = "CANDIDATE_MANAGEMENT"
    SUBSCRIPTION_PAYMENT = "SUBSCRIPTION_PAYMENT"
    WEBSITE_UI_UX = "WEBSITE_UI_UX"
    OTHER = "OTHER"


FEEDBACK_TOPIC_LABELS: dict[str, str] = {
    FeedbackTopic.CV_TOOL.value: "Công cụ tạo CV",
    FeedbackTopic.AI_MATCHING.value: "Tính năng AI Matching",
    FeedbackTopic.JOB_SEARCH.value: "Tìm kiếm và lọc việc làm",
    FeedbackTopic.JOB_NOTIFICATION.value: "Thông báo việc làm",
    FeedbackTopic.JOB_POSTING.value: "Đăng & quản lý tin tuyển dụng",
    FeedbackTopic.CANDIDATE_MANAGEMENT.value: "Quản lý & sàng lọc ứng viên",
    FeedbackTopic.SUBSCRIPTION_PAYMENT.value: "Gói dịch vụ & thanh toán",
    FeedbackTopic.WEBSITE_UI_UX.value: "Giao diện / Trải nghiệm web",
    FeedbackTopic.OTHER.value: "Khác",
}


class FeedbackStatus(StrEnum):
    NEW = "NEW"
    IN_REVIEW = "IN_REVIEW"
    RESOLVED = "RESOLVED"


class UserFeedback(Base):
    __tablename__ = "user_feedbacks"
    __table_args__ = (
        CheckConstraint(
            "rating >= 1 AND rating <= 5",
            name="ck_user_feedbacks_rating_range",
        ),
        CheckConstraint(
            "char_length(btrim(content)) > 0 AND char_length(content) <= 1000",
            name="ck_user_feedbacks_content_length",
        ),
        Index("ix_user_feedbacks_status_created_at", "status", "created_at"),
        Index("ix_user_feedbacks_topic", "topic"),
        Index("ix_user_feedbacks_user_id", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    topic: Mapped[FeedbackTopic] = mapped_column(String(50), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[FeedbackStatus] = mapped_column(
        String(20), nullable=False, default=FeedbackStatus.NEW
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    user = relationship("User", foreign_keys=[user_id], lazy="joined")

