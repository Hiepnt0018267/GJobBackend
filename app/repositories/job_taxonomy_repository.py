from sqlalchemy.orm import Session, selectinload

from app.models.cv_template_taxonomy import CVIndustryGroup


class JobTaxonomyRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_active_industries(self) -> list[CVIndustryGroup]:
        return (
            self.db.query(CVIndustryGroup)
            .options(selectinload(CVIndustryGroup.positions))
            .filter(CVIndustryGroup.is_active.is_(True))
            .order_by(CVIndustryGroup.sort_order, CVIndustryGroup.display_name)
            .all()
        )
