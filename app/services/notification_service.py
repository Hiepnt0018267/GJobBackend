import math
from typing import Literal
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import exists, select
from sqlalchemy.orm import Session, joinedload

from app.models.feedback import FEEDBACK_TOPIC_LABELS, FeedbackStatus, UserFeedback
from app.models.notification import Notification, NotificationTargetType, NotificationType
from app.models.user import User, UserRole
from app.repositories.notification_repository import NotificationRepository
from app.repositories.user_repository import UserRepository
from app.schemas.notification import (
    NotificationCreate,
    NotificationListResponse,
    NotificationMarkAllReadResponse,
    NotificationResponse,
    NotificationUnreadCountResponse,
)


class NotificationService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repository = NotificationRepository(db)
        self.user_repository = UserRepository(db)

    @staticmethod
    def _response(notification: Notification) -> NotificationResponse:
        return NotificationResponse(
            id=notification.id,
            type=notification.type,
            title=notification.title,
            message=notification.message,
            read_at=notification.read_at,
            is_read=notification.read_at is not None,
            target_type=notification.target_type,
            target_id=notification.target_id,
            created_at=notification.created_at,
        )

    def create_notification(
        self,
        recipient_user_id: uuid.UUID,
        notification_type: NotificationType,
        title: str,
        message: str,
        target_type: NotificationTargetType | None = None,
        target_id: uuid.UUID | None = None,
    ) -> Notification:
        data = NotificationCreate(
            recipient_user_id=recipient_user_id,
            type=notification_type,
            title=title,
            message=message,
            target_type=target_type,
            target_id=target_id,
        )
        if self.user_repository.get_by_id(data.recipient_user_id) is None:
            raise ValueError("notification recipient does not exist")
        return self.repository.create(
            Notification(
                user_id=data.recipient_user_id,
                type=data.type,
                title=data.title,
                message=data.message,
                target_type=data.target_type,
                target_id=data.target_id,
            )
        )

    def create_notifications_for_existing_recipients(
        self,
        recipient_user_ids: list[uuid.UUID],
        notification_type: NotificationType,
        title: str,
        message: str,
        target_type: NotificationTargetType | None = None,
        target_id: uuid.UUID | None = None,
    ) -> int:
        """Create a caller-owned atomic broadcast for pre-verified recipients."""
        unique_recipient_ids = list(dict.fromkeys(recipient_user_ids))
        for recipient_user_id in unique_recipient_ids:
            data = NotificationCreate(
                recipient_user_id=recipient_user_id,
                type=notification_type,
                title=title,
                message=message,
                target_type=target_type,
                target_id=target_id,
            )
            self.repository.create(
                Notification(
                    user_id=data.recipient_user_id,
                    type=data.type,
                    title=data.title,
                    message=data.message,
                    target_type=data.target_type,
                    target_id=data.target_id,
                )
            )
        return len(unique_recipient_ids)

    def bulk_create_company_new_job_notifications(
        self,
        recipient_user_ids: list[uuid.UUID],
        title: str,
        message: str,
        job_id: uuid.UUID,
    ) -> int:
        return self.repository.bulk_insert_company_new_job_notifications(
            recipient_user_ids=recipient_user_ids,
            title=title,
            message=message,
            job_id=job_id,
        )

    def _sync_admin_feedback_notifications(self, admin_user: User) -> None:
        """Ensure legacy or unsynced UserFeedbacks have Notification records for this admin."""
        if admin_user.role != UserRole.ADMIN:
            return

        try:
            has_notification = exists(
                select(Notification.id).where(
                    Notification.user_id == admin_user.id,
                    Notification.target_type == NotificationTargetType.FEEDBACK,
                    Notification.target_id == UserFeedback.id,
                )
            )
            missing_feedbacks = list(
                self.db.scalars(
                    select(UserFeedback)
                    .options(joinedload(UserFeedback.user))
                    .where(~has_notification)
                    .order_by(UserFeedback.created_at.asc())
                    .limit(50)
                )
            )
            if not missing_feedbacks:
                return

            new_notifications = []
            for fb in missing_feedbacks:
                topic_str = fb.topic.value if hasattr(fb.topic, "value") else str(fb.topic)
                topic_label = FEEDBACK_TOPIC_LABELS.get(topic_str, topic_str)
                title = f"Góp ý sản phẩm: {topic_label}"
                fb_role = (
                    fb.user.role.value
                    if fb.user and hasattr(fb.user.role, "value")
                    else (str(fb.user.role) if fb.user and fb.user.role else None)
                )
                role_prefix = (
                    "[Nhà tuyển dụng] "
                    if fb_role == "RECRUITER"
                    else "[Ứng viên] "
                    if fb_role == "CANDIDATE"
                    else ""
                )
                sender_label = fb.user.full_name if fb.user and fb.user.full_name else "Khách vãng lai"
                message = f"{role_prefix}{sender_label} ({fb.rating}⭐): {fb.content[:500]}"
                read_at = fb.updated_at if fb.status != FeedbackStatus.NEW else None
                new_notifications.append(
                    Notification(
                        id=uuid.uuid4(),
                        user_id=admin_user.id,
                        type=NotificationType.FEEDBACK_RECEIVED,
                        title=title[:200],
                        message=message[:2000],
                        target_type=NotificationTargetType.FEEDBACK,
                        target_id=fb.id,
                        read_at=read_at,
                        created_at=fb.created_at,
                    )
                )

            if new_notifications:
                self.db.add_all(new_notifications)
                self.db.commit()
        except Exception:
            self.db.rollback()

    def list_notifications(
        self,
        current_user: User,
        *,
        page: int,
        page_size: int,
        unread_only: bool,
        read_status: Literal["all", "unread", "read"] | None = None,
        types: list[NotificationType] | None = None,
        created_from: datetime | None = None,
        created_to: datetime | None = None,
    ) -> NotificationListResponse:
        self._sync_admin_feedback_notifications(current_user)
        effective_read_status = read_status or ("unread" if unread_only else "all")
        rows, total = self.repository.list_by_user(
            current_user.id,
            page=page,
            page_size=page_size,
            unread_only=effective_read_status == "unread",
            read_status=effective_read_status,
            types=types,
            created_from=created_from,
            created_to=created_to,
        )
        return NotificationListResponse(
            items=[self._response(row) for row in rows],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=math.ceil(total / page_size) if total else 0,
        )

    def unread_count(self, current_user: User) -> NotificationUnreadCountResponse:
        self._sync_admin_feedback_notifications(current_user)
        return NotificationUnreadCountResponse(
            unread_count=self.repository.count_unread(current_user.id)
        )

    def mark_read(
        self, current_user: User, notification_id: uuid.UUID
    ) -> NotificationResponse:
        try:
            updated_id = self.repository.mark_read_atomic(
                current_user.id,
                notification_id,
                datetime.now(timezone.utc),
            )
            notification = self.repository.get_owned_by_id(
                current_user.id, updated_id or notification_id
            )
            if notification is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Notification not found.",
                )
            self.db.commit()
            self.db.refresh(notification)
            return self._response(notification)
        except HTTPException:
            self.db.rollback()
            raise
        except Exception:
            self.db.rollback()
            raise

    def mark_all_read(self, current_user: User) -> NotificationMarkAllReadResponse:
        try:
            updated_count = self.repository.mark_all_read(
                current_user.id, datetime.now(timezone.utc)
            )
            self.db.commit()
            return NotificationMarkAllReadResponse(updated_count=updated_count)
        except Exception:
            self.db.rollback()
            raise
