"""Recruiter-owned job lifecycle and persistence rules (Task 06A)."""
import math
import uuid

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.job import Job, JobLevel, JobStatus
from app.models.user import User
from app.repositories.job_repository import JobRepository
from app.schemas.job import (
    JobCreateRequest, JobTaxonomyReferenceResponse, JobUpdateRequest,
    RecruiterJobListResponse, RecruiterJobResponse, RecruiterJobSortOption,
    validate_effective_salary,
)
from app.services.notification_event_service import NotificationEventService
from app.services.recruiter_profile_completion import missing_recruiter_profile_fields


class RecruiterJobService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repository = JobRepository(db)
        self.notification_events = NotificationEventService(db)

    def _to_response(
        self,
        job: Job,
        *,
        industries: dict[uuid.UUID, object] | None = None,
        positions: dict[uuid.UUID, object] | None = None,
    ) -> RecruiterJobResponse:
        industry = (
            industries.get(job.industry_group_id)
            if industries is not None and job.industry_group_id is not None
            else self.repository.get_industry_group(job.industry_group_id)
            if job.industry_group_id is not None
            else None
        )
        position = (
            positions.get(job.job_position_id)
            if positions is not None and job.job_position_id is not None
            else self.repository.get_job_position(job.job_position_id)
            if job.job_position_id is not None
            else None
        )
        response = RecruiterJobResponse.model_validate(job)
        return response.model_copy(
            update={
                "industry_group_taxonomy": (
                    JobTaxonomyReferenceResponse.model_validate(industry)
                    if industry is not None
                    else None
                ),
                "job_position_taxonomy": (
                    JobTaxonomyReferenceResponse.model_validate(position)
                    if position is not None
                    else None
                ),
            }
        )

    @staticmethod
    def _owned_or_404(job_id: uuid.UUID, recruiter_id: uuid.UUID, repository: JobRepository) -> Job:
        job = repository.get_for_recruiter(job_id, recruiter_id)
        if job is None:
            # Deliberately do not reveal a different recruiter's job exists.
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
        return job

    def list_jobs(self, user: User, keyword: str | None, job_status: JobStatus | None,
                  page: int, page_size: int, sort: RecruiterJobSortOption) -> RecruiterJobListResponse:
        items, total = self.repository.get_recruiter_jobs(user.id, keyword, job_status, page, page_size, sort)
        industries = self.repository.get_industry_groups_by_ids(
            {job.industry_group_id for job in items if job.industry_group_id is not None}
        )
        positions = self.repository.get_job_positions_by_ids(
            {job.job_position_id for job in items if job.job_position_id is not None}
        )
        return RecruiterJobListResponse(
            items=[
                self._to_response(job, industries=industries, positions=positions)
                for job in items
            ],
            page=page, page_size=page_size, total=total, total_pages=math.ceil(total / page_size) if total else 0,
        )

    def get_job(self, user: User, job_id: uuid.UUID) -> RecruiterJobResponse:
        return self._to_response(
            self._owned_or_404(job_id, user.id, self.repository)
        )

    def create_job(self, user: User, payload: JobCreateRequest) -> RecruiterJobResponse:
        missing_fields = missing_recruiter_profile_fields(user, user.recruiter_profile)
        if missing_fields:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "RECRUITER_PROFILE_INCOMPLETE",
                    "message": "Complete the company profile before creating a job.",
                    "missing_fields": missing_fields,
                },
            )
        self._validate_taxonomy_selection(
            industry_group_id=payload.industry_group_id,
            job_position_id=payload.job_position_id,
            level=payload.level,
            validate_industry=payload.industry_group_id is not None,
            validate_position=payload.job_position_id is not None,
            validate_level_policy=payload.job_position_id is not None,
        )
        job = Job(**payload.model_dump(), recruiter_id=user.id, status=JobStatus.PENDING)
        try:
            self.repository.add(job)
            self.notification_events.create_job_pending_review_admin_notifications(
                job.id,
                job.title,
                pending_source="create",
            )
            self.db.commit()
            self.db.refresh(job)
            return self._to_response(job)
        except Exception:
            self.db.rollback()
            raise

    def update_job(self, user: User, job_id: uuid.UUID, payload: JobUpdateRequest) -> RecruiterJobResponse:
        job = self._owned_or_404(job_id, user.id, self.repository)
        if job.status == JobStatus.CLOSED:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Closed jobs cannot be edited.")
        changes = payload.model_dump(exclude_unset=True)
        if not changes:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="Provide at least one editable field.")
        taxonomy_fields = {"industry_group_id", "job_position_id", "level"}.intersection(changes)
        if taxonomy_fields:
            new_position_id = changes.get("job_position_id", job.job_position_id)
            new_level = changes.get("level", job.level)
            self._validate_taxonomy_selection(
                industry_group_id=changes.get("industry_group_id", job.industry_group_id),
                job_position_id=new_position_id,
                level=new_level,
                validate_industry=(
                    "industry_group_id" in taxonomy_fields
                    and changes["industry_group_id"] is not None
                ),
                validate_position=(
                    "job_position_id" in taxonomy_fields
                    and changes["job_position_id"] is not None
                ),
                validate_level_policy=(
                    "job_position_id" in taxonomy_fields
                    or "level" in taxonomy_fields
                ),
            )
        effective_salary = {
            "salary_type": changes.get("salary_type", job.salary_type),
            "salary_min": changes.get("salary_min", job.salary_min),
            "salary_max": changes.get("salary_max", job.salary_max),
            "salary_fixed": changes.get("salary_fixed", job.salary_fixed),
        }
        try:
            validate_effective_salary(effective_salary)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
        try:
            for field, value in changes.items():
                setattr(job, field, value)
            # Any editable non-closed state returns to moderation.
            job.status = JobStatus.PENDING
            self.repository.flush(job)
            self.notification_events.create_job_pending_review_admin_notifications(
                job.id,
                job.title,
                pending_source="update",
            )
            self.db.commit()
            self.db.refresh(job)
            return self._to_response(job)
        except Exception:
            self.db.rollback()
            raise

    def delete_job(self, user: User, job_id: uuid.UUID) -> None:
        job = self._owned_or_404(job_id, user.id, self.repository)
        if job.status not in (JobStatus.PENDING, JobStatus.REJECTED):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only pending or rejected jobs can be deleted.")
        self.repository.delete(job)

    def close_job(self, user: User, job_id: uuid.UUID) -> RecruiterJobResponse:
        job = self._owned_or_404(job_id, user.id, self.repository)
        if job.status != JobStatus.APPROVED:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only approved jobs can be closed.")
        job.status = JobStatus.CLOSED
        return self._to_response(self.repository.save(job))

    def _validate_taxonomy_selection(
        self,
        *,
        industry_group_id: uuid.UUID | None,
        job_position_id: uuid.UUID | None,
        level: JobLevel | None = None,
        validate_industry: bool,
        validate_position: bool,
        validate_level_policy: bool = False,
    ) -> None:
        position = None
        if validate_industry:
            assert industry_group_id is not None
            industry = self.repository.get_industry_group(industry_group_id)
            if industry is None:
                self._taxonomy_error("JOB_TAXONOMY_NOT_FOUND", "industry_group_id", industry_group_id)
            if not industry.is_active:
                self._taxonomy_error("JOB_TAXONOMY_INACTIVE", "industry_group_id", industry_group_id)

        if validate_position:
            assert job_position_id is not None
            position = self.repository.get_job_position(job_position_id)
            if position is None:
                self._taxonomy_error("JOB_TAXONOMY_NOT_FOUND", "job_position_id", job_position_id)
            if not position.is_active:
                self._taxonomy_error("JOB_TAXONOMY_INACTIVE", "job_position_id", job_position_id)

        if (
            industry_group_id is not None
            and job_position_id is not None
            and not self.repository.position_belongs_to_industry(
                job_position_id, industry_group_id
            )
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail={
                    "code": "JOB_TAXONOMY_MISMATCH",
                    "industry_group_id": str(industry_group_id),
                    "job_position_id": str(job_position_id),
                },
            )

        if validate_level_policy and job_position_id is not None:
            if position is None:
                position = self.repository.get_job_position(job_position_id)
            if position is not None and position.allowed_levels:
                if level is None or level not in position.allowed_levels:
                    allowed_str = ", ".join(lvl.value for lvl in position.allowed_levels)
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                        detail={
                            "code": "JOB_LEVEL_NOT_ALLOWED",
                            "message": (
                                f"Cấp bậc '{level.value if level else 'chưa chọn'}' không phù hợp với vị trí '{position.display_name}'. "
                                f"Các cấp bậc được phép: {allowed_str}."
                            ),
                            "job_position_id": str(job_position_id),
                            "level": level.value if level else None,
                            "allowed_levels": [lvl.value for lvl in position.allowed_levels],
                        },
                    )

    @staticmethod
    def _taxonomy_error(code: str, field: str, value: uuid.UUID) -> None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": code, "field": field, "value": str(value)},
        )
