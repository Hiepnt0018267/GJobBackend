import uuid

from pydantic import BaseModel, Field

from app.models.job import JobLevel


class JobTaxonomyItemResponse(BaseModel):
    id: uuid.UUID
    code: str
    display_name: str
    allowed_levels: list[JobLevel] = Field(default_factory=list)
    default_level: JobLevel | None = None


class JobTaxonomyIndustryResponse(JobTaxonomyItemResponse):
    positions: list[JobTaxonomyItemResponse]


class JobTaxonomyResponse(BaseModel):
    industries: list[JobTaxonomyIndustryResponse]
