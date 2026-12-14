import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.cv import CVSourceType
from app.models.job import JobLevel, WorkMode


def normalize_public_skills(values: Any) -> list[str]:
    if values is None:
        return []
    if not isinstance(values, list):
        raise ValueError("Danh sách kỹ năng phải là mảng chuỗi.")
    result: list[str] = []
    seen: set[str] = set()
    for raw in values:
        if not isinstance(raw, str):
            raise ValueError("Mỗi kỹ năng phải là chuỗi ký tự.")
        cleaned = " ".join(raw.split()).strip()
        if not cleaned:
            continue
        if len(cleaned) > 64:
            raise ValueError("Tên mỗi kỹ năng không được vượt quá 64 ký tự.")
        key = cleaned.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(cleaned)
        if len(result) > 20:
            raise ValueError("Chỉ hỗ trợ tối đa 20 kỹ năng nổi bật.")
    return result


class PublicCVSummaryResponse(BaseModel):
    id: uuid.UUID
    title: str
    source_type: CVSourceType
    original_filename: str | None = None
    updated_at: datetime
    skills_preview: list[str] = Field(default_factory=list)


class CandidatePublicProfileResponse(BaseModel):
    is_public: bool = False
    headline: str | None = None
    industry_group_id: uuid.UUID | None = None
    industry_group_name: str | None = None
    job_level: JobLevel | None = None
    experience_years: int | None = None
    desired_location: str | None = None
    work_mode: WorkMode | None = None
    skills: list[str] = Field(default_factory=list)
    summary: str | None = None
    public_cv_id: uuid.UUID | None = None
    public_cv: PublicCVSummaryResponse | None = None
    published_at: datetime | None = None
    updated_at: datetime | None = None


class CandidatePublicProfileUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_public: bool = False
    headline: str | None = Field(default=None, max_length=160)
    industry_group_id: uuid.UUID | None = None
    job_level: JobLevel | None = None
    experience_years: int | None = Field(default=None, ge=0, le=50)
    desired_location: str | None = Field(default=None, max_length=160)
    work_mode: WorkMode | None = None
    skills: list[str] = Field(default_factory=list)
    summary: str | None = Field(default=None, max_length=4000)
    public_cv_id: uuid.UUID | None = None

    @field_validator("headline", "desired_location", "summary", mode="before")
    @classmethod
    def trim_optional_text(cls, value: Any) -> Any:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @field_validator("skills", mode="before")
    @classmethod
    def validate_skills(cls, value: Any) -> list[str]:
        return normalize_public_skills(value)

    @model_validator(mode="after")
    def validate_publish_requirements(self):
        if self.is_public and not self.public_cv_id:
            raise ValueError("Vui lòng chọn 1 CV công khai trước khi bật cho phép NTD tìm kiếm.")
        return self
