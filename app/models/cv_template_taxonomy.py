import enum
import uuid

from sqlalchemy import Boolean, Enum, ForeignKey, Integer, String, Table, Column
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.job import JobLevel


class CVTemplateExperienceLevel(str, enum.Enum):
    STUDENT = "STUDENT"
    FRESHER = "FRESHER"
    JUNIOR = "JUNIOR"
    EXPERIENCED = "EXPERIENCED"


class CVTemplateStyle(str, enum.Enum):
    MINIMAL = "MINIMAL"
    MODERN = "MODERN"
    PROFESSIONAL = "PROFESSIONAL"
    CREATIVE = "CREATIVE"


class CVCandidateStyle(str, enum.Enum):
    """Stable three-group product taxonomy exposed to Admin and Candidate UI.

    The database keeps the legacy four-value taxonomy so existing assignments can
    be represented without a lossy migration. API services translate at the edge.
    """

    SIMPLE = "SIMPLE"
    PROFESSIONAL = "PROFESSIONAL"
    IMPRESSIVE = "IMPRESSIVE"


CANDIDATE_STYLE_TO_STORED: dict[CVCandidateStyle, tuple[CVTemplateStyle, ...]] = {
    CVCandidateStyle.SIMPLE: (CVTemplateStyle.MINIMAL,),
    CVCandidateStyle.PROFESSIONAL: (CVTemplateStyle.PROFESSIONAL,),
    CVCandidateStyle.IMPRESSIVE: (CVTemplateStyle.MODERN, CVTemplateStyle.CREATIVE),
}


def candidate_styles_from_stored(values: list[CVTemplateStyle]) -> list[CVCandidateStyle]:
    result: list[CVCandidateStyle] = []
    for candidate_style, stored_values in CANDIDATE_STYLE_TO_STORED.items():
        if any(value in stored_values for value in values):
            result.append(candidate_style)
    return result


def stored_style_for_candidate(value: CVCandidateStyle) -> CVTemplateStyle:
    """Choose the canonical persisted representative for new assignments."""

    return {
        CVCandidateStyle.SIMPLE: CVTemplateStyle.MINIMAL,
        CVCandidateStyle.PROFESSIONAL: CVTemplateStyle.PROFESSIONAL,
        CVCandidateStyle.IMPRESSIVE: CVTemplateStyle.CREATIVE,
    }[value]


cv_job_position_industries = Table(
    "cv_job_position_industries",
    Base.metadata,
    Column(
        "job_position_id",
        UUID(as_uuid=True),
        ForeignKey("cv_job_positions.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "industry_group_id",
        UUID(as_uuid=True),
        ForeignKey("cv_industry_groups.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


cv_template_industries = Table(
    "cv_template_industries",
    Base.metadata,
    Column(
        "template_id",
        UUID(as_uuid=True),
        ForeignKey("cv_templates.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "industry_group_id",
        UUID(as_uuid=True),
        ForeignKey("cv_industry_groups.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


cv_template_positions = Table(
    "cv_template_positions",
    Base.metadata,
    Column(
        "template_id",
        UUID(as_uuid=True),
        ForeignKey("cv_templates.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "job_position_id",
        UUID(as_uuid=True),
        ForeignKey("cv_job_positions.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class CVIndustryGroup(Base):
    __tablename__ = "cv_industry_groups"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    positions: Mapped[list["CVJobPosition"]] = relationship(
        secondary=cv_job_position_industries,
        back_populates="industry_groups",
    )


class CVJobPosition(Base):
    __tablename__ = "cv_job_positions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    default_level: Mapped[JobLevel | None] = mapped_column(
        Enum(JobLevel, name="joblevel"),
        nullable=True,
    )

    industry_groups: Mapped[list[CVIndustryGroup]] = relationship(
        secondary=cv_job_position_industries,
        back_populates="positions",
    )
    allowed_level_assignments: Mapped[list["CVJobPositionAllowedLevel"]] = relationship(
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="CVJobPositionAllowedLevel.level",
    )

    @property
    def allowed_levels(self) -> list[JobLevel]:
        return [item.level for item in self.allowed_level_assignments]


class CVJobPositionAllowedLevel(Base):
    __tablename__ = "cv_job_position_allowed_levels"

    job_position_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cv_job_positions.id", ondelete="CASCADE"),
        primary_key=True,
    )
    level: Mapped[JobLevel] = mapped_column(
        Enum(JobLevel, name="joblevel"),
        primary_key=True,
    )


class CVTemplateExperienceAssignment(Base):
    __tablename__ = "cv_template_experience_levels"

    template_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cv_templates.id", ondelete="CASCADE"),
        primary_key=True,
    )
    experience_level: Mapped[CVTemplateExperienceLevel] = mapped_column(
        Enum(CVTemplateExperienceLevel, name="cvtemplateexperiencelevel"),
        primary_key=True,
    )


class CVTemplateStyleAssignment(Base):
    __tablename__ = "cv_template_styles"

    template_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cv_templates.id", ondelete="CASCADE"),
        primary_key=True,
    )
    style: Mapped[CVTemplateStyle] = mapped_column(
        Enum(CVTemplateStyle, name="cvtemplatestyle"),
        primary_key=True,
    )
