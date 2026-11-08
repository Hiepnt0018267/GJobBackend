import uuid
from typing import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.feedback import FeedbackStatus, FeedbackTopic, UserFeedback


class FeedbackRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, feedback: UserFeedback) -> UserFeedback:
        self.db.add(feedback)
        self.db.commit()
        self.db.refresh(feedback)
        return feedback

    def get_by_id(self, feedback_id: uuid.UUID) -> UserFeedback | None:
        stmt = (
            select(UserFeedback)
            .options(joinedload(UserFeedback.user))
            .where(UserFeedback.id == feedback_id)
        )
        return self.db.scalars(stmt).first()

    def list_feedbacks(
        self,
        page: int = 1,
        page_size: int = 20,
        topic: FeedbackTopic | None = None,
        status: FeedbackStatus | None = None,
        rating: int | None = None,
        search: str | None = None,
    ) -> tuple[Sequence[UserFeedback], int]:
        filters = []
        if topic is not None:
            filters.append(UserFeedback.topic == topic)
        if status is not None:
            filters.append(UserFeedback.status == status)
        if rating is not None:
            filters.append(UserFeedback.rating == rating)
        if search and search.strip():
            filters.append(UserFeedback.content.ilike(f"%{search.strip()}%"))

        count_stmt = select(func.count(UserFeedback.id))
        if filters:
            count_stmt = count_stmt.where(*filters)
        total = self.db.scalar(count_stmt) or 0

        query_stmt = (
            select(UserFeedback)
            .options(joinedload(UserFeedback.user))
            .order_by(UserFeedback.created_at.desc(), UserFeedback.id.desc())
        )
        if filters:
            query_stmt = query_stmt.where(*filters)

        query_stmt = query_stmt.offset((page - 1) * page_size).limit(page_size)
        items = self.db.scalars(query_stmt).all()
        return items, total

    def update_status(
        self, feedback: UserFeedback, new_status: FeedbackStatus
    ) -> UserFeedback:
        feedback.status = new_status
        self.db.commit()
        self.db.refresh(feedback)
        return feedback

