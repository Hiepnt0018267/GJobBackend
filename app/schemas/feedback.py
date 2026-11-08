import re
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.feedback import FeedbackStatus, FeedbackTopic
from app.models.user import UserRole


_HTML_TAG_PATTERN = re.compile(r"<\s*/?\s*[a-zA-Z][^>]*>")


class FeedbackCreate(BaseModel):
    topic: FeedbackTopic
    content: str = Field(min_length=1, max_length=1000)
    rating: int = Field(ge=1, le=5)

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Nội dung góp ý không được để trống")
        if len(trimmed) > 1000:
            raise ValueError("Nội dung góp ý tối đa 1.000 ký tự")
        if _HTML_TAG_PATTERN.search(trimmed):
            raise ValueError("Nội dung góp ý không được chứa mã HTML hoặc script")
        return trimmed


class FeedbackSenderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    role: UserRole


class FeedbackResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID | None = None
    sender: FeedbackSenderResponse | None = None
    topic: FeedbackTopic
    content: str
    rating: int
    status: FeedbackStatus
    created_at: datetime
    updated_at: datetime


class FeedbackStatusUpdate(BaseModel):
    status: FeedbackStatus


class FeedbackListResponse(BaseModel):
    items: list[FeedbackResponse]
    total: int
    page: int
    page_size: int
    total_pages: int

