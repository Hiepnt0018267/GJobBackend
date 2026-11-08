import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.cv_template import (
    CVFontFamily,
    CVFontScale,
    CVHeadingStyle,
    CVLineSpacing,
    CVSectionSpacing,
    CVTemplateLayoutKey,
)
from app.models.cv_template_taxonomy import CVCandidateStyle, CVTemplateExperienceLevel
from app.contracts.cv_renderer_ats import CVATSStatus


class CVTemplateSectionVisibility(BaseModel):
    summary: bool = True
    experience: bool = True
    education: bool = True
    skills: bool = True
    projects: bool = True
    certificates: bool = True
    languages: bool = True

    model_config = ConfigDict(extra="forbid")


def normalize_hex_color(value: str) -> str:
    value = value.strip().upper()
    if len(value) == 4 and value.startswith("#"):
        value = "#" + "".join(character * 2 for character in value[1:])
    if len(value) != 7 or not value.startswith("#") or any(
        character not in "0123456789ABCDEF" for character in value[1:]
    ):
        raise ValueError("must be a #RGB or #RRGGBB color")
    return value


class CVTemplateThemeConfig(BaseModel):
    primary_color: str
    secondary_color: str
    font_family: CVFontFamily
    font_scale: CVFontScale
    section_spacing: CVSectionSpacing
    line_spacing: CVLineSpacing
    heading_style: CVHeadingStyle
    default_section_visibility: CVTemplateSectionVisibility

    model_config = ConfigDict(extra="forbid")

    _normalize_colors = field_validator("primary_color", "secondary_color", mode="before")(normalize_hex_color)


class CVTemplateSummary(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    layout_key: CVTemplateLayoutKey
    theme_config: CVTemplateThemeConfig
    is_featured: bool
    sort_order: int
    ats_status: CVATSStatus
    qualification_version: str

    model_config = ConfigDict(from_attributes=True)


class CVTemplatePublic(CVTemplateSummary):
    description: str | None
    thumbnail_url: str | None
    industries: list["CVTaxonomyItem"]
    job_positions: list["CVTaxonomyItem"]
    experience_levels: list[CVTemplateExperienceLevel]
    styles: list[CVCandidateStyle]


class CVTemplateCatalogResponse(BaseModel):
    items: list[CVTemplatePublic]


class CVTaxonomyItem(BaseModel):
    code: str
    display_name: str


class CVIndustryTaxonomyItem(CVTaxonomyItem):
    positions: list[CVTaxonomyItem]


class CVTemplateTaxonomyResponse(BaseModel):
    industries: list[CVIndustryTaxonomyItem]
    experience_levels: list[CVTemplateExperienceLevel]
    styles: list[CVCandidateStyle]
