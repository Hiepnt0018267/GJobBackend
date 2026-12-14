import enum
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.connect import ConnectConversationStatus, ConnectSourceType
from app.models.job import JobStatus, SalaryType
from app.models.user import UserRole


class ConnectRespondAction(str, enum.Enum):
    ACCEPT = "ACCEPT"
    DECLINE = "DECLINE"


class ConnectInboxFilter(str, enum.Enum):
    all = "all"
    pending = "pending"
    unread = "unread"


class ConnectOutreachRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: uuid.UUID
    initial_message: str = Field(min_length=10, max_length=2000)
    job_id: uuid.UUID | None = None

    @field_validator("initial_message", mode="before")
    @classmethod
    def clean_initial_message(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class ConnectRespondRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: ConnectRespondAction


class ConnectMessageCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=3000)

    @field_validator("content", mode="before")
    @classmethod
    def clean_content(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class ConnectJobContext(BaseModel):
    id: uuid.UUID
    title: str
    company_name: str
    location: str | None = None
    salary_min: int | None = None
    salary_max: int | None = None
    salary_fixed: int | None = None
    salary_type: SalaryType | None = None
    salary_currency: str = "VND"
    status: JobStatus


class ConnectApplicationContext(BaseModel):
    id: uuid.UUID
    status: str
    created_at: datetime


class ConnectRecruiterContext(BaseModel):
    recruiter_id: uuid.UUID
    full_name: str
    company_id: uuid.UUID | None = None
    company_name: str
    company_logo_url: str | None = None


class ConnectCandidateContext(BaseModel):
    candidate_id: uuid.UUID
    full_name: str
    headline: str | None = None
    location: str | None = None
    skills: list[str] = Field(default_factory=list)
    public_cv_id: uuid.UUID | None = None
    public_cv_title: str | None = None
    is_public: bool = False


class ConnectConversationItem(BaseModel):
    id: uuid.UUID
    source_type: ConnectSourceType
    status: ConnectConversationStatus
    recruiter_id: uuid.UUID
    candidate_id: uuid.UUID
    counterpart_name: str
    counterpart_subtitle: str | None = None
    counterpart_logo_url: str | None = None
    recruiter: ConnectRecruiterContext
    candidate: ConnectCandidateContext
    job: ConnectJobContext | None = None
    application: ConnectApplicationContext | None = None
    last_message_preview: str | None = None
    last_message_at: datetime | None = None
    last_message_sender_id: uuid.UUID | None = None
    unread_count: int = 0
    responded_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ConnectConversationListResponse(BaseModel):
    items: list[ConnectConversationItem]
    total: int
    unread_total: int
    pending_count: int


class ConnectMessageAttachment(BaseModel):
    filename: str
    mime_type: str
    size: int
    is_image: bool = False


class ConnectMessageResponse(BaseModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    sender_id: uuid.UUID
    sender_role: UserRole
    sender_name: str
    content: str
    attachment: ConnectMessageAttachment | None = None
    read_at: datetime | None = None
    created_at: datetime


class ConnectMessageListResponse(BaseModel):
    conversation: ConnectConversationItem
    items: list[ConnectMessageResponse]
    has_more: bool = False


class ConnectUnreadCountResponse(BaseModel):
    unread_count: int
    pending_count: int


class ConnectOutreachStatusResponse(BaseModel):
    exists: bool = False
    conversation_id: uuid.UUID | None = None
    status: ConnectConversationStatus | None = None


class ConnectMarkReadResponse(BaseModel):
    conversation_id: uuid.UUID
    marked_count: int
    read_at: datetime | None = None
