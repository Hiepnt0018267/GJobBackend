import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.job import JobLevel, WorkMode


class CandidatePublicProfile(Base):
    """Candidate-managed public job-seeking profile for recruiter discovery."""

    __tablename__ = "candidate_public_profiles"
    __table_args__ = (
        CheckConstraint(
            "experience_years IS NULL OR (experience_years >= 0 AND experience_years <= 50)",
            name="ck_candidate_public_profiles_experience_years",
        ),
        Index(
            "ix_candidate_public_profiles_public_updated",
            "is_public",
            "updated_at",
            postgresql_where=text("is_public"),
        ),
        Index("ix_candidate_public_profiles_industry_group_id", "industry_group_id"),
        Index("ix_candidate_public_profiles_public_cv_id", "public_cv_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    is_public: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    headline: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    industry_group_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cv_industry_groups.id", ondelete="SET NULL"),
        nullable=True,
    )
    job_level: Mapped[Optional[JobLevel]] = mapped_column(
        Enum(JobLevel, name="joblevel", create_type=False),
        nullable=True,
    )
    experience_years: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    desired_location: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    work_mode: Mapped[Optional[WorkMode]] = mapped_column(
        Enum(WorkMode, name="workmode", create_type=False),
        nullable=True,
    )
    skills: Mapped[list[str]] = mapped_column(
        JSONB,
        nullable=False,
        default=list,
        server_default=text("'[]'::jsonb"),
    )
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    public_cv_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cvs.id", ondelete="SET NULL"),
        nullable=True,
    )
    published_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        server_default=func.now(),
    )

    user: Mapped["User"] = relationship(back_populates="public_profile")
    industry_group: Mapped[Optional["CVIndustryGroup"]] = relationship()
    public_cv: Mapped[Optional["CV"]] = relationship()

    def __repr__(self) -> str:
        return f"<CandidatePublicProfile user_id={self.user_id} is_public={self.is_public}>"
