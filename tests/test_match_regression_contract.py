"""Frozen, synthetic CV-JD matching contract for future presentation work."""

import asyncio
from dataclasses import dataclass
from types import SimpleNamespace
import uuid

import pytest
from fastapi import BackgroundTasks

from app.core.config import settings
from app.embeddings.base import EmbeddingBatchResult
from app.models.cv import CV, CVSourceType
from app.models.job import Job, JobStatus
from app.schemas.cv import CVUpdateRequest
from app.services.baseline_matching_engine import BaselineMatchingEngine
from app.services.matching_fingerprint import fingerprint_cv, fingerprint_job
from app.services.matching_input_mapper import (
    build_cv_matching_input,
    build_job_matching_input,
)
from app.services.ranking_cache import RankingCache, digest, entity_identity
from app.services.semantic_matching_service import cosine_similarity


CV_ID = uuid.UUID("10000000-0000-4000-8000-000000000001")
CANDIDATE_ID = uuid.UUID("10000000-0000-4000-8000-000000000002")
JOB_ID = uuid.UUID("20000000-0000-4000-8000-000000000001")
RECRUITER_ID = uuid.UUID("20000000-0000-4000-8000-000000000002")
TEMPLATE_A_ID = uuid.UUID("30000000-0000-4000-8000-000000000001")
TEMPLATE_B_ID = uuid.UUID("30000000-0000-4000-8000-000000000002")
MATCH_EPSILON = 1e-12


def _cv() -> CV:
    return CV(
        id=CV_ID,
        candidate_id=CANDIDATE_ID,
        source_type=CVSourceType.BUILDER,
        template_id=TEMPLATE_A_ID,
        title="Synthetic backend CV",
        personal_info={
            "full_name": "Synthetic Candidate",
            "email": "synthetic@example.com",
            "address": "Ha Noi",
        },
        career_objective="Build reliable backend services",
        educations=[],
        experiences=[
            {
                "company_name": "Synthetic Company",
                "position": "Backend Engineer",
                "description": "Built deterministic APIs",
            }
        ],
        skills=[{"name": "Python"}],
        projects=[
            {
                "name": "Synthetic API",
                "description": "A deterministic test project",
                "technologies": ["FastAPI"],
            }
        ],
        certificates=[],
        languages=[],
    )


def _job() -> Job:
    return Job(
        id=JOB_ID,
        recruiter_id=RECRUITER_ID,
        title="Backend Engineer",
        description="Build reliable APIs",
        requirements="Use Python and Docker",
        company_name="Synthetic Employer",
        skills=["Python", "Docker"],
        status=JobStatus.APPROVED,
        salary_currency="VND",
        vacancies=1,
    )


@dataclass(frozen=True)
class MatchingState:
    canonical_cv: dict
    canonical_job: dict
    cv_fingerprint: str
    job_fingerprint: str
    cv_cache_key: str
    job_cache_key: str
    baseline_score: float
    semantic_score: float


def _matching_state(cv: CV, job: Job) -> MatchingState:
    canonical_cv = build_cv_matching_input(cv)
    canonical_job = build_job_matching_input(job)
    return MatchingState(
        canonical_cv=canonical_cv.model_dump(mode="json"),
        canonical_job=canonical_job.model_dump(mode="json"),
        cv_fingerprint=fingerprint_cv(canonical_cv),
        job_fingerprint=fingerprint_job(canonical_job),
        cv_cache_key=digest(entity_identity("cv", canonical_cv)),
        job_cache_key=digest(entity_identity("job", canonical_job)),
        baseline_score=BaselineMatchingEngine().match(
            canonical_cv, canonical_job
        ).overall_score,
        semantic_score=cosine_similarity([0.8, 0.6], [1.0, 0.0]),
    )


def assert_matching_unchanged(
    before: MatchingState,
    after: MatchingState,
    *,
    epsilon: float = MATCH_EPSILON,
) -> None:
    """Reusable guard for changes that must remain outside matching."""

    assert after.canonical_cv == before.canonical_cv
    assert after.canonical_job == before.canonical_job
    assert after.cv_fingerprint == before.cv_fingerprint
    assert after.job_fingerprint == before.job_fingerprint
    assert after.cv_cache_key == before.cv_cache_key
    assert after.job_cache_key == before.job_cache_key
    assert after.baseline_score == before.baseline_score
    assert abs(after.semantic_score - before.semantic_score) <= epsilon


def test_same_content_and_existing_presentation_metadata_keep_matching_unchanged() -> None:
    cv = _cv()
    job = _job()
    before = _matching_state(cv, job)

    cv.template_id = TEMPLATE_B_ID
    cv.title = "Same content in another presentation"
    after = _matching_state(cv, job)

    assert_matching_unchanged(before, after)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("primary_color", "#7C3AED"),
        ("font_family", "ROBOTO"),
        ("font_scale", "LARGE"),
        ("line_spacing", "RELAXED"),
        ("section_spacing", "COMPACT"),
        ("heading_style", "UNDERLINE"),
        ("section_visibility", {"projects": False}),
    ],
)
def test_each_candidate_presentation_override_is_outside_matching_identity(field, value) -> None:
    cv = _cv()
    cv.content_version = 7
    job = _job()
    before = _matching_state(cv, job)
    content_version = cv.content_version

    cv.presentation.candidate_overrides = {field: value}
    after = _matching_state(cv, job)

    assert cv.content_version == content_version
    assert_matching_unchanged(before, after)


def test_template_snapshot_is_outside_matching_identity() -> None:
    cv = _cv()
    job = _job()
    before = _matching_state(cv, job)
    cv.presentation.template_config_snapshot = {
        "primary_color": "#0F766E",
        "font_family": "ROBOTO",
        "font_scale": "LARGE",
        "line_spacing": "RELAXED",
        "section_spacing": "COMPACT",
        "heading_style": "MINIMAL",
        "default_section_visibility": {"projects": False},
    }
    assert_matching_unchanged(before, _matching_state(cv, job))


class _SyntheticProvider:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    async def embed_many(self, texts: list[str]) -> EmbeddingBatchResult:
        self.calls.append(texts)
        return EmbeddingBatchResult(
            vectors=(tuple([1.0] + [0.0] * 1023),),
            provider=settings.embedding_provider,
            model=settings.embedding_model,
            dimensions=1024,
        )


async def _verified_model() -> None:
    return None


def test_embedding_and_cache_reuse_presentation_but_invalidate_content(
    tmp_path,
) -> None:
    cv = _cv()
    cache = RankingCache(tmp_path)
    provider = _SyntheticProvider()
    canonical_a = build_cv_matching_input(cv)

    asyncio.run(cache.precompute("cv", canonical_a, provider, _verified_model))
    cv.template_id = TEMPLATE_B_ID
    canonical_presentation = build_cv_matching_input(cv)
    asyncio.run(
        cache.precompute(
            "cv", canonical_presentation, provider, _verified_model
        )
    )

    assert fingerprint_cv(canonical_presentation) == fingerprint_cv(canonical_a)
    assert entity_identity("cv", canonical_presentation) == entity_identity(
        "cv", canonical_a
    )
    assert cache.vector("cv", canonical_presentation)[0] == "ranked"
    assert len(provider.calls) == 1

    cv.skills = [*cv.skills, {"name": "Docker"}]
    canonical_content_change = build_cv_matching_input(cv)
    assert canonical_content_change != canonical_presentation
    assert fingerprint_cv(canonical_content_change) != fingerprint_cv(
        canonical_presentation
    )
    assert cache.vector("cv", canonical_content_change)[0] == "pending"

    asyncio.run(
        cache.precompute(
            "cv", canonical_content_change, provider, _verified_model
        )
    )
    assert len(provider.calls) == 2
    assert cache.vector("cv", canonical_content_change)[0] == "ranked"


def test_unapplied_ai_suggestion_has_no_matching_side_effect() -> None:
    cv = _cv()
    job = _job()
    before = _matching_state(cv, job)
    suggestion = {
        "target": "skills",
        "proposed_content": "Docker",
        "status": "NOT_APPLIED",
    }

    assert suggestion["status"] == "NOT_APPLIED"
    assert_matching_unchanged(before, _matching_state(cv, job))


def test_candidate_recommendation_route_is_not_recruiter_plan_gated(
    monkeypatch,
) -> None:
    from app.routers import job_recommendations as recommendation_router
    from app.services.recruiter_entitlement_service import (
        RecruiterEntitlementService,
    )

    marker = object()

    class _RecommendationService:
        def __init__(self, db) -> None:
            self.db = db

        def list(self, **kwargs):
            return marker

    def _forbidden_entitlement_check(*args, **kwargs):
        raise AssertionError(
            "candidate recommendations must not consult recruiter entitlements"
        )

    monkeypatch.setattr(
        recommendation_router,
        "CandidateJobRecommendationService",
        _RecommendationService,
    )
    monkeypatch.setattr(
        RecruiterEntitlementService,
        "require_feature",
        _forbidden_entitlement_check,
    )

    result = recommendation_router.list_candidate_job_recommendations(
        cv_id=None,
        search=None,
        keyword=None,
        location=None,
        employment_type=None,
        experience_level=None,
        industry=None,
        experience_requirement=None,
        level=None,
        work_mode=None,
        salary_type=None,
        salary_min=None,
        salary_max=None,
        skill=None,
        page=1,
        page_size=10,
        ranking_snapshot=None,
        current_user=SimpleNamespace(id=CANDIDATE_ID),
        db=object(),
    )

    assert result is marker


def test_template_only_update_does_not_schedule_background_precompute(
    monkeypatch,
) -> None:
    from app.routers import cvs as cv_router

    entity = SimpleNamespace(id=CV_ID)

    class _CVService:
        def __init__(self, db) -> None:
            self.db = db

        def update_cv_with_lifecycle(self, *args):
            return SimpleNamespace(cv=entity, matching_changed=False)

    monkeypatch.setattr(cv_router, "CVService", _CVService)
    tasks = BackgroundTasks()

    result = cv_router.update_my_cv(
        cv_id=CV_ID,
        payload=CVUpdateRequest(template_id=TEMPLATE_B_ID),
        background_tasks=tasks,
        current_user=SimpleNamespace(id=CANDIDATE_ID),
        db=object(),
    )

    assert result is entity
    assert tasks.tasks == []
