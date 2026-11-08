"""
Job service — business logic layer (Task 04).
"""
import math
import uuid
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.job import EmploymentType, ExperienceLevel, ExperienceRequirement, Industry, JobLevel, SalaryType, WorkMode
from app.repositories.job_repository import JobRepository
from app.schemas.job import (
    JobDetailResponse,
    JobListResponse,
    JobResponse,
    JobSortOption,
    JobTaxonomyReferenceResponse,
    PublicCompanySummary,
)
from app.services.job_level_canonicalization import (
    APPROVED_EXPERIENCE_LEVEL_MAP,
    get_canonical_job_level,
    resolve_canonical_job_level,
)


class JobService:
    def __init__(self, db: Session) -> None:
        self.repo = JobRepository(db)

    @staticmethod
    def get_canonical_job_level(
        level: Optional[JobLevel],
        experience_level: Optional[ExperienceLevel],
    ) -> Optional[JobLevel]:
        """Resolve canonical JobLevel according to approved policy."""
        return get_canonical_job_level(level, experience_level)

    @staticmethod
    def _job_response(job, profile=None, industry=None, position=None) -> JobResponse:
        payload = JobResponse.model_validate(job).model_dump()
        payload["company_logo_url"] = profile.company_logo_url if profile else None
        if industry is not None:
            payload["industry_group_taxonomy"] = JobTaxonomyReferenceResponse.model_validate(industry)
        if position is not None:
            payload["job_position_taxonomy"] = JobTaxonomyReferenceResponse.model_validate(position)
        return JobResponse(**payload)

    def list_jobs(
        self,
        keyword: Optional[str] = None,
        location: Optional[str] = None,
        employment_type: Optional[EmploymentType] = None,
        experience_level: Optional[ExperienceLevel] = None,
        industry: Optional[Industry] = None,
        industry_group: Optional[str] = None,
        job_position: Optional[str] = None,
        experience_requirement: Optional[ExperienceRequirement] = None,
        level: Optional[JobLevel] = None,
        work_mode: Optional[WorkMode] = None,
        salary_type: Optional[SalaryType] = None,
        salary_min: Optional[int] = None,
        salary_max: Optional[int] = None,
        skill: Optional[str] = None,
        page: int = 1,
        page_size: int = 10,
        sort: JobSortOption = JobSortOption.newest,
    ) -> JobListResponse:
        """Return paginated public job listing."""
        industry_group_id: Optional[uuid.UUID] = None
        job_position_id: Optional[uuid.UUID] = None

        if industry_group is not None:
            code = industry_group.strip()
            if code:
                industry_entity = self.repo.get_industry_group_by_code(code)
                if industry_entity is None:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail={
                            "code": "JOB_TAXONOMY_NOT_FOUND",
                            "field": "industry_group",
                            "value": code,
                        },
                    )
                if not industry_entity.is_active:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail={
                            "code": "JOB_TAXONOMY_INACTIVE",
                            "field": "industry_group",
                            "value": code,
                        },
                    )
                industry_group_id = industry_entity.id

        if job_position is not None:
            code = job_position.strip()
            if code:
                position_entity = self.repo.get_job_position_by_code(code)
                if position_entity is None:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail={
                            "code": "JOB_TAXONOMY_NOT_FOUND",
                            "field": "job_position",
                            "value": code,
                        },
                    )
                if not position_entity.is_active:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail={
                            "code": "JOB_TAXONOMY_INACTIVE",
                            "field": "job_position",
                            "value": code,
                        },
                    )
                job_position_id = position_entity.id

        if industry_group_id is not None and job_position_id is not None:
            if not self.repo.position_belongs_to_industry(job_position_id, industry_group_id):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail={
                        "code": "JOB_TAXONOMY_MISMATCH",
                        "field": "job_position",
                        "value": job_position.strip() if job_position else "",
                        "industry_group": industry_group.strip() if industry_group else "",
                        "job_position": job_position.strip() if job_position else "",
                    },
                )

        items, total = self.repo.get_public_jobs(
            keyword=keyword,
            location=location,
            employment_type=employment_type,
            experience_level=experience_level,
            industry=industry,
            industry_group_id=industry_group_id,
            job_position_id=job_position_id,
            experience_requirement=experience_requirement,
            level=level,
            work_mode=work_mode,
            salary_type=salary_type,
            salary_min=salary_min,
            salary_max=salary_max,
            skill=skill,
            page=page,
            page_size=page_size,
            sort=sort,
        )
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        profiles = self.repo.get_recruiter_profiles({job.recruiter_id for job in items if job.recruiter_id})
        industry_ids = {job.industry_group_id for job in items if job.industry_group_id is not None}
        position_ids = {job.job_position_id for job in items if job.job_position_id is not None}
        industries = self.repo.get_industry_groups_by_ids(industry_ids)
        positions = self.repo.get_job_positions_by_ids(position_ids)
        return JobListResponse(
            items=[
                self._job_response(
                    job,
                    profiles.get(job.recruiter_id),
                    industries.get(job.industry_group_id),
                    positions.get(job.job_position_id),
                )
                for job in items
            ],
            page=page,
            page_size=page_size,
            total=total,
            total_pages=total_pages,
        )

    def get_job_detail(self, job_id: uuid.UUID) -> JobDetailResponse:
        """Return job detail — 404 if not found or not publicly viewable."""
        result = self.repo.get_by_id_public(job_id)
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Job not found.",
            )
        job, profile = result
        industry = (
            self.repo.get_industry_groups_by_ids({job.industry_group_id}).get(job.industry_group_id)
            if job.industry_group_id is not None
            else None
        )
        position = (
            self.repo.get_job_positions_by_ids({job.job_position_id}).get(job.job_position_id)
            if job.job_position_id is not None
            else None
        )
        company = None
        if profile is not None:
            company = PublicCompanySummary(
                id=profile.id,
                name=profile.company_name or job.company_name,
                logo_url=profile.company_logo_url,
                description=profile.company_description,
                website=profile.company_website,
                industry=profile.industry,
                address=profile.company_address,
                size=profile.company_size,
            )
        return JobDetailResponse(
            **self._job_response(job, profile, industry, position).model_dump(),
            company=company,
        )
