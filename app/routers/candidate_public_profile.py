from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_role
from app.models.user import User, UserRole
from app.schemas.candidate_public_profile import (
    CandidatePublicProfileResponse,
    CandidatePublicProfileUpdateRequest,
)
from app.services.candidate_public_profile_service import CandidatePublicProfileService
from app.services.ranking_precompute import precompute_entity


router = APIRouter(
    prefix="/candidate/public-profile",
    tags=["Candidate Public Profile"],
)


@router.get(
    "",
    response_model=CandidatePublicProfileResponse,
    summary="Get current candidate's public job-seeking profile",
)
def get_my_public_profile(
    current_user: User = Depends(require_role(UserRole.CANDIDATE)),
    db: Session = Depends(get_db),
):
    return CandidatePublicProfileService(db).get_profile(current_user)


@router.put(
    "",
    response_model=CandidatePublicProfileResponse,
    summary="Update current candidate's public job-seeking profile",
)
def update_my_public_profile(
    payload: CandidatePublicProfileUpdateRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_role(UserRole.CANDIDATE)),
    db: Session = Depends(get_db),
):
    result = CandidatePublicProfileService(db).update_profile(current_user, payload)
    if result.is_public and result.public_cv_id is not None:
        background_tasks.add_task(precompute_entity, "cv", result.public_cv_id)
    return result
