import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.job import PublicCompanySummary


class CompanyFollowRequest(BaseModel):
    """Empty request contract that rejects accidental client fields."""

    model_config = ConfigDict(extra="forbid")


class CompanyFollowStatusResponse(BaseModel):
    company_id: uuid.UUID
    is_following: bool
    follower_count: int = Field(ge=0)


class FollowedCompanyListItem(BaseModel):
    company: PublicCompanySummary
    followed_at: datetime
    follower_count: int = Field(ge=0)
    # This is intentionally scoped to the candidate's followed-company list.
    # It keeps the Job list/public summary contracts unchanged.
    active_job_count: int = Field(ge=0)


class FollowedCompanyListResponse(BaseModel):
    items: list[FollowedCompanyListItem]
    page: int
    page_size: int
    total: int
    total_pages: int
