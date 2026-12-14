import uuid
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.candidate_public_profile import CandidatePublicProfile
from app.models.cv import CV
from app.models.user import User, UserRole


class RecruiterTalentRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    @staticmethod
    def _base_public_stmt():
        return (
            select(CandidatePublicProfile)
            .join(User, User.id == CandidatePublicProfile.user_id)
            .join(CV, CV.id == CandidatePublicProfile.public_cv_id)
            .options(
                joinedload(CandidatePublicProfile.user),
                joinedload(CandidatePublicProfile.public_cv),
            )
            .where(
                CandidatePublicProfile.is_public.is_(True),
                CandidatePublicProfile.public_cv_id.is_not(None),
                User.role == UserRole.CANDIDATE,
                User.is_active.is_(True),
                User.email_verified.is_(True),
            )
        )

    def list_all_public_profiles(self) -> list[CandidatePublicProfile]:
        stmt = self._base_public_stmt().order_by(
            CV.updated_at.desc(),
            CandidatePublicProfile.updated_at.desc(),
            CandidatePublicProfile.user_id.asc(),
        )
        return list(self.db.scalars(stmt).unique().all())

    def get_public_profile_by_candidate_id(
        self, candidate_id: uuid.UUID
    ) -> Optional[CandidatePublicProfile]:
        stmt = self._base_public_stmt().where(
            CandidatePublicProfile.user_id == candidate_id
        )
        return self.db.scalar(stmt)
