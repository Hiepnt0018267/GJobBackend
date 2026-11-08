"""Tests for Position-Level Compatibility Policy (POSITION-LEVEL-POLICY-01)."""

import uuid
import pytest
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.main import app
from app.models.cv_template_taxonomy import (
    CVIndustryGroup,
    CVJobPosition,
    CVJobPositionAllowedLevel,
)
from app.models.job import Job, JobLevel, JobStatus
from app.models.user import User, UserRole
from app.services.matching_input_mapper import build_job_matching_input
from app.services.baseline_matching_engine import BaselineMatchingEngine
from app.services.matching_input_mapper import build_cv_matching_input
from app.models.cv import CV
from auth_helpers import mark_email_verified

client = TestClient(app)
ADMIN_BASE = "/api/v1/admin/job-taxonomy"
RECRUITER_JOBS_BASE = "/api/v1/recruiters/jobs"
PUBLIC_TAXONOMY_BASE = "/api/v1/job-taxonomy"
COMPANY_NAME = "Policy QA Corp"


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _admin_token() -> str:
    db = SessionLocal()
    try:
        user = User(
            email=f"policy_admin_{uuid.uuid4().hex}@example.com",
            password_hash=hash_password("password123"),
            full_name="Policy Admin",
            role=UserRole.ADMIN,
            email_verified=True,
        )
        db.add(user)
        db.commit()
        email = user.email
    finally:
        db.close()
    response = client.post("/api/v1/auth/login", json={"email": email, "password": "password123"})
    assert response.status_code == 200
    return response.json()["access_token"]


def _recruiter_token() -> str:
    email = f"policy_recruiter_{uuid.uuid4().hex}@example.com"
    registered = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "password123",
            "full_name": "Policy Recruiter",
            "role": "RECRUITER",
        },
    )
    assert registered.status_code == 201
    mark_email_verified(email)
    logged_in = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "password123"},
    )
    assert logged_in.status_code == 200
    token = logged_in.json()["access_token"]
    completed = client.patch(
        "/api/v1/recruiters/me",
        headers=_headers(token),
        json={
            "phone": "0901234567",
            "company_name": COMPANY_NAME,
            "company_description": "Synthetic policy fixture",
            "company_address": "Synthetic City",
            "industry": "Technology",
            "company_size": 10,
        },
    )
    assert completed.status_code == 200
    return token


def _job_payload(industry_id: str, position_id: str, **overrides) -> dict:
    payload = {
        "title": "Software Engineer",
        "description": "Develop great software.",
        "company_name": COMPANY_NAME,
        "location": "Synthetic City",
        "employment_type": "FULL_TIME",
        "level": "JUNIOR",
        "experience_requirement": "ONE_TO_THREE_YEARS",
        "work_mode": "HYBRID",
        "industry_group_id": industry_id,
        "job_position_id": position_id,
        "vacancies": 1,
        "salary_type": "NEGOTIABLE",
        "skills": ["Python", "SQL"],
        "requirements": "Solid engineering background",
    }
    payload.update(overrides)
    return payload


@pytest.fixture
def clean_synthetic_data():
    yield
    db = SessionLocal()
    try:
        db.query(Job).filter(Job.company_name == COMPANY_NAME).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


@pytest.fixture
def fixture_taxonomy():
    db = SessionLocal()
    suffix = uuid.uuid4().hex.upper()
    try:
        industry = CVIndustryGroup(
            code=f"POLICY_IND_{suffix}",
            display_name="Policy Industry",
            is_active=True,
            sort_order=100,
        )
        db.add(industry)
        db.flush()

        # Position 1: Empty policy (backward compat)
        pos_empty = CVJobPosition(
            code=f"POLICY_POS_EMPTY_{suffix}",
            display_name="Position No Policy",
            is_active=True,
            sort_order=100,
            industry_groups=[industry],
        )
        # Position 2: Configured policy (INTERN, JUNIOR) with default_level JUNIOR
        pos_configured = CVJobPosition(
            code=f"POLICY_POS_CONF_{suffix}",
            display_name="Position With Policy",
            is_active=True,
            sort_order=101,
            default_level=JobLevel.JUNIOR,
            industry_groups=[industry],
        )
        db.add_all([pos_empty, pos_configured])
        db.flush()

        lvl1 = CVJobPositionAllowedLevel(job_position_id=pos_configured.id, level=JobLevel.INTERN)
        lvl2 = CVJobPositionAllowedLevel(job_position_id=pos_configured.id, level=JobLevel.JUNIOR)
        db.add_all([lvl1, lvl2])
        db.commit()

        yield {
            "industry_id": str(industry.id),
            "industry_code": industry.code,
            "pos_empty_id": str(pos_empty.id),
            "pos_empty_code": pos_empty.code,
            "pos_conf_id": str(pos_configured.id),
            "pos_conf_code": pos_configured.code,
        }
    finally:
        # Cleanup
        db.rollback()
        for code in [f"POLICY_POS_EMPTY_{suffix}", f"POLICY_POS_CONF_{suffix}"]:
            pos = db.query(CVJobPosition).filter(CVJobPosition.code == code).first()
            if pos:
                db.delete(pos)
        ind = db.query(CVIndustryGroup).filter(CVIndustryGroup.code == f"POLICY_IND_{suffix}").first()
        if ind:
            db.delete(ind)
        db.commit()
        db.close()


def test_empty_policy_maintains_backward_compatibility(fixture_taxonomy, clean_synthetic_data):
    """If position has no policy, all levels are allowed."""
    recruiter = _recruiter_token()
    ind_id = fixture_taxonomy["industry_id"]
    pos_id = fixture_taxonomy["pos_empty_id"]

    for level in ["INTERN", "JUNIOR", "STAFF", "SENIOR", "LEAD", "MANAGER", "DIRECTOR", "EXECUTIVE"]:
        res = client.post(
            RECRUITER_JOBS_BASE,
            json=_job_payload(ind_id, pos_id, level=level, title=f"Job for {level}"),
            headers=_headers(recruiter),
        )
        assert res.status_code == 201, f"Failed for level {level}: {res.text}"
        assert res.json()["level"] == level


def test_admin_default_level_must_belong_to_allowed_levels(fixture_taxonomy):
    """Admin cannot set default_level that is not in allowed_levels."""
    admin = _admin_token()
    ind_code = fixture_taxonomy["industry_code"]
    suffix = uuid.uuid4().hex.upper()

    # 1. Attempt to create position with default not in allowed
    create_bad = client.post(
        f"{ADMIN_BASE}/positions",
        json={
            "code": f"ADMIN_TEST_BAD_{suffix}",
            "display_name": "Bad Default Position",
            "industry_codes": [ind_code],
            "allowed_levels": ["INTERN", "JUNIOR"],
            "default_level": "SENIOR",
        },
        headers=_headers(admin),
    )
    assert create_bad.status_code == 422

    # 2. Attempt to create position with default but empty allowed_levels
    create_empty_allowed = client.post(
        f"{ADMIN_BASE}/positions",
        json={
            "code": f"ADMIN_TEST_EMPTY_{suffix}",
            "display_name": "Empty Allowed Position",
            "industry_codes": [ind_code],
            "allowed_levels": [],
            "default_level": "JUNIOR",
        },
        headers=_headers(admin),
    )
    assert create_empty_allowed.status_code == 422

    # 3. Create position with valid default_level
    create_good = client.post(
        f"{ADMIN_BASE}/positions",
        json={
            "code": f"ADMIN_TEST_GOOD_{suffix}",
            "display_name": "Good Default Position",
            "industry_codes": [ind_code],
            "allowed_levels": ["INTERN", "JUNIOR"],
            "default_level": "INTERN",
        },
        headers=_headers(admin),
    )
    assert create_good.status_code == 201
    good_id = create_good.json()["id"]
    assert create_good.json()["allowed_levels"] == ["INTERN", "JUNIOR"]
    assert create_good.json()["default_level"] == "INTERN"

    # 4. Attempt to update position with default not in allowed
    update_bad = client.patch(
        f"{ADMIN_BASE}/positions/{good_id}",
        json={"default_level": "EXECUTIVE"},
        headers=_headers(admin),
    )
    assert update_bad.status_code == 422
    assert update_bad.json()["detail"]["code"] == "INVALID_DEFAULT_LEVEL"

    # 5. Clean up created position
    db = SessionLocal()
    try:
        item = db.get(CVJobPosition, uuid.UUID(good_id))
        if item:
            db.delete(item)
            db.commit()
    finally:
        db.close()


def test_admin_requires_explicit_level_policy_for_new_or_changed_positions(fixture_taxonomy):
    """New policies cannot use an ambiguous empty list; legacy DB rows remain readable."""
    admin = _admin_token()
    ind_code = fixture_taxonomy["industry_code"]
    suffix = uuid.uuid4().hex.upper()

    create_without_policy = client.post(
        f"{ADMIN_BASE}/positions",
        json={
            "code": f"POLICY_REQUIRED_{suffix}",
            "display_name": "Position Requiring Policy",
            "industry_codes": [ind_code],
            "allowed_levels": [],
            "default_level": None,
        },
        headers=_headers(admin),
    )
    assert create_without_policy.status_code == 422
    assert create_without_policy.json()["detail"]["code"] == "POSITION_LEVEL_POLICY_REQUIRED"

    update_to_empty_policy = client.patch(
        f"{ADMIN_BASE}/positions/{fixture_taxonomy['pos_conf_id']}",
        json={"allowed_levels": [], "default_level": None},
        headers=_headers(admin),
    )
    assert update_to_empty_policy.status_code == 422
    assert update_to_empty_policy.json()["detail"]["code"] == "POSITION_LEVEL_POLICY_REQUIRED"

    # An unrelated update of a legacy position with no policy remains backward compatible.
    update_legacy_name = client.patch(
        f"{ADMIN_BASE}/positions/{fixture_taxonomy['pos_empty_id']}",
        json={"display_name": "Legacy Position Updated"},
        headers=_headers(admin),
    )
    assert update_legacy_name.status_code == 200
    assert update_legacy_name.json()["allowed_levels"] == []


def test_recruiter_rejects_incompatible_level_combination(fixture_taxonomy, clean_synthetic_data):
    """Recruiter job creation/update rejects levels not permitted by the policy."""
    recruiter = _recruiter_token()
    ind_id = fixture_taxonomy["industry_id"]
    pos_id = fixture_taxonomy["pos_conf_id"]  # Only INTERN, JUNIOR allowed

    # Attempt to create job with SENIOR
    res = client.post(
        RECRUITER_JOBS_BASE,
        json=_job_payload(ind_id, pos_id, level="SENIOR"),
        headers=_headers(recruiter),
    )
    assert res.status_code == 422
    detail = res.json()["detail"]
    assert detail["code"] == "JOB_LEVEL_NOT_ALLOWED"
    assert "SENIOR" in detail["message"]
    assert "INTERN" in detail["allowed_levels"]
    assert "JUNIOR" in detail["allowed_levels"]

    # Attempt to create job with EXECUTIVE
    res_exec = client.post(
        RECRUITER_JOBS_BASE,
        json=_job_payload(ind_id, pos_id, level="EXECUTIVE"),
        headers=_headers(recruiter),
    )
    assert res_exec.status_code == 422
    assert res_exec.json()["detail"]["code"] == "JOB_LEVEL_NOT_ALLOWED"


def test_recruiter_accepts_compatible_level_combination(fixture_taxonomy, clean_synthetic_data):
    """Recruiter job creation/update accepts allowed levels."""
    recruiter = _recruiter_token()
    ind_id = fixture_taxonomy["industry_id"]
    pos_id = fixture_taxonomy["pos_conf_id"]  # Only INTERN, JUNIOR allowed

    # Create job with JUNIOR
    res = client.post(
        RECRUITER_JOBS_BASE,
        json=_job_payload(ind_id, pos_id, level="JUNIOR"),
        headers=_headers(recruiter),
    )
    assert res.status_code == 201
    job_id = res.json()["id"]
    assert res.json()["level"] == "JUNIOR"

    # Update job to INTERN (also allowed)
    update_res = client.patch(
        f"{RECRUITER_JOBS_BASE}/{job_id}",
        json={"level": "INTERN"},
        headers=_headers(recruiter),
    )
    assert update_res.status_code == 200
    assert update_res.json()["level"] == "INTERN"

    # Update job to SENIOR (not allowed)
    update_bad = client.patch(
        f"{RECRUITER_JOBS_BASE}/{job_id}",
        json={"level": "SENIOR"},
        headers=_headers(recruiter),
    )
    assert update_bad.status_code == 422
    assert update_bad.json()["detail"]["code"] == "JOB_LEVEL_NOT_ALLOWED"


def test_existing_jobs_not_modified_when_policy_changes(fixture_taxonomy, clean_synthetic_data):
    """Policy change warns about incompatible existing jobs but NEVER automatically modifies them."""
    admin = _admin_token()
    recruiter = _recruiter_token()
    ind_id = fixture_taxonomy["industry_id"]
    pos_id = fixture_taxonomy["pos_empty_id"]  # starts with NO policy

    # Create a job with SENIOR level when position has no policy
    created = client.post(
        RECRUITER_JOBS_BASE,
        json=_job_payload(ind_id, pos_id, level="SENIOR"),
        headers=_headers(recruiter),
    )
    assert created.status_code == 201
    job_id = created.json()["id"]
    assert created.json()["level"] == "SENIOR"

    # Now admin configures policy on this position: only INTERN is allowed
    patch_res = client.patch(
        f"{ADMIN_BASE}/positions/{pos_id}",
        json={"allowed_levels": ["INTERN"], "default_level": "INTERN"},
        headers=_headers(admin),
    )
    assert patch_res.status_code == 200
    # Incompatible jobs count must reflect the old SENIOR job
    assert patch_res.json()["incompatible_jobs_count"] >= 1

    # Verify old job in DB was NOT modified!
    db = SessionLocal()
    try:
        job = db.get(Job, uuid.UUID(job_id))
        assert job is not None
        assert job.level == JobLevel.SENIOR  # Unchanged!
    finally:
        db.close()

    # Recruiter can still fetch old job detail
    detail = client.get(f"{RECRUITER_JOBS_BASE}/{job_id}", headers=_headers(recruiter))
    assert detail.status_code == 200
    assert detail.json()["level"] == "SENIOR"


def test_changing_policy_does_not_affect_matching_score():
    """Verify that position allowed_levels and default_level do not alter matching input or score."""
    db = SessionLocal()
    try:
        position = CVJobPosition(
            code=f"MATCH_POS_{uuid.uuid4().hex.upper()}",
            display_name="Match Test Position",
            is_active=True,
        )
        db.add(position)
        db.commit()

        job = Job(
            title="Python Developer",
            description="Build scalable web applications with Python and FastAPI.",
            company_name="Matching QA",
            location="Remote",
            level=JobLevel.SENIOR,
            job_position_id=position.id,
            skills=["Python", "FastAPI", "PostgreSQL"],
            requirements="3+ years of Python",
            vacancies=1,
        )
        db.add(job)
        db.commit()
        db.refresh(job)

        cv = CV(
            id=uuid.uuid4(),
            candidate_id=uuid.uuid4(),
            source_type="BUILDER",
            title="Senior Python Engineer",
            personal_info={},
            career_objective="Contribute as a Senior Python Engineer",
            educations=[],
            experiences=[],
            skills=[{"name": "Python"}, {"name": "FastAPI"}, {"name": "PostgreSQL"}],
            projects=[],
            certificates=[],
            languages=[],
        )

        canonical_cv = build_cv_matching_input(cv)
        matching_engine = BaselineMatchingEngine()

        # Score before any policy
        input_before = build_job_matching_input(job)
        score_before = matching_engine.match(canonical_cv, input_before).overall_score

        # Now configure policy on the position
        position.default_level = JobLevel.JUNIOR
        position.allowed_level_assignments = [
            CVJobPositionAllowedLevel(job_position_id=position.id, level=JobLevel.JUNIOR),
            CVJobPositionAllowedLevel(job_position_id=position.id, level=JobLevel.STAFF),
        ]
        db.commit()

        # Score after policy configuration
        input_after = build_job_matching_input(job)
        score_after = matching_engine.match(canonical_cv, input_after).overall_score

        assert input_before.semantic_text == input_after.semantic_text
        assert input_before.model_dump(mode="json") == input_after.model_dump(mode="json")
        assert score_before == score_after

        # Clean up
        db.delete(job)
        db.delete(position)
        db.commit()
    finally:
        db.close()


def test_public_taxonomy_exposes_allowed_levels_and_default(fixture_taxonomy):
    """Public /api/v1/job-taxonomy exposes allowed_levels and default_level for positions."""
    res = client.get(PUBLIC_TAXONOMY_BASE)
    assert res.status_code == 200
    body = res.json()

    ind = next(item for item in body["industries"] if item["code"] == fixture_taxonomy["industry_code"])
    pos_empty = next(p for p in ind["positions"] if p["code"] == fixture_taxonomy["pos_empty_code"])
    pos_conf = next(p for p in ind["positions"] if p["code"] == fixture_taxonomy["pos_conf_code"])

    assert pos_empty["allowed_levels"] == []
    assert pos_empty["default_level"] is None

    assert sorted(pos_conf["allowed_levels"]) == ["INTERN", "JUNIOR"]
    assert pos_conf["default_level"] == "JUNIOR"
