import re
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.job import JobLevel


_CODE_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]{1,63}$")


def _clean_code(value: str) -> str:
    normalized = re.sub(r"\s+", "_", value.strip().upper())
    if not _CODE_PATTERN.fullmatch(normalized):
        raise ValueError("code must contain only uppercase letters, numbers, and underscores")
    return normalized


def _clean_name(value: str) -> str:
    normalized = " ".join(value.split())
    if not normalized:
        raise ValueError("display_name must not be blank")
    return normalized


class AdminTaxonomyIndustryCreate(BaseModel):
    code: str = Field(min_length=2, max_length=64)
    display_name: str = Field(min_length=1, max_length=255)
    sort_order: int = Field(default=0, ge=0, le=100000)

    model_config = ConfigDict(extra="forbid")
    _normalize_code = field_validator("code", mode="before")(_clean_code)
    _normalize_name = field_validator("display_name", mode="before")(_clean_name)


class AdminTaxonomyIndustryUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=255)
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=100000)

    model_config = ConfigDict(extra="forbid")
    _normalize_name = field_validator("display_name", mode="before")(
        lambda value: None if value is None else _clean_name(value)
    )


class AdminTaxonomyPositionCreate(AdminTaxonomyIndustryCreate):
    industry_codes: list[str] = Field(min_length=1)
    allowed_levels: list[JobLevel] = Field(default_factory=list)
    default_level: JobLevel | None = None

    @field_validator("industry_codes", mode="before")
    @classmethod
    def normalize_industries(cls, value: list[str]) -> list[str]:
        normalized = [_clean_code(item) for item in value]
        if len(set(normalized)) != len(normalized):
            raise ValueError("industry_codes must not contain duplicates")
        return normalized

    @field_validator("allowed_levels", mode="before")
    @classmethod
    def normalize_allowed_levels(cls, value: list[object] | None) -> list[JobLevel]:
        if not value:
            return []
        levels = [item if isinstance(item, JobLevel) else JobLevel(str(item)) for item in value]
        if len(set(levels)) != len(levels):
            raise ValueError("allowed_levels must not contain duplicates")
        return levels

    @model_validator(mode="after")
    def validate_default_level(self) -> "AdminTaxonomyPositionCreate":
        if self.default_level is not None:
            if not self.allowed_levels:
                raise ValueError("default_level cannot be set when allowed_levels is empty")
            if self.default_level not in self.allowed_levels:
                raise ValueError("default_level must belong to allowed_levels")
        return self


class AdminTaxonomyPositionUpdate(AdminTaxonomyIndustryUpdate):
    industry_codes: list[str] | None = Field(default=None, min_length=1)
    allowed_levels: list[JobLevel] | None = None
    default_level: JobLevel | None = None

    @field_validator("industry_codes", mode="before")
    @classmethod
    def normalize_industries(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        normalized = [_clean_code(item) for item in value]
        if len(set(normalized)) != len(normalized):
            raise ValueError("industry_codes must not contain duplicates")
        return normalized

    @field_validator("allowed_levels", mode="before")
    @classmethod
    def normalize_allowed_levels(cls, value: list[object] | None) -> list[JobLevel] | None:
        if value is None:
            return None
        levels = [item if isinstance(item, JobLevel) else JobLevel(str(item)) for item in value]
        if len(set(levels)) != len(levels):
            raise ValueError("allowed_levels must not contain duplicates")
        return levels

    @model_validator(mode="after")
    def validate_default_level(self) -> "AdminTaxonomyPositionUpdate":
        if self.default_level is not None and self.allowed_levels is not None:
            if not self.allowed_levels:
                raise ValueError("default_level cannot be set when allowed_levels is empty")
            if self.default_level not in self.allowed_levels:
                raise ValueError("default_level must belong to allowed_levels")
        return self


class AdminTaxonomyIndustryResponse(BaseModel):
    id: uuid.UUID
    code: str
    display_name: str
    is_active: bool
    sort_order: int
    position_count: int
    template_usage_count: int


class AdminTaxonomyPositionResponse(BaseModel):
    id: uuid.UUID
    code: str
    display_name: str
    is_active: bool
    sort_order: int
    industry_codes: list[str]
    template_usage_count: int
    allowed_levels: list[JobLevel] = Field(default_factory=list)
    default_level: JobLevel | None = None
    incompatible_jobs_count: int = 0


class AdminTaxonomyJobStats(BaseModel):
    total_jobs: int = 0
    mapped_jobs: int = 0
    unmapped_jobs: int = 0
    inactive_reference_jobs: int = 0


class AdminJobTaxonomyResponse(BaseModel):
    industries: list[AdminTaxonomyIndustryResponse]
    positions: list[AdminTaxonomyPositionResponse]
    job_stats: AdminTaxonomyJobStats | None = None
