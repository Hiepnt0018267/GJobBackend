import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_role
from app.models.user import User, UserRole
from app.schemas.admin_job_taxonomy import (
    AdminJobTaxonomyResponse,
    AdminTaxonomyIndustryCreate,
    AdminTaxonomyIndustryResponse,
    AdminTaxonomyIndustryUpdate,
    AdminTaxonomyJobStats,
    AdminTaxonomyPositionCreate,
    AdminTaxonomyPositionResponse,
    AdminTaxonomyPositionUpdate,
)
from app.services.admin_job_taxonomy_service import AdminJobTaxonomyService


router = APIRouter(prefix="/admin/job-taxonomy", tags=["Admin Job Taxonomy"])


@router.get("", response_model=AdminJobTaxonomyResponse)
def list_taxonomy(
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return AdminJobTaxonomyService(db).list_taxonomy()


@router.get("/stats", response_model=AdminTaxonomyJobStats)
def get_taxonomy_job_stats(
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return AdminJobTaxonomyService(db).get_job_stats()


@router.post("/industries", response_model=AdminTaxonomyIndustryResponse, status_code=status.HTTP_201_CREATED)
def create_industry(
    payload: AdminTaxonomyIndustryCreate,
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return AdminJobTaxonomyService(db).create_industry(payload)


@router.patch("/industries/{item_id}", response_model=AdminTaxonomyIndustryResponse)
def update_industry(
    item_id: uuid.UUID,
    payload: AdminTaxonomyIndustryUpdate,
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return AdminJobTaxonomyService(db).update_industry(item_id, payload)


@router.post("/positions", response_model=AdminTaxonomyPositionResponse, status_code=status.HTTP_201_CREATED)
def create_position(
    payload: AdminTaxonomyPositionCreate,
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return AdminJobTaxonomyService(db).create_position(payload)


@router.patch("/positions/{item_id}", response_model=AdminTaxonomyPositionResponse)
def update_position(
    item_id: uuid.UUID,
    payload: AdminTaxonomyPositionUpdate,
    current_user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    return AdminJobTaxonomyService(db).update_position(item_id, payload)


