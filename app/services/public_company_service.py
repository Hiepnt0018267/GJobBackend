import math
import uuid

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.recruiter_profile import RecruiterProfile
from app.repositories.job_repository import JobRepository
from app.repositories.public_company_repository import PublicCompanyRepository
from app.schemas.public_company import (
    CompanyJobSort,
    PublicCompanyDetailResponse,
    PublicCompanyJobListResponse,
)
from app.services.job_service import JobService


class PublicCompanyService:
    def __init__(self, db: Session) -> None:
        self.repository = PublicCompanyRepository(db)
        self.job_repository = JobRepository(db)

    @staticmethod
    def _not_found() -> HTTPException:
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "COMPANY_NOT_FOUND",
                "message": "Company not found.",
            },
        )

    def _require_company(self, company_id: uuid.UUID) -> RecruiterProfile:
        profile = self.repository.get(company_id)
        if profile is None:
            raise self._not_found()
        return profile

    def get_company(self, company_id: uuid.UUID) -> PublicCompanyDetailResponse:
        profile = self._require_company(company_id)
        return PublicCompanyDetailResponse(
            id=profile.id,
            name=profile.company_name or "Công ty chưa cập nhật",
            logo_url=profile.company_logo_url,
            website=profile.company_website,
            description=profile.company_description,
            industry=profile.industry,
            address=profile.company_address,
            size=profile.company_size,
            follower_count=self.repository.follower_count(profile.id),
            active_job_count=self.repository.active_job_count(profile.user_id),
        )

    def list_company_jobs(
        self,
        company_id: uuid.UUID,
        page: int,
        page_size: int,
        sort: CompanyJobSort,
    ) -> PublicCompanyJobListResponse:
        profile = self._require_company(company_id)
        jobs, total = self.repository.list_active_jobs(
            profile.user_id,
            page,
            page_size,
            sort,
        )
        industry_ids = {
            job.industry_group_id
            for job in jobs
            if job.industry_group_id is not None
        }
        position_ids = {
            job.job_position_id
            for job in jobs
            if job.job_position_id is not None
        }
        industries = self.job_repository.get_industry_groups_by_ids(industry_ids)
        positions = self.job_repository.get_job_positions_by_ids(position_ids)
        return PublicCompanyJobListResponse(
            items=[
                JobService._job_response(
                    job,
                    profile,
                    industries.get(job.industry_group_id),
                    positions.get(job.job_position_id),
                )
                for job in jobs
            ],
            page=page,
            page_size=page_size,
            total=total,
            total_pages=math.ceil(total / page_size) if total else 0,
        )
