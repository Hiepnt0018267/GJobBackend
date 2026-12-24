import uuid
from typing import Optional

from sqlalchemy import func, select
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

    def list_public_profiles_page(
        self, *, page: int, page_size: int
    ) -> tuple[list[CandidatePublicProfile], int]:
        count_stmt = (
            select(func.count(CandidatePublicProfile.user_id))
            .join(User, User.id == CandidatePublicProfile.user_id)
            .join(CV, CV.id == CandidatePublicProfile.public_cv_id)
            .where(
                CandidatePublicProfile.is_public.is_(True),
                CandidatePublicProfile.public_cv_id.is_not(None),
                User.role == UserRole.CANDIDATE,
                User.is_active.is_(True),
                User.email_verified.is_(True),
            )
        )
        total = int(self.db.scalar(count_stmt) or 0)
        if total == 0:
            return [], 0
        stmt = (
            self._base_public_stmt()
            .order_by(
                func.greatest(CV.updated_at, CandidatePublicProfile.updated_at).desc(),
                CandidatePublicProfile.user_id.asc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(self.db.scalars(stmt).unique().all()), total

    def get_public_profile_by_candidate_id(
        self, candidate_id: uuid.UUID
    ) -> Optional[CandidatePublicProfile]:
        stmt = self._base_public_stmt().where(
            CandidatePublicProfile.user_id == candidate_id
        )
        return self.db.scalar(stmt)
