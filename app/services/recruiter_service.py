import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.models.job import JobStatus
from app.models.recruiter_profile import RecruiterProfile
from app.models.user import User
from app.repositories.recruiter_repository import RecruiterRepository
from app.repositories.user_repository import UserRepository
from app.schemas.recruiter import RecruiterDashboardSummary, RecruiterProfileResponse, UpdateRecruiterProfileRequest
from app.services.cv_storage_service import CVFileValidationError, CVStorageService
from app.services.recruiter_profile_completion import missing_recruiter_profile_fields


class RecruiterService:
    def __init__(self, db: Session) -> None:
        self.recruiter_repo = RecruiterRepository(db)
        self.user_repo = UserRepository(db)
        self.storage = CVStorageService()

    def _get_or_create_profile(self, user: User) -> RecruiterProfile:
        profile = self.recruiter_repo.get_by_user_id(user.id)
        return profile if profile is not None else self.recruiter_repo.create(RecruiterProfile(user_id=user.id))

    @staticmethod
    def _response(user: User, profile: RecruiterProfile) -> RecruiterProfileResponse:
        missing_fields = missing_recruiter_profile_fields(user, profile)
        return RecruiterProfileResponse(
            id=user.id, company_id=profile.id, email=user.email, full_name=user.full_name, phone=user.phone,
            avatar_url=user.avatar_url,
            company_name=profile.company_name, company_website=profile.company_website,
            company_description=profile.company_description, company_address=profile.company_address,
            company_logo_url=profile.company_logo_url, industry=profile.industry,
            company_size=profile.company_size, profile_completed=not missing_fields,
            missing_required_fields=missing_fields,
            created_at=profile.created_at, updated_at=profile.updated_at,
        )

    def get_profile(self, user: User) -> RecruiterProfileResponse:
        return self._response(user, self._get_or_create_profile(user))

    def update_profile(self, user: User, payload: UpdateRecruiterProfileRequest) -> RecruiterProfileResponse:
        profile = self._get_or_create_profile(user)
        values = payload.model_dump(exclude_unset=True)
        user_fields = {key: values.pop(key) for key in ("full_name", "phone") if key in values}
        if user_fields:
            user_fields["updated_at"] = datetime.now(timezone.utc)
            user = self.user_repo.update(user, user_fields)
        if values:
            values["updated_at"] = datetime.now(timezone.utc)
            profile = self.recruiter_repo.update(profile, values)
        return self._response(user, profile)

    async def upload_company_logo(self, user: User, upload: UploadFile) -> RecruiterProfileResponse:
        profile = self._get_or_create_profile(user)
        try:
            await self.storage.store_company_logo(user.id, upload)
        except CVFileValidationError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc
        logo_url = f"/api/v1/recruiters/{user.id}/logo?v={uuid.uuid4().hex}"
        profile = self.recruiter_repo.update(
            profile,
            {"company_logo_url": logo_url, "updated_at": datetime.now(timezone.utc)},
        )
        return self._response(user, profile)

    def delete_company_logo(self, user: User) -> RecruiterProfileResponse:
        profile = self._get_or_create_profile(user)
        profile = self.recruiter_repo.update(
            profile,
            {"company_logo_url": None, "updated_at": datetime.now(timezone.utc)},
        )
        self.storage.delete_company_logo(user.id)
        return self._response(user, profile)

    def get_company_logo_path(self, recruiter_id: uuid.UUID):
        profile = self.recruiter_repo.get_by_user_id(recruiter_id)
        if profile is None or not profile.company_logo_url:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company logo not found.")
        try:
            return self.storage.get_company_logo_path(recruiter_id)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company logo not found.") from exc

    def dashboard_summary(self, user: User) -> RecruiterDashboardSummary:
        counts = self.recruiter_repo.job_counts(user.id)
        return RecruiterDashboardSummary(
            total_jobs=sum(counts.values()), pending_jobs=counts.get(JobStatus.PENDING, 0),
            approved_jobs=counts.get(JobStatus.APPROVED, 0), rejected_jobs=counts.get(JobStatus.REJECTED, 0),
            closed_jobs=counts.get(JobStatus.CLOSED, 0),
        )
