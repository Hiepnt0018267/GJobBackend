import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import desc, func, or_, select, update
from sqlalchemy.orm import Session, joinedload

from app.models.application import JobApplication
from app.models.candidate_public_profile import CandidatePublicProfile
from app.models.connect import (
    ConnectConversation,
    ConnectConversationStatus,
    ConnectMessage,
    ConnectSourceType,
)
from app.models.job import Job
from app.models.user import User, UserRole


class ConnectRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    @staticmethod
    def _conversation_options():
        return (
            joinedload(ConnectConversation.recruiter).joinedload(User.recruiter_profile),
            joinedload(ConnectConversation.candidate)
            .joinedload(User.public_profile)
            .joinedload(CandidatePublicProfile.public_cv),
            joinedload(ConnectConversation.job),
            joinedload(ConnectConversation.application),
            joinedload(ConnectConversation.cv),
        )

    def get_conversation_by_id(
        self, conversation_id: uuid.UUID
    ) -> Optional[ConnectConversation]:
        stmt = (
            select(ConnectConversation)
            .options(*self._conversation_options())
            .where(ConnectConversation.id == conversation_id)
        )
        return self.db.scalar(stmt)

    def get_outreach_pair(
        self, recruiter_id: uuid.UUID, candidate_id: uuid.UUID
    ) -> Optional[ConnectConversation]:
        stmt = (
            select(ConnectConversation)
            .options(*self._conversation_options())
            .where(
                ConnectConversation.recruiter_id == recruiter_id,
                ConnectConversation.candidate_id == candidate_id,
                ConnectConversation.source_type == ConnectSourceType.TALENT_OUTREACH,
            )
        )
        return self.db.scalar(stmt)

    def get_by_application_id(
        self, application_id: uuid.UUID
    ) -> Optional[ConnectConversation]:
        stmt = (
            select(ConnectConversation)
            .options(*self._conversation_options())
            .where(ConnectConversation.application_id == application_id)
        )
        return self.db.scalar(stmt)

    def get_application_with_job(
        self, application_id: uuid.UUID
    ) -> Optional[JobApplication]:
        stmt = (
            select(JobApplication)
            .options(joinedload(JobApplication.job), joinedload(JobApplication.cv))
            .where(JobApplication.id == application_id)
        )
        return self.db.scalar(stmt)

    def get_recruiter_job(
        self, recruiter_id: uuid.UUID, job_id: uuid.UUID
    ) -> Optional[Job]:
        stmt = select(Job).where(Job.id == job_id, Job.recruiter_id == recruiter_id)
        return self.db.scalar(stmt)

    def list_conversations_for_user(
        self, user_id: uuid.UUID, role: UserRole
    ) -> list[ConnectConversation]:
        participant_clause = (
            ConnectConversation.recruiter_id == user_id
            if role == UserRole.RECRUITER
            else ConnectConversation.candidate_id == user_id
        )
        stmt = (
            select(ConnectConversation)
            .options(*self._conversation_options())
            .where(participant_clause)
            .order_by(
                desc(func.coalesce(ConnectConversation.last_message_at, ConnectConversation.updated_at)),
                desc(ConnectConversation.created_at),
            )
        )
        return list(self.db.scalars(stmt).unique().all())

    def get_unread_counts_by_conversation(
        self, user_id: uuid.UUID, conversation_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, int]:
        if not conversation_ids:
            return {}
        stmt = (
            select(ConnectMessage.conversation_id, func.count(ConnectMessage.id))
            .where(
                ConnectMessage.conversation_id.in_(conversation_ids),
                ConnectMessage.sender_id != user_id,
                ConnectMessage.read_at.is_(None),
            )
            .group_by(ConnectMessage.conversation_id)
        )
        return {conv_id: int(cnt) for conv_id, cnt in self.db.execute(stmt).all()}

    def count_unread_and_pending(
        self, user_id: uuid.UUID, role: UserRole
    ) -> tuple[int, int]:
        participant_clause = (
            ConnectConversation.recruiter_id == user_id
            if role == UserRole.RECRUITER
            else ConnectConversation.candidate_id == user_id
        )
        unread_stmt = (
            select(func.count(ConnectMessage.id))
            .join(ConnectConversation, ConnectConversation.id == ConnectMessage.conversation_id)
            .where(
                participant_clause,
                ConnectMessage.sender_id != user_id,
                ConnectMessage.read_at.is_(None),
            )
        )
        unread_total = int(self.db.scalar(unread_stmt) or 0)

        pending_stmt = select(func.count(ConnectConversation.id)).where(
            participant_clause,
            ConnectConversation.status == ConnectConversationStatus.PENDING,
        )
        pending_count = int(self.db.scalar(pending_stmt) or 0)
        return unread_total, pending_count

    def list_messages(
        self, conversation_id: uuid.UUID, *, limit: int = 100
    ) -> tuple[list[ConnectMessage], bool]:
        stmt = (
            select(ConnectMessage)
            .options(joinedload(ConnectMessage.sender))
            .where(ConnectMessage.conversation_id == conversation_id)
            .order_by(ConnectMessage.created_at.desc(), ConnectMessage.id.desc())
            .limit(limit + 1)
        )
        rows = list(self.db.scalars(stmt).unique().all())
        has_more = len(rows) > limit
        rows = rows[:limit]
        rows.reverse()
        return rows, has_more

    def get_message_by_id(
        self, conversation_id: uuid.UUID, message_id: uuid.UUID
    ) -> ConnectMessage | None:
        stmt = (
            select(ConnectMessage)
            .options(joinedload(ConnectMessage.sender))
            .where(
                ConnectMessage.id == message_id,
                ConnectMessage.conversation_id == conversation_id,
            )
        )
        return self.db.scalar(stmt)

    def mark_conversation_read(
        self, conversation_id: uuid.UUID, reader_id: uuid.UUID
    ) -> tuple[int, datetime | None]:
        now = datetime.now(timezone.utc)
        stmt = (
            update(ConnectMessage)
            .where(
                ConnectMessage.conversation_id == conversation_id,
                ConnectMessage.sender_id != reader_id,
                ConnectMessage.read_at.is_(None),
            )
            .values(read_at=now)
        )
        result = self.db.execute(stmt)
        self.db.commit()
        marked = int(result.rowcount or 0)
        return marked, (now if marked > 0 else None)

    def create_outreach_conversation(
        self,
        *,
        recruiter_id: uuid.UUID,
        candidate_id: uuid.UUID,
        cv_id: uuid.UUID,
        job_id: uuid.UUID | None,
        initial_message: str,
    ) -> tuple[ConnectConversation, ConnectMessage]:
        now = datetime.now(timezone.utc)
        preview = " ".join(initial_message.split())[:260]
        conversation = ConnectConversation(
            source_type=ConnectSourceType.TALENT_OUTREACH,
            status=ConnectConversationStatus.PENDING,
            recruiter_id=recruiter_id,
            candidate_id=candidate_id,
            job_id=job_id,
            cv_id=cv_id,
            last_message_preview=preview,
            last_message_at=now,
            last_message_sender_id=recruiter_id,
            created_at=now,
            updated_at=now,
        )
        self.db.add(conversation)
        self.db.flush()

        message = ConnectMessage(
            conversation_id=conversation.id,
            sender_id=recruiter_id,
            content=initial_message,
            created_at=now,
        )
        self.db.add(message)
        self.db.commit()
        loaded = self.get_conversation_by_id(conversation.id)
        loaded_msg = self.get_message_by_id(conversation.id, message.id)
        return loaded or conversation, loaded_msg or message

    def create_application_conversation(
        self,
        *,
        recruiter_id: uuid.UUID,
        candidate_id: uuid.UUID,
        application_id: uuid.UUID,
        job_id: uuid.UUID,
        cv_id: uuid.UUID | None,
    ) -> ConnectConversation:
        now = datetime.now(timezone.utc)
        conversation = ConnectConversation(
            source_type=ConnectSourceType.APPLICATION,
            status=ConnectConversationStatus.ACCEPTED,
            recruiter_id=recruiter_id,
            candidate_id=candidate_id,
            application_id=application_id,
            job_id=job_id,
            cv_id=cv_id,
            responded_at=now,
            created_at=now,
            updated_at=now,
        )
        self.db.add(conversation)
        self.db.commit()
        loaded = self.get_conversation_by_id(conversation.id)
        return loaded or conversation

    def add_message(
        self,
        conversation: ConnectConversation,
        sender_id: uuid.UUID,
        content: str,
        *,
        attachment_storage_key: str | None = None,
        attachment_filename: str | None = None,
        attachment_mime_type: str | None = None,
        attachment_size: int | None = None,
        preview_override: str | None = None,
    ) -> tuple[ConnectConversation, ConnectMessage]:
        now = datetime.now(timezone.utc)
        message = ConnectMessage(
            conversation_id=conversation.id,
            sender_id=sender_id,
            content=content,
            attachment_storage_key=attachment_storage_key,
            attachment_filename=attachment_filename,
            attachment_mime_type=attachment_mime_type,
            attachment_size=attachment_size,
            created_at=now,
        )
        preview_source = preview_override if preview_override is not None else content
        conversation.last_message_preview = " ".join(preview_source.split())[:260]
        conversation.last_message_at = now
        conversation.last_message_sender_id = sender_id
        conversation.updated_at = now
        self.db.add(message)
        self.db.add(conversation)
        self.db.commit()
        loaded_msg = self.get_message_by_id(conversation.id, message.id)
        loaded = self.get_conversation_by_id(conversation.id)
        return loaded or conversation, loaded_msg or message

    def update_status(
        self, conversation: ConnectConversation, new_status: ConnectConversationStatus
    ) -> ConnectConversation:
        now = datetime.now(timezone.utc)
        conversation.status = new_status
        conversation.responded_at = now
        if new_status == ConnectConversationStatus.ACCEPTED:
            conversation.last_message_at = now
        conversation.updated_at = now
        self.db.add(conversation)
        self.db.commit()
        loaded = self.get_conversation_by_id(conversation.id)
        return loaded or conversation
