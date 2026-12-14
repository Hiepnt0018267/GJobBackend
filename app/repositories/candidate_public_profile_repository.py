import uuid
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.candidate_public_profile import CandidatePublicProfile
from app.models.cv import CV
from app.models.cv_template_taxonomy import CVIndustryGroup


class CandidatePublicProfileRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_user_id(self, user_id: uuid.UUID) -> Optional[CandidatePublicProfile]:
        stmt = (
            select(CandidatePublicProfile)
            .options(
                joinedload(CandidatePublicProfile.industry_group),
                joinedload(CandidatePublicProfile.public_cv),
            )
            .where(CandidatePublicProfile.user_id == user_id)
        )
        return self.db.scalar(stmt)

    def get_active_industry_group(
        self, industry_group_id: uuid.UUID
    ) -> Optional[CVIndustryGroup]:
        stmt = select(CVIndustryGroup).where(
            CVIndustryGroup.id == industry_group_id,
            CVIndustryGroup.is_active.is_(True),
        )
        return self.db.scalar(stmt)

    def get_candidate_cv(
        self, candidate_id: uuid.UUID, cv_id: uuid.UUID
    ) -> Optional[CV]:
        stmt = select(CV).where(CV.id == cv_id, CV.candidate_id == candidate_id)
        return self.db.scalar(stmt)

    def save(self, profile: CandidatePublicProfile) -> CandidatePublicProfile:
        self.db.add(profile)
        self.db.commit()
        self.db.refresh(profile)
        return self.get_by_user_id(profile.user_id) or profile
