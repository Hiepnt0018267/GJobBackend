import enum
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.cv import CVSourceType


class TalentSortBy(str, enum.Enum):
    updated_desc = "updated_desc"
    experience_desc = "experience_desc"


class TalentExperienceBand(str, enum.Enum):
    NO_EXPERIENCE = "NO_EXPERIENCE"
    UNDER_1_YEAR = "UNDER_1_YEAR"
    ONE_TO_THREE_YEARS = "ONE_TO_THREE_YEARS"
    THREE_TO_FIVE_YEARS = "THREE_TO_FIVE_YEARS"
    OVER_FIVE_YEARS = "OVER_FIVE_YEARS"


class RecruiterTalentExperiencePreview(BaseModel):
    position: str
    company_name: str | None = None
    period: str | None = None


class RecruiterTalentEducationPreview(BaseModel):
    school_name: str
    degree: str | None = None
    field_of_study: str | None = None


class RecruiterTalentListItem(BaseModel):
    candidate_id: uuid.UUID
    full_name: str
    avatar_url: str | None = None
    headline: str | None = None
    location: str | None = None
    experience_months: int | None = None
    experience_duration_label: str | None = None
    experience_total_count: int = 0
    experience_highlights: list[RecruiterTalentExperiencePreview] = Field(default_factory=list)
    education_highlights: list[RecruiterTalentEducationPreview] = Field(default_factory=list)
    career_objective: str | None = None
    skills: list[str] = Field(default_factory=list)
    public_cv_id: uuid.UUID
    public_cv_title: str
    public_cv_source_type: CVSourceType
    published_at: datetime | None = None
    updated_at: datetime


class RecruiterTalentListResponse(BaseModel):
    items: list[RecruiterTalentListItem]
    page: int
    page_size: int
    total: int
    total_pages: int


class RecruiterPublicCVDetail(BaseModel):
    """Sanitized public CV payload. Never exposes email, phone, DOB, street address, or storage_key."""

    id: uuid.UUID
    title: str
    source_type: CVSourceType
    original_filename: str | None = None
    mime_type: str | None = None
    file_size: int | None = None
    uploaded_at: datetime | None = None
    has_uploaded_file: bool = False
    career_objective: str | None = None
    linkedin_url: str | None = None
    github_url: str | None = None
    portfolio_url: str | None = None
    educations: list[dict[str, Any]] = Field(default_factory=list)
    experiences: list[dict[str, Any]] = Field(default_factory=list)
    skills: list[dict[str, Any]] = Field(default_factory=list)
    projects: list[dict[str, Any]] = Field(default_factory=list)
    certificates: list[dict[str, Any]] = Field(default_factory=list)
    languages: list[dict[str, Any]] = Field(default_factory=list)
    updated_at: datetime


class RecruiterTalentDetailResponse(RecruiterTalentListItem):
    public_cv: RecruiterPublicCVDetail
