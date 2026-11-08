import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.public_company import (
    CompanyJobSort,
    PublicCompanyDetailResponse,
    PublicCompanyJobListResponse,
)
from app.services.public_company_service import PublicCompanyService


router = APIRouter(prefix="/companies", tags=["Public Companies"])


@router.get("/{company_id}", response_model=PublicCompanyDetailResponse)
def get_public_company(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    return PublicCompanyService(db).get_company(company_id)


@router.get(
    "/{company_id}/jobs",
    response_model=PublicCompanyJobListResponse,
)
def list_public_company_jobs(
    company_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    sort: CompanyJobSort = Query(default=CompanyJobSort.newest),
    db: Session = Depends(get_db),
):
    return PublicCompanyService(db).list_company_jobs(
        company_id,
        page,
        page_size,
        sort,
    )
