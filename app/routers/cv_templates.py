import uuid

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.cv_template_taxonomy import CVCandidateStyle, CVTemplateExperienceLevel
from app.schemas.cv_template import CVTemplateCatalogResponse, CVTemplateTaxonomyResponse
from app.services.admin_cv_template_service import AdminCVTemplateService
from app.services.cv_template_service import CVTemplateService
from app.contracts.cv_renderer_ats import CVATSStatus


router = APIRouter(prefix="/cv-templates", tags=["CV Templates"])
taxonomy_router = APIRouter(prefix="/cv-template-taxonomy", tags=["CV Templates"])


@router.get("", response_model=CVTemplateCatalogResponse, summary="List active CV templates")
def list_active_cv_templates(
    industry_group: str | None = Query(default=None, max_length=64),
    job_position: str | None = Query(default=None, max_length=64),
    experience_level: CVTemplateExperienceLevel | None = Query(default=None),
    style: CVCandidateStyle | None = Query(default=None),
    ats_status: CVATSStatus | None = Query(default=None),
    db: Session = Depends(get_db),
):
    return CVTemplateService(db).list_active_templates(
        industry_group, job_position, experience_level, style, ats_status
    )


@taxonomy_router.get("", response_model=CVTemplateTaxonomyResponse, summary="Read CV template filter taxonomy")
def get_cv_template_taxonomy(db: Session = Depends(get_db)):
    return CVTemplateService(db).get_taxonomy()


@router.get("/{template_id}/thumbnail", summary="Read a CV template thumbnail")
def get_template_thumbnail(template_id: uuid.UUID, db: Session = Depends(get_db)):
    return FileResponse(AdminCVTemplateService(db).get_thumbnail_path(template_id), media_type="image/webp", headers={"Cache-Control": "no-store"})
