import uuid

from sqlalchemy.orm import Session, selectinload

from app.models.cv_template import CVTemplate
from app.models.cv_template_taxonomy import (
    CANDIDATE_STYLE_TO_STORED,
    CVCandidateStyle,
    CVIndustryGroup,
    CVJobPosition,
    CVTemplateExperienceAssignment,
    CVTemplateExperienceLevel,
    CVTemplateStyleAssignment,
)
from app.contracts.cv_renderer_ats import CVATSStatus, cv_renderer_layout_keys_for_status


class CVTemplateRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_active(
        self,
        industry_group: str | None = None,
        job_position: str | None = None,
        experience_level: CVTemplateExperienceLevel | None = None,
        style: CVCandidateStyle | None = None,
        ats_status: CVATSStatus | None = None,
    ) -> list[CVTemplate]:
        query = (
            self.db.query(CVTemplate)
            .options(
                selectinload(CVTemplate.industry_groups),
                selectinload(CVTemplate.job_positions),
                selectinload(CVTemplate.experience_assignments),
                selectinload(CVTemplate.style_assignments),
            )
            .filter(CVTemplate.is_active.is_(True), CVTemplate.is_deleted.is_(False))
        )
        if industry_group:
            query = query.filter(CVTemplate.industry_groups.any(CVIndustryGroup.code == industry_group))
        if job_position:
            query = query.filter(CVTemplate.job_positions.any(CVJobPosition.code == job_position))
        if experience_level:
            query = query.filter(CVTemplate.experience_assignments.any(
                CVTemplateExperienceAssignment.experience_level == experience_level
            ))
        if style:
            query = query.filter(CVTemplate.style_assignments.any(
                CVTemplateStyleAssignment.style.in_(CANDIDATE_STYLE_TO_STORED[style])
            ))
        if ats_status:
            layout_keys = cv_renderer_layout_keys_for_status(ats_status)
            query = query.filter(CVTemplate.layout_key.in_(layout_keys))
        return query.order_by(
                CVTemplate.is_featured.desc(),
                CVTemplate.sort_order.asc(),
                CVTemplate.created_at.asc(),
                CVTemplate.id.asc(),
            ).all()

    def get_industry_by_code(self, code: str) -> CVIndustryGroup | None:
        return self.db.query(CVIndustryGroup).filter(
            CVIndustryGroup.code == code, CVIndustryGroup.is_active.is_(True)
        ).first()

    def get_position_by_code(self, code: str) -> CVJobPosition | None:
        return self.db.query(CVJobPosition).filter(
            CVJobPosition.code == code, CVJobPosition.is_active.is_(True)
        ).first()

    def list_taxonomy(self) -> list[CVIndustryGroup]:
        return (
            self.db.query(CVIndustryGroup)
            .options(selectinload(CVIndustryGroup.positions))
            .filter(CVIndustryGroup.is_active.is_(True))
            .order_by(CVIndustryGroup.sort_order.asc(), CVIndustryGroup.display_name.asc())
            .all()
        )

    def get_by_id(self, template_id: uuid.UUID) -> CVTemplate | None:
        return self.db.query(CVTemplate).filter(CVTemplate.id == template_id).first()

    def get_active_by_id(self, template_id: uuid.UUID) -> CVTemplate | None:
        return (
            self.db.query(CVTemplate)
            .filter(CVTemplate.id == template_id, CVTemplate.is_active.is_(True), CVTemplate.is_deleted.is_(False))
            .first()
        )
