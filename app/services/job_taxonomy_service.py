from sqlalchemy.orm import Session

from app.repositories.job_taxonomy_repository import JobTaxonomyRepository
from app.schemas.job_taxonomy import JobTaxonomyResponse


class JobTaxonomyService:
    def __init__(self, db: Session) -> None:
        self.repository = JobTaxonomyRepository(db)

    def list_active_taxonomy(self) -> JobTaxonomyResponse:
        return JobTaxonomyResponse(
            industries=[
                {
                    "id": industry.id,
                    "code": industry.code,
                    "display_name": industry.display_name,
                    "positions": [
                        {
                            "id": position.id,
                            "code": position.code,
                            "display_name": position.display_name,
                            "allowed_levels": position.allowed_levels,
                            "default_level": position.default_level,
                        }
                        for position in sorted(
                            (
                                item
                                for item in industry.positions
                                if item.is_active
                            ),
                            key=lambda item: (item.sort_order, item.display_name),
                        )
                    ],
                }
                for industry in self.repository.list_active_industries()
            ]
        )
