import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_role
from app.models.user import User, UserRole
from app.schemas.recruiter_talent import (
    RecruiterTalentDetailResponse,
    RecruiterTalentListResponse,
    TalentExperienceBand,
    TalentSortBy,
)
from app.schemas.subscription import RecruiterFeature
from app.services.recruiter_entitlement_service import RecruiterEntitlementService
from app.services.recruiter_talent_service import RecruiterTalentService


router = APIRouter(prefix="/recruiter/talents", tags=["Recruiter Talents"])


def _require_talent_feature(
    current_user: User = Depends(require_role(UserRole.RECRUITER)),
    db: Session = Depends(get_db),
) -> User:
    RecruiterEntitlementService(db).require_feature(
        current_user, RecruiterFeature.TALENT_SEARCH_CONNECT
    )
    return current_user


@router.get(
    "",
    response_model=RecruiterTalentListResponse,
    summary="Search public candidate CVs with accent-insensitive matching (Paid plans only)",
)
def list_public_talents(
    search: Optional[str] = Query(default=None, max_length=160),
    experience_band: Optional[TalentExperienceBand] = Query(default=None),
    skills: Optional[list[str]] = Query(default=None),
    skill: Optional[str] = Query(default=None, max_length=64),
    location: Optional[str] = Query(default=None, max_length=160),
    education: Optional[str] = Query(default=None, max_length=160),
    language_or_cert: Optional[str] = Query(default=None, max_length=160),
    company: Optional[str] = Query(default=None, max_length=160),
    exclude_keywords: Optional[list[str]] = Query(default=None),
    sort_by: TalentSortBy = Query(default=TalentSortBy.updated_desc),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    current_user: User = Depends(_require_talent_feature),
    db: Session = Depends(get_db),
):
    del current_user
    combined_skills = list(skills or [])
    if skill and skill.strip():
        combined_skills.append(skill.strip())
    return RecruiterTalentService(db).list_talents(
        search=search,
        experience_band=experience_band,
        skills=combined_skills or None,
        location=location,
        education=education,
        language_or_cert=language_or_cert,
        company=company,
        exclude_keywords=exclude_keywords,
        sort_by=sort_by,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/{candidate_id}",
    response_model=RecruiterTalentDetailResponse,
    summary="View a public candidate CV and sanitized profile (Paid plans only)",
)
def get_public_talent_detail(
    candidate_id: uuid.UUID,
    current_user: User = Depends(_require_talent_feature),
    db: Session = Depends(get_db),
):
    del current_user
    return RecruiterTalentService(db).get_talent_detail(candidate_id)


@router.get(
    "/{candidate_id}/cv-file",
    summary="Download the uploaded public CV file of a public candidate (Paid plans only)",
)
def download_public_talent_cv_file(
    candidate_id: uuid.UUID,
    current_user: User = Depends(_require_talent_feature),
    db: Session = Depends(get_db),
):
    del current_user
    cv, file_path = RecruiterTalentService(db).get_public_cv_file(candidate_id)
    return FileResponse(
        file_path,
        media_type=cv.mime_type,
        filename=cv.original_filename,
        content_disposition_type="inline",
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
