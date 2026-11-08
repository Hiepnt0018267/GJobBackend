import math
import uuid

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.candidate_company_follow import CandidateCompanyFollow
from app.models.recruiter_profile import RecruiterProfile
from app.models.user import User
from app.repositories.company_follow_repository import CompanyFollowRepository
from app.schemas.company_follow import (
    CompanyFollowStatusResponse,
    FollowedCompanyListItem,
    FollowedCompanyListResponse,
)
from app.schemas.job import PublicCompanySummary


class CompanyFollowService:
    def __init__(self, db: Session) -> None:
        self.repository = CompanyFollowRepository(db)

    @staticmethod
    def _company_not_found() -> HTTPException:
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "COMPANY_NOT_FOUND",
                "message": "Company not found.",
            },
        )

    @staticmethod
    def _public_company(profile: RecruiterProfile) -> PublicCompanySummary:
        return PublicCompanySummary(
            id=profile.id,
            name=profile.company_name or "Công ty chưa cập nhật",
            logo_url=profile.company_logo_url,
            description=profile.company_description,
            website=profile.company_website,
            industry=profile.industry,
            address=profile.company_address,
            size=profile.company_size,
        )

    def _require_company(self, company_id: uuid.UUID) -> RecruiterProfile:
        profile = self.repository.get_public_company(company_id)
        if profile is None:
            raise self._company_not_found()
        return profile

    def _status(
        self,
        candidate_id: uuid.UUID,
        company_id: uuid.UUID,
    ) -> CompanyFollowStatusResponse:
        return CompanyFollowStatusResponse(
            company_id=company_id,
            is_following=self.repository.get_follow(candidate_id, company_id) is not None,
            follower_count=self.repository.follower_count(company_id),
        )

    def get_status(
        self,
        current_user: User,
        company_id: uuid.UUID,
    ) -> CompanyFollowStatusResponse:
        self._require_company(company_id)
        return self._status(current_user.id, company_id)

    def follow(
        self,
        current_user: User,
        company_id: uuid.UUID,
    ) -> CompanyFollowStatusResponse:
        self._require_company(company_id)
        existing = self.repository.get_follow(current_user.id, company_id)
        if existing is None:
            try:
                self.repository.create(
                    CandidateCompanyFollow(
                        candidate_id=current_user.id,
                        recruiter_profile_id=company_id,
                    )
                )
            except IntegrityError:
                self.repository.rollback()
                if self.repository.get_follow(current_user.id, company_id) is None:
                    raise
        return self._status(current_user.id, company_id)

    def unfollow(
        self,
        current_user: User,
        company_id: uuid.UUID,
    ) -> CompanyFollowStatusResponse:
        self._require_company(company_id)
        self.repository.delete(current_user.id, company_id)
        return self._status(current_user.id, company_id)

    def list_followed_companies(
        self,
        current_user: User,
        page: int,
        page_size: int,
    ) -> FollowedCompanyListResponse:
        rows, total = self.repository.list_for_candidate(
            current_user.id,
            page,
            page_size,
        )
        company_ids = {profile.id for _, profile in rows}
        counts = self.repository.follower_counts(company_ids)
        active_job_counts = self.repository.active_job_counts(company_ids)
        return FollowedCompanyListResponse(
            items=[
                FollowedCompanyListItem(
                    company=self._public_company(profile),
                    followed_at=follow.created_at,
                    follower_count=counts.get(profile.id, 0),
                    active_job_count=active_job_counts.get(profile.id, 0),
                )
                for follow, profile in rows
            ],
            page=page,
            page_size=page_size,
            total=total,
            total_pages=math.ceil(total / page_size) if total else 0,
        )
