import enum
import uuid

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.contracts.cv_renderer_ats import CVATSStatus
from app.models.cv_presentation import CVPresentationLocale
from app.models.cv_template_taxonomy import CVCandidateStyle, CVTemplateExperienceLevel


class CVRecommendationPriority(str, enum.Enum):
    ATS_FIRST = "ATS_FIRST"
    BALANCED = "BALANCED"
    DESIGN_FIRST = "DESIGN_FIRST"


class CVContentDensity(str, enum.Enum):
    SHORT = "SHORT"
    NORMAL = "NORMAL"
    LONG = "LONG"


def derive_content_density(experience_count: int, project_count: int, skill_count: int) -> CVContentDensity:
    total = experience_count + project_count + skill_count
    if total <= 5:
        return CVContentDensity.SHORT
    if total <= 15:
        return CVContentDensity.NORMAL
    return CVContentDensity.LONG


class CVTemplateRecommendationPreference(BaseModel):
    target_position: str | None = Field(default=None, max_length=64)
    industry: str | None = Field(default=None, max_length=64)
    preferred_style: CVCandidateStyle | None = None
    recommendation_priority: CVRecommendationPriority = CVRecommendationPriority.BALANCED

    model_config = ConfigDict(extra="forbid")


class CVTemplateRecommendationContext(BaseModel):
    experience_level: CVTemplateExperienceLevel | None = None
    locale: CVPresentationLocale = CVPresentationLocale.VI
    current_template_id: uuid.UUID | None = None
    experience_count: int = Field(default=0, ge=0, le=100)
    project_count: int = Field(default=0, ge=0, le=100)
    skill_count: int = Field(default=0, ge=0, le=100)
    content_density: CVContentDensity

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def density_matches_counts(self):
        expected = derive_content_density(self.experience_count, self.project_count, self.skill_count)
        if self.content_density != expected:
            raise ValueError(f"content_density must be {expected.value} for the supplied counts")
        return self


class CVTemplateRecommendationRequest(BaseModel):
    cv_id: uuid.UUID | None = None
    preference: CVTemplateRecommendationPreference = Field(default_factory=CVTemplateRecommendationPreference)
    cv_context: CVTemplateRecommendationContext
    limit: int = Field(default=3, ge=1, le=6)

    model_config = ConfigDict(extra="forbid")


class CVTemplateRecommendationItem(BaseModel):
    template_id: uuid.UUID
    name: str
    thumbnail_url: str | None
    styles: list[CVCandidateStyle]
    ats_status: CVATSStatus
    qualification_version: str
    rank: int
    reason: str
    strengths: list[str]
    is_current: bool


class CVTemplateRecommendationResponse(BaseModel):
    recommendations: list[CVTemplateRecommendationItem]
    fallback_used: bool
    qualification_version: str


class CVTemplateRecommendationAIItem(BaseModel):
    template_id: uuid.UUID
    rank: int = Field(ge=1, le=10)

    model_config = ConfigDict(extra="forbid")


class CVTemplateRecommendationAIResult(BaseModel):
    recommendations: list[CVTemplateRecommendationAIItem] = Field(default_factory=list, max_length=10)

    model_config = ConfigDict(extra="forbid")
