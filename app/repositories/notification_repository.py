import uuid
from datetime import datetime, timezone
from typing import Literal

from sqlalchemy import exists, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models.notification import Notification, NotificationTargetType, NotificationType
from app.models.user import User, UserRole


class NotificationRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, notification: Notification) -> Notification:
        self.db.add(notification)
        self.db.flush()
        return notification

    def bulk_insert_company_new_job_notifications(
        self,
        recipient_user_ids: list[uuid.UUID],
        title: str,
        message: str,
        job_id: uuid.UUID,
    ) -> int:
        if not recipient_user_ids:
            return 0

        # Filter out deactivated or non-candidate users to ensure FK integrity
        valid_recipient_ids = [
            row[0]
            for row in (
                self.db.query(User.id)
                .filter(
                    User.id.in_(recipient_user_ids),
                    User.role == UserRole.CANDIDATE,
                    User.is_active.is_(True),
                )
                .all()
            )
        ]
        if not valid_recipient_ids:
            return 0

        now = datetime.now(timezone.utc)
        values = [
            {
                "id": uuid.uuid4(),
                "user_id": uid,
                "type": NotificationType.COMPANY_NEW_JOB.value,
                "title": title,
                "message": message,
                "target_type": NotificationTargetType.JOB.value,
                "target_id": job_id,
                "created_at": now,
            }
            for uid in valid_recipient_ids
        ]

        stmt = pg_insert(Notification).values(values)
        stmt = stmt.on_conflict_do_nothing(
            index_elements=["user_id", "type", "target_type", "target_id"],
            index_where=text("type = 'COMPANY_NEW_JOB'"),
        ).returning(Notification.id)
        inserted_rows = list(self.db.scalars(stmt))
        return len(inserted_rows)

    @staticmethod
    def _visible_to_recipient():
        registration_types = (
            NotificationType.CANDIDATE_REGISTERED,
            NotificationType.RECRUITER_REGISTERED,
        )
        targets_unverified_user = exists(
            select(User.id).where(
                User.id == Notification.target_id,
                User.email_verified.is_(False),
            )
        )
        return or_(
            Notification.type.not_in(registration_types),
            Notification.target_type.is_(None),
            Notification.target_type != NotificationTargetType.USER,
            ~targets_unverified_user,
        )

    def list_by_user(
        self,
        user_id: uuid.UUID,
        *,
        page: int,
        page_size: int,
        unread_only: bool,
        read_status: Literal["all", "unread", "read"] | None = None,
        types: list[NotificationType] | None = None,
        created_from: datetime | None = None,
        created_to: datetime | None = None,
    ) -> tuple[list[Notification], int]:
        filters = [
            Notification.user_id == user_id,
            self._visible_to_recipient(),
        ]
        effective_read_status = read_status or ("unread" if unread_only else "all")
        if effective_read_status == "unread":
            filters.append(Notification.read_at.is_(None))
        elif effective_read_status == "read":
            filters.append(Notification.read_at.is_not(None))

        if types:
            filters.append(Notification.type.in_(list(dict.fromkeys(types))))
        if created_from is not None:
            filters.append(Notification.created_at >= created_from)
        if created_to is not None:
            filters.append(Notification.created_at <= created_to)

        total = self.db.scalar(
            select(func.count(Notification.id)).where(*filters)
        ) or 0
        items = list(
            self.db.scalars(
                select(Notification)
                .where(*filters)
                .order_by(Notification.created_at.desc(), Notification.id.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        return items, total

    def get_owned_by_id(
        self, user_id: uuid.UUID, notification_id: uuid.UUID
    ) -> Notification | None:
        return self.db.scalar(
            select(Notification).where(
                Notification.id == notification_id,
                Notification.user_id == user_id,
            )
        )

    def count_unread(self, user_id: uuid.UUID) -> int:
        return self.db.scalar(
            select(func.count(Notification.id)).where(
                Notification.user_id == user_id,
                Notification.read_at.is_(None),
                self._visible_to_recipient(),
            )
        ) or 0

    def mark_read_atomic(
        self,
        user_id: uuid.UUID,
        notification_id: uuid.UUID,
        read_at: datetime,
    ) -> uuid.UUID | None:
        return self.db.scalar(
            update(Notification)
            .where(
                Notification.id == notification_id,
                Notification.user_id == user_id,
                Notification.read_at.is_(None),
            )
            .values(read_at=read_at)
            .returning(Notification.id)
        )

    def mark_all_read(self, user_id: uuid.UUID, read_at: datetime) -> int:
        result = self.db.execute(
            update(Notification)
            .where(
                Notification.user_id == user_id,
                Notification.read_at.is_(None),
                self._visible_to_recipient(),
            )
            .values(read_at=read_at)
        )
        return result.rowcount or 0
