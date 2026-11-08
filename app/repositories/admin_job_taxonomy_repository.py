import uuid

from sqlalchemy import and_, distinct, func, or_
from sqlalchemy.orm import Session, selectinload

from app.models.cv_template_taxonomy import (
    CVIndustryGroup,
    CVJobPosition,
    cv_template_industries,
    cv_template_positions,
)
from app.models.job import Job, JobLevel


class AdminJobTaxonomyRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_industries(self) -> list[CVIndustryGroup]:
        return self.db.query(CVIndustryGroup).options(
            selectinload(CVIndustryGroup.positions)
        ).order_by(CVIndustryGroup.sort_order, CVIndustryGroup.display_name).all()

    def list_positions(self) -> list[CVJobPosition]:
        return self.db.query(CVJobPosition).options(
            selectinload(CVJobPosition.industry_groups)
        ).order_by(CVJobPosition.sort_order, CVJobPosition.display_name).all()

    def industry_usage(self) -> dict[uuid.UUID, int]:
        rows = self.db.query(
            cv_template_industries.c.industry_group_id,
            func.count(cv_template_industries.c.template_id),
        ).group_by(cv_template_industries.c.industry_group_id).all()
        return dict(rows)

    def position_usage(self) -> dict[uuid.UUID, int]:
        rows = self.db.query(
            cv_template_positions.c.job_position_id,
            func.count(cv_template_positions.c.template_id),
        ).group_by(cv_template_positions.c.job_position_id).all()
        return dict(rows)

    def get_industry(self, item_id: uuid.UUID) -> CVIndustryGroup | None:
        return self.db.get(CVIndustryGroup, item_id)

    def get_position(self, item_id: uuid.UUID) -> CVJobPosition | None:
        return self.db.query(CVJobPosition).options(
            selectinload(CVJobPosition.industry_groups)
        ).filter(CVJobPosition.id == item_id).first()

    def get_industry_by_code(self, code: str) -> CVIndustryGroup | None:
        return self.db.query(CVIndustryGroup).filter(CVIndustryGroup.code == code).first()

    def get_position_by_code(self, code: str) -> CVJobPosition | None:
        return self.db.query(CVJobPosition).filter(CVJobPosition.code == code).first()

    def get_industries_by_codes(self, codes: list[str]) -> list[CVIndustryGroup]:
        return self.db.query(CVIndustryGroup).filter(CVIndustryGroup.code.in_(codes)).all()

    def count_incompatible_jobs(self, position_id: uuid.UUID, allowed_levels: list[JobLevel]) -> int:
        if not allowed_levels:
            return 0
        return (
            self.db.query(func.count(Job.id))
            .filter(Job.job_position_id == position_id)
            .filter(or_(Job.level.is_(None), ~Job.level.in_(allowed_levels)))
            .scalar()
        ) or 0

    def incompatible_jobs_map(self, positions: list[CVJobPosition]) -> dict[uuid.UUID, int]:
        result: dict[uuid.UUID, int] = {}
        for pos in positions:
            if pos.allowed_levels:
                result[pos.id] = self.count_incompatible_jobs(pos.id, pos.allowed_levels)
            else:
                result[pos.id] = 0
        return result

    def get_job_taxonomy_stats(self) -> dict[str, int]:
        total_jobs = self.db.query(Job).count()
        mapped_jobs = (
            self.db.query(Job)
            .filter(
                Job.industry_group_id.isnot(None),
                Job.job_position_id.isnot(None),
            )
            .count()
        )
        unmapped_jobs = total_jobs - mapped_jobs

        inactive_reference_jobs = (
            self.db.query(func.count(distinct(Job.id)))
            .outerjoin(CVIndustryGroup, Job.industry_group_id == CVIndustryGroup.id)
            .outerjoin(CVJobPosition, Job.job_position_id == CVJobPosition.id)
            .filter(
                or_(
                    and_(Job.industry_group_id.isnot(None), CVIndustryGroup.is_active.is_(False)),
                    and_(Job.job_position_id.isnot(None), CVJobPosition.is_active.is_(False)),
                )
            )
            .scalar()
            or 0
        )
        return {
            "total_jobs": total_jobs,
            "mapped_jobs": mapped_jobs,
            "unmapped_jobs": unmapped_jobs,
            "inactive_reference_jobs": inactive_reference_jobs,
        }

    def save(self, item: CVIndustryGroup | CVJobPosition) -> None:
        self.db.add(item)
        self.db.commit()
        self.db.refresh(item)

