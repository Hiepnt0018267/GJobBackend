import uuid

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.cv_template_taxonomy import (
    CVIndustryGroup,
    CVJobPosition,
    CVJobPositionAllowedLevel,
)
from app.models.job import JobLevel
from app.repositories.admin_job_taxonomy_repository import AdminJobTaxonomyRepository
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


class AdminJobTaxonomyService:
    def __init__(self, db: Session) -> None:
        self.repository = AdminJobTaxonomyRepository(db)

    def list_taxonomy(self) -> AdminJobTaxonomyResponse:
        industry_usage = self.repository.industry_usage()
        position_usage = self.repository.position_usage()
        industries = self.repository.list_industries()
        positions = self.repository.list_positions()
        incompatible_map = self.repository.incompatible_jobs_map(positions)
        job_stats = self.get_job_stats()
        return AdminJobTaxonomyResponse(
            industries=[
                AdminTaxonomyIndustryResponse(
                    id=item.id,
                    code=item.code,
                    display_name=item.display_name,
                    is_active=item.is_active,
                    sort_order=item.sort_order,
                    position_count=len(item.positions),
                    template_usage_count=industry_usage.get(item.id, 0),
                )
                for item in industries
            ],
            positions=[
                self._position_response(
                    item,
                    position_usage.get(item.id, 0),
                    incompatible_jobs_count=incompatible_map.get(item.id, 0),
                )
                for item in positions
            ],
            job_stats=job_stats,
        )

    def get_job_stats(self) -> AdminTaxonomyJobStats:
        stats = self.repository.get_job_taxonomy_stats()
        return AdminTaxonomyJobStats(**stats)

    def create_industry(self, payload: AdminTaxonomyIndustryCreate) -> AdminTaxonomyIndustryResponse:
        self._ensure_code_available(payload.code)
        item = CVIndustryGroup(**payload.model_dump(), is_active=True)
        self.repository.save(item)
        return AdminTaxonomyIndustryResponse(
            id=item.id, code=item.code, display_name=item.display_name,
            is_active=item.is_active, sort_order=item.sort_order,
            position_count=0, template_usage_count=0,
        )

    def update_industry(
        self, item_id: uuid.UUID, payload: AdminTaxonomyIndustryUpdate
    ) -> AdminTaxonomyIndustryResponse:
        item = self.repository.get_industry(item_id)
        if item is None:
            self._not_found("industry")
        for key, value in payload.model_dump(exclude_unset=True).items():
            setattr(item, key, value)
        self.repository.save(item)
        usage = self.repository.industry_usage().get(item.id, 0)
        return AdminTaxonomyIndustryResponse(
            id=item.id, code=item.code, display_name=item.display_name,
            is_active=item.is_active, sort_order=item.sort_order,
            position_count=len(item.positions), template_usage_count=usage,
        )

    def create_position(self, payload: AdminTaxonomyPositionCreate) -> AdminTaxonomyPositionResponse:
        self._ensure_level_policy(payload.allowed_levels)
        self._ensure_code_available(payload.code)
        industries = self._resolve_industries(payload.industry_codes)
        values = payload.model_dump(exclude={"industry_codes", "allowed_levels"})
        item = CVJobPosition(**values, is_active=True, industry_groups=industries)
        if payload.allowed_levels:
            item.allowed_level_assignments = [
                CVJobPositionAllowedLevel(level=lvl) for lvl in payload.allowed_levels
            ]
        self.repository.save(item)
        return self._position_response(item, 0, incompatible_jobs_count=0)

    def update_position(
        self, item_id: uuid.UUID, payload: AdminTaxonomyPositionUpdate
    ) -> AdminTaxonomyPositionResponse:
        item = self.repository.get_position(item_id)
        if item is None:
            self._not_found("position")
        values = payload.model_dump(exclude_unset=True)
        industry_codes = values.pop("industry_codes", None)
        allowed_levels = values.pop("allowed_levels", None)

        if allowed_levels is not None:
            self._ensure_level_policy(allowed_levels)

        effective_allowed = (
            allowed_levels
            if allowed_levels is not None
            else item.allowed_levels
        )
        effective_default = (
            values.get("default_level", item.default_level)
            if "default_level" in values
            else item.default_level
        )
        if effective_default is not None:
            if not effective_allowed:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail={
                        "code": "INVALID_DEFAULT_LEVEL",
                        "message": "Cấp bậc mặc định không thể thiết lập khi danh sách cấp bậc cho phép đang trống.",
                    },
                )
            if effective_default not in effective_allowed:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail={
                        "code": "INVALID_DEFAULT_LEVEL",
                        "message": "Cấp bậc mặc định phải thuộc danh sách các cấp bậc được phép.",
                        "default_level": effective_default.value,
                        "allowed_levels": [lvl.value for lvl in effective_allowed],
                    },
                )

        for key, value in values.items():
            setattr(item, key, value)
        if industry_codes is not None:
            item.industry_groups = self._resolve_industries(industry_codes)
        if allowed_levels is not None:
            item.allowed_level_assignments = [
                CVJobPositionAllowedLevel(level=lvl) for lvl in allowed_levels
            ]
            if not allowed_levels:
                item.default_level = None

        self.repository.save(item)
        usage = self.repository.position_usage().get(item.id, 0)
        incompatible = self.repository.count_incompatible_jobs(item.id, item.allowed_levels)
        return self._position_response(item, usage, incompatible_jobs_count=incompatible)

    def _ensure_code_available(self, code: str) -> None:
        if self.repository.get_industry_by_code(code) or self.repository.get_position_by_code(code):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={"code": "TAXONOMY_CODE_EXISTS", "value": code},
            )

    @staticmethod
    def _ensure_level_policy(allowed_levels: list[JobLevel]) -> None:
        if allowed_levels:
            return
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "code": "POSITION_LEVEL_POLICY_REQUIRED",
                "message": (
                    "Vị trí phải có ít nhất một cấp bậc được phép. "
                    "Nếu vị trí phù hợp với mọi cấp bậc, hãy gửi đầy đủ danh sách cấp bậc."
                ),
            },
        )

    def _resolve_industries(self, codes: list[str]) -> list[CVIndustryGroup]:
        industries = self.repository.get_industries_by_codes(codes)
        found = {item.code for item in industries}
        missing = sorted(set(codes) - found)
        if missing:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail={"code": "UNKNOWN_INDUSTRY", "industry_codes": missing},
            )
        return sorted(industries, key=lambda item: item.code)

    @staticmethod
    def _position_response(
        item: CVJobPosition, usage: int, incompatible_jobs_count: int = 0
    ) -> AdminTaxonomyPositionResponse:
        return AdminTaxonomyPositionResponse(
            id=item.id,
            code=item.code,
            display_name=item.display_name,
            is_active=item.is_active,
            sort_order=item.sort_order,
            industry_codes=sorted(value.code for value in item.industry_groups),
            template_usage_count=usage,
            allowed_levels=item.allowed_levels,
            default_level=item.default_level,
            incompatible_jobs_count=incompatible_jobs_count,
        )

    @staticmethod
    def _not_found(kind: str) -> None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "TAXONOMY_NOT_FOUND", "kind": kind},
        )
