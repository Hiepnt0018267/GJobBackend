import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Index, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class CandidateCompanyFollow(Base):
    __tablename__ = "candidate_company_follows"
    __table_args__ = (
        UniqueConstraint(
            "candidate_id",
            "recruiter_profile_id",
            name="uq_candidate_company_follows_candidate_profile",
        ),
        Index(
            "ix_candidate_company_follows_candidate_created_at",
            "candidate_id",
            "created_at",
        ),
        Index(
            "ix_candidate_company_follows_recruiter_profile_id",
            "recruiter_profile_id",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    candidate_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    recruiter_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("recruiter_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    def __repr__(self) -> str:
        return (
            "<CandidateCompanyFollow "
            f"candidate_id={self.candidate_id} "
            f"recruiter_profile_id={self.recruiter_profile_id}>"
        )
