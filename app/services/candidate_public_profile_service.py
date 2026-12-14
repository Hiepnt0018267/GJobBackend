from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.candidate_public_profile import CandidatePublicProfile
from app.models.cv import CV
from app.models.user import User
from app.repositories.candidate_public_profile_repository import (
    CandidatePublicProfileRepository,
)
from app.schemas.candidate_public_profile import (
    CandidatePublicProfileResponse,
    CandidatePublicProfileUpdateRequest,
    PublicCVSummaryResponse,
)


def extract_cv_skill_names(cv: CV | None, *, limit: int | None = None) -> list[str]:
    if cv is None or not isinstance(cv.skills, list):
        return []
    result: list[str] = []
    seen: set[str] = set()
    for item in cv.skills:
        name: Any = item.get("name") if isinstance(item, dict) else item
        if not isinstance(name, str):
            continue
        cleaned = " ".join(name.split()).strip()
        if not cleaned:
            continue
        key = cleaned.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(cleaned)
        if limit is not None and len(result) >= limit:
            break
    return result


class CandidatePublicProfileService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = CandidatePublicProfileRepository(db)

    @staticmethod
    def _to_cv_summary(cv: CV | None) -> PublicCVSummaryResponse | None:
        if cv is None:
            return None
        return PublicCVSummaryResponse(
            id=cv.id,
            title=cv.title,
            source_type=cv.source_type,
            original_filename=cv.original_filename,
            updated_at=cv.updated_at,
            skills_preview=extract_cv_skill_names(cv, limit=12),
        )

    @classmethod
    def _to_response(
        cls, profile: CandidatePublicProfile | None
    ) -> CandidatePublicProfileResponse:
        if profile is None:
            return CandidatePublicProfileResponse()
        cv = profile.public_cv
        return CandidatePublicProfileResponse(
            is_public=profile.is_public,
            headline=profile.headline,
            industry_group_id=profile.industry_group_id,
            industry_group_name=(
                profile.industry_group.display_name
                if profile.industry_group is not None
                else None
            ),
            job_level=profile.job_level,
            experience_years=profile.experience_years,
            desired_location=profile.desired_location,
            work_mode=profile.work_mode,
            skills=list(profile.skills or []),
            summary=profile.summary,
            public_cv_id=profile.public_cv_id if cv is not None else None,
            public_cv=cls._to_cv_summary(cv),
            published_at=profile.published_at,
            updated_at=profile.updated_at,
        )

    def get_profile(self, current_user: User) -> CandidatePublicProfileResponse:
        profile = self.repo.get_by_user_id(current_user.id)
        return self._to_response(profile)

    def update_profile(
        self,
        current_user: User,
        payload: CandidatePublicProfileUpdateRequest,
    ) -> CandidatePublicProfileResponse:
        if payload.industry_group_id is not None:
            industry = self.repo.get_active_industry_group(payload.industry_group_id)
            if industry is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Nhóm ngành nghề không tồn tại hoặc đã ngừng hoạt động.",
                )

        selected_cv: CV | None = None
        if payload.public_cv_id is not None:
            selected_cv = self.repo.get_candidate_cv(
                current_user.id, payload.public_cv_id
            )
            if selected_cv is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Không tìm thấy CV thuộc tài khoản của bạn.",
                )

        profile = self.repo.get_by_user_id(current_user.id)
        was_public = bool(profile.is_public) if profile is not None else False
        now = datetime.now(timezone.utc)

        if profile is None:
            profile = CandidatePublicProfile(user_id=current_user.id)

        profile.is_public = payload.is_public
        profile.headline = payload.headline
        profile.industry_group_id = payload.industry_group_id
        profile.job_level = payload.job_level
        profile.experience_years = payload.experience_years
        profile.desired_location = payload.desired_location
        profile.work_mode = payload.work_mode
        profile.skills = list(payload.skills)
        profile.summary = payload.summary
        profile.public_cv_id = selected_cv.id if selected_cv is not None else None
        profile.updated_at = now

        if payload.is_public and (not was_public or profile.published_at is None):
            profile.published_at = now

        saved = self.repo.save(profile)
        return self._to_response(saved)
