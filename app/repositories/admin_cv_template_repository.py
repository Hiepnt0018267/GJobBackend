import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.cv_presentation import CVPresentation
from app.models.cv_template import CVTemplate, CVTemplateLayoutKey
from app.models.cv_template_taxonomy import (
    CANDIDATE_STYLE_TO_STORED,
    CVCandidateStyle,
    CVIndustryGroup,
    CVJobPosition,
    CVTemplateStyleAssignment,
)


class AdminCVTemplateRepository:
    """Database access for the admin CV-template catalog only."""

    def __init__(self, db: Session) -> None:
        self.db = db

    @staticmethod
    def _usage_count_column():
        return (
            select(func.count(CVPresentation.cv_id))
            .where(CVPresentation.template_id == CVTemplate.id)
            .correlate(CVTemplate)
            .scalar_subquery()
            .label("usage_count")
        )

    def list_templates(
        self,
        search: str | None,
        is_active: bool | None,
        is_featured: bool | None,
        style: CVCandidateStyle | None,
        layout_key: CVTemplateLayoutKey | None,
        ats_layout_keys: tuple[str, ...] | None,
        page: int,
        page_size: int,
        industry_group: str | None = None,
    ) -> tuple[list[tuple[CVTemplate, int]], int]:
        base_query = self.db.query(CVTemplate).options(
            selectinload(CVTemplate.industry_groups),
            selectinload(CVTemplate.job_positions),
            selectinload(CVTemplate.experience_assignments),
            selectinload(CVTemplate.style_assignments),
        ).filter(CVTemplate.is_deleted.is_(False))
        if search:
            search_pattern = f"%{search}%"
            base_query = base_query.filter(
                or_(
                    CVTemplate.code.ilike(search_pattern),
                    CVTemplate.name.ilike(search_pattern),
                    CVTemplate.description.ilike(search_pattern),
                )
            )
        if is_active is not None:
            base_query = base_query.filter(CVTemplate.is_active.is_(is_active))
        if is_featured is not None:
            base_query = base_query.filter(CVTemplate.is_featured.is_(is_featured))
        if style is not None:
            base_query = base_query.filter(
                CVTemplate.style_assignments.any(
                    CVTemplateStyleAssignment.style.in_(CANDIDATE_STYLE_TO_STORED[style])
                )
            )
        if layout_key is not None:
            base_query = base_query.filter(CVTemplate.layout_key == layout_key)
        if ats_layout_keys is not None:
            base_query = base_query.filter(CVTemplate.layout_key.in_(ats_layout_keys))
        if industry_group:
            base_query = base_query.filter(
                CVTemplate.industry_groups.any(CVIndustryGroup.code == industry_group)
            )

        total = base_query.count()
        usage_count = self._usage_count_column()
        items = (
            base_query.with_entities(CVTemplate, usage_count)
            .order_by(
                CVTemplate.is_featured.desc(),
                CVTemplate.sort_order.asc(),
                CVTemplate.created_at.asc(),
                CVTemplate.id.asc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return items, total

    def get_template_with_usage(self, template_id: uuid.UUID) -> tuple[CVTemplate, int] | None:
        usage_count = self._usage_count_column()
        return (
            self.db.query(CVTemplate, usage_count)
            .options(
                selectinload(CVTemplate.industry_groups),
                selectinload(CVTemplate.job_positions).selectinload(CVJobPosition.industry_groups),
                selectinload(CVTemplate.experience_assignments),
                selectinload(CVTemplate.style_assignments),
            )
            .filter(CVTemplate.id == template_id, CVTemplate.is_deleted.is_(False))
            .first()
        )

    def get_by_code(self, code: str) -> CVTemplate | None:
        return self.db.query(CVTemplate).filter(CVTemplate.code == code).first()

    def get_industries(self, codes: list[str]) -> list[CVIndustryGroup]:
        if not codes:
            return []
        return self.db.query(CVIndustryGroup).filter(CVIndustryGroup.code.in_(codes)).all()

    def get_positions(self, codes: list[str]) -> list[CVJobPosition]:
        if not codes:
            return []
        return (
            self.db.query(CVJobPosition)
            .options(selectinload(CVJobPosition.industry_groups))
            .filter(CVJobPosition.code.in_(codes))
            .all()
        )

    def create(self, template: CVTemplate) -> CVTemplate:
        self.db.add(template)
        self.db.flush()
        self.db.refresh(template)
        return template

    def update_metadata(self, template: CVTemplate, fields: dict[str, object]) -> CVTemplate:
        for field, value in fields.items():
            setattr(template, field, value)
        self.db.flush()
        self.db.refresh(template)
        return template

    def archive(self, template: CVTemplate) -> None:
        template.is_deleted = True
        template.is_active = False
        template.is_featured = False
        self.db.flush()

    def transition_active_status(
        self,
        template_id: uuid.UUID,
        *,
        expected_current_status: bool,
        target_status: bool,
        clear_featured: bool = False,
    ) -> bool:
        values: dict[object, object] = {
            CVTemplate.is_active: target_status,
            CVTemplate.updated_at: func.now(),
        }
        if clear_featured:
            values[CVTemplate.is_featured] = False
        affected_rows = (
            self.db.query(CVTemplate)
            .filter(CVTemplate.id == template_id, CVTemplate.is_deleted.is_(False), CVTemplate.is_active.is_(expected_current_status))
            .update(values, synchronize_session=False)
        )
        if affected_rows == 0:
            return False
        return True

    def transition_featured_status(
        self,
        template_id: uuid.UUID,
        *,
        expected_current_status: bool,
        target_status: bool,
    ) -> bool:
        affected_rows = (
            self.db.query(CVTemplate)
            .filter(
                CVTemplate.id == template_id,
                CVTemplate.is_deleted.is_(False),
                CVTemplate.is_active.is_(True),
                CVTemplate.is_featured.is_(expected_current_status),
            )
            .update(
                {CVTemplate.is_featured: target_status, CVTemplate.updated_at: func.now()},
                synchronize_session=False,
            )
        )
        if affected_rows == 0:
            return False
        return True

    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()
