import math
import threading
import time
import uuid
from collections import defaultdict
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.feedback import FeedbackStatus, FeedbackTopic, UserFeedback
from app.models.user import User, UserRole
from app.repositories.feedback_repository import FeedbackRepository
from app.schemas.feedback import (
    FeedbackCreate,
    FeedbackListResponse,
    FeedbackResponse,
    FeedbackSenderResponse,
    FeedbackStatusUpdate,
)
from app.services.notification_event_service import NotificationEventService


class FeedbackRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter for feedback submissions."""

    def __init__(self, max_requests: int = 5, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._history: dict[str, list[float]] = defaultdict(list)
        self._last_content: dict[str, tuple[str, float]] = {}

    def check_and_record(self, client_key: str, content_hash: str) -> None:
        now = time.monotonic()
        with self._lock:
            # 1. Double-submit protection: reject identical content within 5 seconds
            last_entry = self._last_content.get(client_key)
            if last_entry:
                last_hash, last_time = last_entry
                if last_hash == content_hash and now - last_time < 5.0:
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail="Phản hồi tương tự đã được gửi. Vui lòng không gửi lặp lại.",
                    )

            # 2. Sliding window check
            timestamps = self._history[client_key]
            # Prune old timestamps
            threshold = now - self.window_seconds
            self._history[client_key] = [t for t in timestamps if t > threshold]

            if len(self._history[client_key]) >= self.max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Bạn đang gửi phản hồi quá nhanh. Vui lòng thử lại sau giây lát.",
                )

            # Record submission
            self._history[client_key].append(now)
            self._last_content[client_key] = (content_hash, now)

            # Periodically clean up stale client keys if dict grows large
            if len(self._history) > 1000:
                stale_keys = [
                    k for k, ts in self._history.items() if not ts or ts[-1] <= threshold
                ]
                for k in stale_keys:
                    self._history.pop(k, None)
                    self._last_content.pop(k, None)


_rate_limiter = FeedbackRateLimiter(max_requests=5, window_seconds=60)


class FeedbackService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repository = FeedbackRepository(db)

    @staticmethod
    def _to_response(feedback: UserFeedback) -> FeedbackResponse:
        sender = None
        if feedback.user is not None:
            sender = FeedbackSenderResponse(
                id=feedback.user.id,
                email=feedback.user.email,
                full_name=feedback.user.full_name,
                role=feedback.user.role,
            )
        return FeedbackResponse(
            id=feedback.id,
            user_id=feedback.user_id,
            sender=sender,
            topic=feedback.topic,
            content=feedback.content,
            rating=feedback.rating,
            status=feedback.status,
            created_at=feedback.created_at,
            updated_at=feedback.updated_at,
        )

    def submit_feedback(
        self,
        data: FeedbackCreate,
        current_user: User | None,
        client_ip: str | None,
    ) -> FeedbackResponse:
        # Determine client key for rate limiting
        if current_user is not None:
            client_key = f"user:{current_user.id}"
        else:
            client_key = f"ip:{client_ip or 'unknown'}"

        content_hash = f"{data.topic.value}:{data.content.strip()}"
        _rate_limiter.check_and_record(client_key, content_hash)

        feedback = UserFeedback(
            user_id=current_user.id if current_user else None,
            topic=data.topic,
            content=data.content,
            rating=data.rating,
            status=FeedbackStatus.NEW,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        created = self.repository.create(feedback)
        response = self._to_response(created)

        # Notify active administrators about new feedback
        try:
            event_service = NotificationEventService(self.db)
            sender_name = current_user.full_name if current_user else None
            sender_role = (
                current_user.role.value
                if current_user and hasattr(current_user.role, "value")
                else (str(current_user.role) if current_user and current_user.role else None)
            )
            topic_value = created.topic.value if hasattr(created.topic, "value") else str(created.topic)
            event_service.create_feedback_admin_notifications(
                feedback_id=created.id,
                topic=topic_value,
                content=created.content,
                rating=created.rating,
                sender_name=sender_name,
                sender_role=sender_role,
            )
            self.db.commit()
        except Exception:
            # Notification dispatch error should not block feedback submission
            self.db.rollback()

        return response

    def list_feedbacks(
        self,
        page: int = 1,
        page_size: int = 20,
        topic: FeedbackTopic | None = None,
        status_filter: FeedbackStatus | None = None,
        rating: int | None = None,
        search: str | None = None,
    ) -> FeedbackListResponse:
        if page < 1:
            page = 1
        if page_size < 1:
            page_size = 20
        if page_size > 100:
            page_size = 100

        items, total = self.repository.list_feedbacks(
            page=page,
            page_size=page_size,
            topic=topic,
            status=status_filter,
            rating=rating,
            search=search,
        )
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return FeedbackListResponse(
            items=[self._to_response(f) for f in items],
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    def get_feedback(
        self, feedback_id: uuid.UUID, admin_user: User | None = None
    ) -> FeedbackResponse:
        feedback = self.repository.get_by_id(feedback_id)
        if feedback is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Không tìm thấy phản hồi.",
            )
        if admin_user is not None and getattr(admin_user, "role", None) == UserRole.ADMIN:
            try:
                from sqlalchemy import update as sa_update
                from app.models.notification import Notification, NotificationTargetType
                stmt = (
                    sa_update(Notification)
                    .where(
                        Notification.user_id == admin_user.id,
                        Notification.target_type == NotificationTargetType.FEEDBACK,
                        Notification.target_id == feedback_id,
                        Notification.read_at.is_(None),
                    )
                    .values(read_at=datetime.now(timezone.utc))
                )
                self.db.execute(stmt)
                self.db.commit()
            except Exception:
                self.db.rollback()
        return self._to_response(feedback)

    def update_feedback_status(
        self, feedback_id: uuid.UUID, update_data: FeedbackStatusUpdate
    ) -> FeedbackResponse:
        feedback = self.repository.get_by_id(feedback_id)
        if feedback is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Không tìm thấy phản hồi.",
            )
        updated = self.repository.update_status(feedback, update_data.status)
        try:
            from sqlalchemy import update as sa_update
            from app.models.notification import Notification, NotificationTargetType
            self.db.execute(
                sa_update(Notification)
                .where(
                    Notification.target_type == NotificationTargetType.FEEDBACK,
                    Notification.target_id == feedback_id,
                    Notification.read_at.is_(None),
                )
                .values(read_at=datetime.now(timezone.utc))
            )
            self.db.commit()
        except Exception:
            pass
        return self._to_response(updated)

