import uuid

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_role
from app.models.user import User, UserRole
from app.schemas.company_follow import (
    CompanyFollowRequest,
    CompanyFollowStatusResponse,
    FollowedCompanyListResponse,
)
from app.services.company_follow_service import CompanyFollowService


router = APIRouter(
    prefix="/candidate/followed-companies",
    tags=["Candidate Followed Companies"],
)


@router.get("", response_model=FollowedCompanyListResponse)
def list_followed_companies(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    current_user: User = Depends(require_role(UserRole.CANDIDATE)),
    db: Session = Depends(get_db),
):
    return CompanyFollowService(db).list_followed_companies(
        current_user,
        page,
        page_size,
    )


@router.get("/{company_id}", response_model=CompanyFollowStatusResponse)
def get_company_follow_status(
    company_id: uuid.UUID,
    current_user: User = Depends(require_role(UserRole.CANDIDATE)),
    db: Session = Depends(get_db),
):
    return CompanyFollowService(db).get_status(current_user, company_id)


@router.post("/{company_id}", response_model=CompanyFollowStatusResponse)
def follow_company(
    company_id: uuid.UUID,
    payload: CompanyFollowRequest | None = Body(default=None),
    current_user: User = Depends(require_role(UserRole.CANDIDATE)),
    db: Session = Depends(get_db),
):
    del payload
    return CompanyFollowService(db).follow(current_user, company_id)


@router.delete("/{company_id}", response_model=CompanyFollowStatusResponse)
def unfollow_company(
    company_id: uuid.UUID,
    current_user: User = Depends(require_role(UserRole.CANDIDATE)),
    db: Session = Depends(get_db),
):
    return CompanyFollowService(db).unfollow(current_user, company_id)
