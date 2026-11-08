import uuid

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.cv_template import CVTemplate
from app.models.cv_template_taxonomy import CVCandidateStyle, CVTemplateExperienceLevel, candidate_styles_from_stored
from app.repositories.cv_template_repository import CVTemplateRepository
from app.schemas.cv_template import CVTemplateCatalogResponse, CVTemplateTaxonomyResponse
from app.contracts.cv_renderer_ats import CVATSStatus, get_cv_renderer_ats_qualification


class CVTemplateService:
    def __init__(self, db: Session) -> None:
        self.repository = CVTemplateRepository(db)

    def list_active_templates(
        self,
        industry_group: str | None = None,
        job_position: str | None = None,
        experience_level: CVTemplateExperienceLevel | None = None,
        style: CVCandidateStyle | None = None,
        ats_status: CVATSStatus | None = None,
    ) -> CVTemplateCatalogResponse:
        if industry_group and self.repository.get_industry_by_code(industry_group) is None:
            self._invalid_filter("industry_group", industry_group)
        if job_position and self.repository.get_position_by_code(job_position) is None:
            self._invalid_filter("job_position", job_position)
        templates = self.repository.list_active(industry_group, job_position, experience_level, style, ats_status)
        return CVTemplateCatalogResponse(items=[self._to_public(template) for template in templates])

    def get_taxonomy(self) -> CVTemplateTaxonomyResponse:
        return CVTemplateTaxonomyResponse(
            industries=[
                {
                    "code": industry.code,
                    "display_name": industry.display_name,
                    "positions": [
                        {"code": position.code, "display_name": position.display_name}
                        for position in sorted(
                            (item for item in industry.positions if item.is_active),
                            key=lambda item: (item.sort_order, item.display_name),
                        )
                    ],
                }
                for industry in self.repository.list_taxonomy()
            ],
            experience_levels=list(CVTemplateExperienceLevel),
            styles=list(CVCandidateStyle),
        )

    @staticmethod
    def _to_public(template: CVTemplate) -> dict:
        ats = get_cv_renderer_ats_qualification(template.layout_key)
        return {
            "id": template.id, "code": template.code, "name": template.name, "description": template.description,
            "layout_key": template.layout_key, "theme_config": template.theme_config,
            "is_featured": template.is_featured, "sort_order": template.sort_order,
            "thumbnail_url": (f"/api/v1/cv-templates/{template.id}/thumbnail?v={int(template.updated_at.timestamp())}" if template.thumbnail_storage_key else template.thumbnail_url),
            "industries": [
                {"code": item.code, "display_name": item.display_name}
                for item in template.industry_groups
            ],
            "job_positions": [
                {"code": item.code, "display_name": item.display_name}
                for item in template.job_positions
            ],
            "experience_levels": [item.experience_level for item in template.experience_assignments],
            "styles": candidate_styles_from_stored([item.style for item in template.style_assignments]),
            "ats_status": ats.status,
            "qualification_version": ats.qualification_version,
        }

    @staticmethod
    def _invalid_filter(field: str, value: str) -> None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "INVALID_TEMPLATE_FILTER", "field": field, "value": value},
        )

    def require_active_template(self, template_id: uuid.UUID) -> CVTemplate:
        template = self.repository.get_active_by_id(template_id)
        if template is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="CV template does not exist or is inactive.",
            )
        return template
