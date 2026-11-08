import enum

from pydantic import BaseModel, Field

from app.schemas.job import JobResponse, PublicCompanySummary


class CompanyJobSort(str, enum.Enum):
    newest = "newest"
    oldest = "oldest"


class PublicCompanyDetailResponse(PublicCompanySummary):
    follower_count: int = Field(ge=0)
    active_job_count: int = Field(ge=0)


class PublicCompanyJobListResponse(BaseModel):
    items: list[JobResponse]
    page: int
    page_size: int
    total: int
    total_pages: int
