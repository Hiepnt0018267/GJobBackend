"""Offline regression baseline for the Job side of CV-JD matching.

The fixtures are deterministic, synthetic, and intentionally exercise the
production mapper, baseline engine, semantic engine, and ranking order without
opening a database connection or calling an external embedding provider.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import UUID

import pytest

from app.embeddings.base import EmbeddingBatchResult
from app.models.application import JobApplicationStatus
from app.models.cv import CV, CVSourceType
from app.models.job import (
    EmploymentType,
    ExperienceLevel,
    ExperienceRequirement,
    Industry,
    Job,
    JobLevel,
    JobStatus,
    SalaryType,
    WorkMode,
)
from app.services.applicant_ranking_service import ApplicantRankingService
from app.services.baseline_matching_engine import BaselineMatchingEngine
from app.services.matching_fingerprint import fingerprint_cv, fingerprint_job
from app.services.matching_input_mapper import (
    build_cv_matching_input,
    build_job_matching_input,
)
from app.services.semantic_matching_service import SemanticMatchingService


@dataclass(frozen=True)
class JobMatchingScenario:
    key: str
    title: str
    description: str
    requirements: str
    job_skills: tuple[str, ...]
    cv_skills: tuple[str, ...]
    industry: Industry
    level: JobLevel | None
    experience_level: ExperienceLevel | None
    experience_requirement: ExperienceRequirement
    expected_baseline_score: float


SCENARIOS = (
    JobMatchingScenario(
        key="junior_backend",
        title="Junior Backend Developer",
        description="Build maintainable API services",
        requirements="Use Python and FastAPI",
        job_skills=("Python", "FastAPI"),
        cv_skills=("Python", "FastAPI"),
        industry=Industry.INFORMATION_TECHNOLOGY,
        level=JobLevel.JUNIOR,
        experience_level=None,
        experience_requirement=ExperienceRequirement.ONE_TO_THREE_YEARS,
        expected_baseline_score=100.0,
    ),
    JobMatchingScenario(
        key="senior_backend",
        title="Senior Backend Developer",
        description="Design reliable distributed backend services",
        requirements="Use Python, Docker, and Kubernetes",
        job_skills=("Python", "Docker", "Kubernetes"),
        cv_skills=("Python", "Docker"),
        industry=Industry.INFORMATION_TECHNOLOGY,
        level=JobLevel.SENIOR,
        experience_level=ExperienceLevel.SENIOR,
        experience_requirement=ExperienceRequirement.THREE_TO_FIVE_YEARS,
        expected_baseline_score=66.67,
    ),
    JobMatchingScenario(
        key="sales",
        title="Sales Executive",
        description="Develop qualified business opportunities",
        requirements="Use CRM, negotiation, and spreadsheet reporting",
        job_skills=("CRM", "Negotiation", "Excel"),
        cv_skills=("CRM", "Negotiation"),
        industry=Industry.SALES,
        level=JobLevel.STAFF,
        experience_level=None,
        experience_requirement=ExperienceRequirement.ONE_TO_THREE_YEARS,
        expected_baseline_score=66.67,
    ),
    JobMatchingScenario(
        key="marketing",
        title="Digital Marketing Specialist",
        description="Run measurable organic marketing campaigns",
        requirements="Use SEO, content planning, and analytics",
        job_skills=("SEO", "Content Planning", "Analytics"),
        cv_skills=("SEO", "Content Planning"),
        industry=Industry.MARKETING_ADVERTISING,
        level=JobLevel.STAFF,
        experience_level=None,
        experience_requirement=ExperienceRequirement.ONE_TO_THREE_YEARS,
        expected_baseline_score=66.67,
    ),
    JobMatchingScenario(
        key="manager",
        title="Engineering Manager",
        description="Lead a backend engineering team",
        requirements="Demonstrate leadership, system design, and budgeting",
        job_skills=("Leadership", "System Design", "Budgeting"),
        cv_skills=("Leadership", "System Design"),
        industry=Industry.INFORMATION_TECHNOLOGY,
        level=JobLevel.MANAGER,
        experience_level=ExperienceLevel.MANAGER,
        experience_requirement=ExperienceRequirement.MORE_THAN_FIVE_YEARS,
        expected_baseline_score=66.67,
    ),
    JobMatchingScenario(
        key="missing_level",
        title="Data Analyst",
        description="Produce trustworthy analytical reports",
        requirements="Use SQL and Python",
        job_skills=("SQL", "Python"),
        cv_skills=("SQL",),
        industry=Industry.INFORMATION_TECHNOLOGY,
        level=None,
        experience_level=ExperienceLevel.MID,
        experience_requirement=ExperienceRequirement.ONE_TO_THREE_YEARS,
        expected_baseline_score=50.0,
    ),
    JobMatchingScenario(
        key="both_level_fields",
        title="Product Engineering Lead",
        description="Coordinate delivery of a software product",
        requirements="Use product strategy and technical leadership",
        job_skills=("Product Strategy", "Technical Leadership"),
        cv_skills=("Product Strategy", "Technical Leadership"),
        industry=Industry.INFORMATION_TECHNOLOGY,
        level=JobLevel.LEAD,
        # Deliberately different: the contract must show which field is semantic.
        experience_level=ExperienceLevel.MID,
        experience_requirement=ExperienceRequirement.THREE_TO_FIVE_YEARS,
        expected_baseline_score=100.0,
    ),
)


def _job(scenario: JobMatchingScenario, index: int) -> Job:
    return Job(
        id=UUID(int=10_000 + index),
        recruiter_id=UUID(int=20_000),
        title=scenario.title,
        description=scenario.description,
        requirements=scenario.requirements,
        company_name="Synthetic Employer",
        location="Synthetic City",
        salary_type=SalaryType.NEGOTIABLE,
        salary_currency="VND",
        employment_type=EmploymentType.FULL_TIME,
        experience_level=scenario.experience_level,
        level=scenario.level,
        experience_requirement=scenario.experience_requirement,
        work_mode=WorkMode.HYBRID,
        industry=scenario.industry,
        vacancies=1,
        skills=list(scenario.job_skills),
        status=JobStatus.APPROVED,
    )


def _cv(scenario: JobMatchingScenario, index: int) -> CV:
    return CV(
        id=UUID(int=30_000 + index),
        candidate_id=UUID(int=40_000 + index),
        source_type=CVSourceType.BUILDER,
        title=f"Synthetic {scenario.key} CV",
        personal_info={},
        career_objective=f"Contribute as a {scenario.title}",
        educations=[],
        experiences=[],
        skills=[{"name": name} for name in scenario.cv_skills],
        projects=[],
        certificates=[],
        languages=[],
    )


def _expected_job_semantic_text(scenario: JobMatchingScenario) -> str:
    sections = [
        f"TITLE:\n{scenario.title}",
        f"DESCRIPTION:\n{scenario.description}",
        f"REQUIREMENTS:\n{scenario.requirements}",
        "SKILLS:\n" + "\n".join(sorted(scenario.job_skills, key=str.casefold)),
        f"INDUSTRY:\n{scenario.industry.value}",
    ]
    if scenario.level is not None:
        sections.append(f"LEVEL:\n{scenario.level.value}")
    sections.append(
        f"EXPERIENCE REQUIREMENT:\n{scenario.experience_requirement.value}"
    )
    return "\n\n".join(sections)


class _KeywordEmbeddingProvider:
    """Small deterministic provider fake; it performs no I/O."""

    _features = (
        "python",
        "fastapi",
        "docker",
        "kubernetes",
        "sales",
        "crm",
        "marketing",
        "seo",
        "leadership",
        "manager",
        "sql",
        "product",
    )

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    async def embed_many(self, texts) -> EmbeddingBatchResult:
        values = list(texts)
        self.calls.append(values)
        vectors = []
        for text in values:
            lowered = text.casefold()
            vector = tuple(float(lowered.count(feature)) for feature in self._features)
            vectors.append(vector if any(vector) else (1.0, *([0.0] * 11)))
        return EmbeddingBatchResult(
            vectors=tuple(vectors),
            provider="synthetic",
            model="keyword-projection-v1",
            dimensions=len(self._features),
        )


@pytest.mark.parametrize(
    ("index", "scenario"), tuple(enumerate(SCENARIOS)), ids=[item.key for item in SCENARIOS]
)
def test_job_matching_scenarios_are_exact_and_repeatable(
    index: int, scenario: JobMatchingScenario
) -> None:
    cv = _cv(scenario, index)
    job = _job(scenario, index)

    first_cv = build_cv_matching_input(cv)
    first_job = build_job_matching_input(job)
    second_cv = build_cv_matching_input(cv)
    second_job = build_job_matching_input(job)

    assert first_cv.model_dump(mode="json") == second_cv.model_dump(mode="json")
    assert first_job.model_dump(mode="json") == second_job.model_dump(mode="json")
    assert first_job.semantic_text == _expected_job_semantic_text(scenario)
    assert fingerprint_cv(first_cv) == fingerprint_cv(second_cv)
    assert fingerprint_job(first_job) == fingerprint_job(second_job)

    first_baseline = BaselineMatchingEngine().match(first_cv, first_job)
    second_baseline = BaselineMatchingEngine().match(second_cv, second_job)
    assert first_baseline.model_dump(mode="json") == second_baseline.model_dump(
        mode="json"
    )
    # baseline-v1 rounds skill coverage to two decimals, so exact equality is
    # the frozen contract and no floating tolerance is necessary here.
    assert first_baseline.overall_score == scenario.expected_baseline_score

    provider = _KeywordEmbeddingProvider()
    semantic = SemanticMatchingService(provider)
    first_semantic = asyncio.run(semantic.match(first_cv, first_job))
    second_semantic = asyncio.run(semantic.match(second_cv, second_job))
    assert first_semantic.semantic_similarity == pytest.approx(
        second_semantic.semantic_similarity, abs=1e-12
    )
    assert provider.calls == [
        [first_cv.semantic_text, first_job.semantic_text],
        [second_cv.semantic_text, second_job.semantic_text],
    ]


def test_job_field_consumption_contract_distinguishes_level_from_legacy_experience_level() -> None:
    scenario = SCENARIOS[-1]
    job = _job(scenario, len(SCENARIOS))
    canonical = build_job_matching_input(job)

    assert canonical.experience_level == ExperienceLevel.MID
    assert canonical.level == JobLevel.LEAD
    assert "LEVEL:\nLEAD" in canonical.semantic_text
    assert "MID" not in canonical.semantic_text

    original_fingerprint = fingerprint_job(canonical)
    job.experience_level = ExperienceLevel.SENIOR
    changed = build_job_matching_input(job)

    # Legacy experience_level is preserved as canonical metadata, but current
    # semantic-v1/fingerprint inputs do not consume it. This intentionally locks
    # the pre-taxonomy behavior rather than redefining it in a baseline task.
    assert changed.experience_level == ExperienceLevel.SENIOR
    assert changed.model_dump(mode="json") != canonical.model_dump(mode="json")
    assert changed.semantic_text == canonical.semantic_text
    assert fingerprint_job(changed) == original_fingerprint


def test_job_taxonomy_ids_do_not_change_matching_input_fingerprint_or_score() -> None:
    scenario = SCENARIOS[1]
    cv_input = build_cv_matching_input(_cv(scenario, 1))
    unclassified_job = _job(scenario, 1)
    classified_job = _job(scenario, 1)
    classified_job.industry_group_id = UUID(int=50_001)
    classified_job.job_position_id = UUID(int=50_002)

    unclassified_input = build_job_matching_input(unclassified_job)
    classified_input = build_job_matching_input(classified_job)

    assert classified_input.model_dump(mode="json") == unclassified_input.model_dump(
        mode="json"
    )
    assert fingerprint_job(classified_input) == fingerprint_job(unclassified_input)
    engine = BaselineMatchingEngine()
    assert engine.match(cv_input, classified_input) == engine.match(
        cv_input, unclassified_input
    )


class _RankingCacheFake:
    def __init__(self, cv_vectors: dict[UUID, list[float]]) -> None:
        self.cv_vectors = cv_vectors

    def vector(self, kind, canonical):
        if kind == "job":
            return "ranked", [1.0, 0.0, 0.0]
        return "ranked", self.cv_vectors[canonical.cv_id]

    def save_snapshot(self, _binding, _rows):
        return "synthetic-ranking-snapshot"


def _application(cv: CV, job: Job, index: int):
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    candidate = SimpleNamespace(
        id=cv.candidate_id,
        full_name=f"Synthetic Candidate {index}",
        email=f"synthetic-{index}@example.test",
        avatar_url=None,
    )
    return SimpleNamespace(
        id=UUID(int=50_000 + index),
        status=JobApplicationStatus.SUBMITTED,
        candidate_id=candidate.id,
        job_id=job.id,
        cv_id=cv.id,
        candidate=candidate,
        job=job,
        cv=cv,
        created_at=now,
        updated_at=now,
    )


def test_applicant_ranking_order_is_frozen_and_repeatable(monkeypatch) -> None:
    scenario = SCENARIOS[1]
    job = _job(scenario, 90)
    cvs = [_cv(scenario, 100 + index) for index in range(4)]
    applications = [_application(cv, job, index) for index, cv in enumerate(cvs)]
    canonical = {cv.id: build_cv_matching_input(cv) for cv in cvs}
    vectors = {
        cvs[0].id: [1.0, 0.0, 0.0],
        cvs[1].id: [0.8, 0.6, 0.0],
        cvs[2].id: [0.0, 1.0, 0.0],
        cvs[3].id: [-1.0, 0.0, 0.0],
    }
    service = ApplicantRankingService(None, _RankingCacheFake(vectors))
    monkeypatch.setattr(
        service.inputs,
        "build_cv_inputs",
        lambda _values: canonical,
    )

    def ranked_ids() -> list[UUID]:
        result = service.list(
            applications,
            owner=UUID(int=60_000),
            filters=[None, None, None],
            page=1,
            page_size=10,
        )
        assert [item.semantic_match_score for item in result.items] == pytest.approx(
            [1.0, 0.8, 0.0, -1.0], abs=1e-12
        )
        return [item.cv_id for item in result.items]

    expected = [cvs[0].id, cvs[1].id, cvs[2].id, cvs[3].id]
    assert ranked_ids() == expected
    assert ranked_ids() == expected
