from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.job_taxonomy import JobTaxonomyResponse
from app.services.job_taxonomy_service import JobTaxonomyService


router = APIRouter(prefix="/job-taxonomy", tags=["Job Taxonomy"])


@router.get(
    "",
    response_model=JobTaxonomyResponse,
    summary="Read active job industries and positions",
)
def list_active_job_taxonomy(db: Session = Depends(get_db)):
    return JobTaxonomyService(db).list_active_taxonomy()
