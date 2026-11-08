import enum
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class CVPresentationLocale(str, enum.Enum):
    VI = "vi"
    EN = "en"


DEFAULT_SECTION_VISIBILITY: dict[str, bool] = {
    "summary": True,
    "experience": True,
    "education": True,
    "skills": True,
    "projects": True,
    "certificates": True,
    "languages": True,
}


class CVPresentation(Base):
    """Builder-only rendering preferences; never matching input."""

    __tablename__ = "cv_presentations"

    cv_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cvs.id", ondelete="CASCADE"),
        primary_key=True,
    )
    template_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cv_templates.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    locale: Mapped[CVPresentationLocale] = mapped_column(
        Enum(CVPresentationLocale, name="cvpresentationlocale"),
        nullable=False,
        default=CVPresentationLocale.VI,
        server_default=text("'VI'"),
    )
    template_config_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    candidate_overrides: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=dict,
        server_default=text("'{}'::jsonb"),
    )
    presentation_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    cv: Mapped["CV"] = relationship(back_populates="presentation")
    template: Mapped["CVTemplate"] = relationship(back_populates="presentations")
