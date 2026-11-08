import enum
import json
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import Boolean, DateTime, Enum, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.contracts.cv_renderer_ats import get_cv_renderer_ats_qualification


class CVTemplateLayoutKey(str, enum.Enum):
    SIMPLE_SINGLE_COLUMN = "SIMPLE_SINGLE_COLUMN"
    PROFESSIONAL_SIDEBAR = "PROFESSIONAL_SIDEBAR"
    PROFESSIONAL_CLEAN_RIGHT_SIDEBAR = "PROFESSIONAL_CLEAN_RIGHT_SIDEBAR"
    CREATIVE_DARK_COLUMNS = "CREATIVE_DARK_COLUMNS"
    FIGMA_A4_PROFILE_TIMELINE = "FIGMA_A4_PROFILE_TIMELINE"
    FIGMA_PURPLE_PROFILE = "FIGMA_PURPLE_PROFILE"
    FIGMA_CLEAN_SIDEBAR = "FIGMA_CLEAN_SIDEBAR"
    FIGMA_MONOCHROME_PORTRAIT = "FIGMA_MONOCHROME_PORTRAIT"
    FIGMA_EDITORIAL_PORTRAIT = "FIGMA_EDITORIAL_PORTRAIT"


class CVFontFamily(str, enum.Enum):
    INTER = "INTER"
    ROBOTO = "ROBOTO"
    ARIAL = "ARIAL"
    TIMES_NEW_ROMAN = "TIMES_NEW_ROMAN"


class CVFontScale(str, enum.Enum):
    SMALL = "SMALL"
    NORMAL = "NORMAL"
    LARGE = "LARGE"


class CVSectionSpacing(str, enum.Enum):
    COMPACT = "COMPACT"
    NORMAL = "NORMAL"
    RELAXED = "RELAXED"


class CVLineSpacing(str, enum.Enum):
    COMPACT = "COMPACT"
    NORMAL = "NORMAL"
    RELAXED = "RELAXED"


class CVHeadingStyle(str, enum.Enum):
    SOLID = "SOLID"
    UNDERLINE = "UNDERLINE"
    MINIMAL = "MINIMAL"


_DEFAULTS_PATH = Path(__file__).resolve().parents[1] / "contracts" / "cv_renderer_defaults.json"
_RAW_DEFAULTS: dict[str, dict[str, Any]] = json.loads(_DEFAULTS_PATH.read_text(encoding="utf-8"))
DEFAULT_CV_TEMPLATE_THEME_CONFIGS: dict[CVTemplateLayoutKey, dict[str, Any]] = {
    CVTemplateLayoutKey(key): value for key, value in _RAW_DEFAULTS.items()
}


def default_cv_template_theme_config(layout_key: CVTemplateLayoutKey | str | None) -> dict[str, Any]:
    try:
        normalized_layout = CVTemplateLayoutKey(layout_key or CVTemplateLayoutKey.SIMPLE_SINGLE_COLUMN)
    except ValueError:
        normalized_layout = CVTemplateLayoutKey.SIMPLE_SINGLE_COLUMN
    return deepcopy(DEFAULT_CV_TEMPLATE_THEME_CONFIGS[normalized_layout])


def _theme_config_default(context) -> dict[str, Any]:
    return default_cv_template_theme_config(context.get_current_parameters().get("layout_key"))


class CVTemplate(Base):
    """Metadata for a frontend-supported CV renderer; never executable template code."""

    __tablename__ = "cv_templates"
    __table_args__ = (
        Index("ix_cv_templates_is_active", "is_active"),
        Index("ix_cv_templates_is_deleted", "is_deleted"),
        Index("ix_cv_templates_sort_order", "sort_order"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        unique=True,
        default=lambda: f"LEGACY_{uuid.uuid4().hex.upper()}",
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    layout_key: Mapped[CVTemplateLayoutKey] = mapped_column(
        Enum(CVTemplateLayoutKey, name="cvtemplatelayoutkey"), nullable=False
    )
    theme_config: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        default=_theme_config_default,
    )
    thumbnail_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    thumbnail_storage_key: Mapped[str | None] = mapped_column(String(1024), nullable=True, unique=True)
    thumbnail_original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    is_deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    is_featured: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    presentations: Mapped[list["CVPresentation"]] = relationship(
        back_populates="template"
    )
    industry_groups: Mapped[list["CVIndustryGroup"]] = relationship(
        secondary="cv_template_industries",
        order_by="CVIndustryGroup.code",
    )
    job_positions: Mapped[list["CVJobPosition"]] = relationship(
        secondary="cv_template_positions",
        order_by="CVJobPosition.code",
    )
    experience_assignments: Mapped[list["CVTemplateExperienceAssignment"]] = relationship(
        cascade="all, delete-orphan",
        order_by="CVTemplateExperienceAssignment.experience_level",
    )
    style_assignments: Mapped[list["CVTemplateStyleAssignment"]] = relationship(
        cascade="all, delete-orphan",
        order_by="CVTemplateStyleAssignment.style",
    )

    @property
    def ats_status(self):
        return get_cv_renderer_ats_qualification(self.layout_key).status

    @property
    def qualification_version(self) -> str:
        return get_cv_renderer_ats_qualification(self.layout_key).qualification_version
