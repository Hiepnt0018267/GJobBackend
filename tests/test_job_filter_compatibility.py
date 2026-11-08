"""Tests for Job Filter Compatibility and Deprecation Contracts (JOB-EXPERIENCE-LEVEL-MIGRATION-01).

Mandatory tests:
- API cũ trong giai đoạn tương thích:
  - filter experience_level tiếp tục đọc trường experience_level (không âm thầm biến đổi thành level).
  - filter level tiếp tục đọc trường level.
  - OpenAPI schema chứa metadata deprecated=True cho experience_level.
- Luồng ghi mới (JobCreateRequest, JobUpdateRequest) từ chối experience_level (extra='forbid').
- Không tự động chuyển đổi semantics (ENTRY != [INTERN, JUNIOR]; MID != [STAFF, SENIOR]).
"""

import uuid
import pytest
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.main import app
from app.models.job import (
    EmploymentType,
    ExperienceLevel,
    ExperienceRequirement,
    Job,
    JobLevel,
    JobStatus,
    SalaryType,
)
from app.schemas.job import JobCreateRequest, JobUpdateRequest

client = TestClient(app)


def test_openapi_schema_marks_experience_level_as_deprecated():
    response = client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()

    # Public list jobs endpoint
    jobs_get_params = schema["paths"]["/api/v1/jobs"]["get"]["parameters"]
    exp_param = next(p for p in jobs_get_params if p["name"] == "experience_level")
    assert exp_param["deprecated"] is True
    assert "Deprecated" in exp_param.get("description", "")

    # Job recommendations endpoint
    rec_get_params = schema["paths"]["/api/v1/candidate/jobs/recommendations"]["get"]["parameters"]
    rec_exp_param = next(p for p in rec_get_params if p["name"] == "experience_level")
    assert rec_exp_param["deprecated"] is True


def test_write_endpoints_forbid_experience_level():
    # JobCreateRequest has extra="forbid"
    with pytest.raises(Exception):
        JobCreateRequest(
            title="Software Engineer",
            description="Build cool things",
            company_name="Tech Corp",
            salary_type=SalaryType.NEGOTIABLE,
            vacancies=1,
            requirements="Python",
            experience_level="SENIOR",  # Forbidden extra field!
        )

    with pytest.raises(Exception):
        JobUpdateRequest(
            experience_level="SENIOR",  # Forbidden extra field!
        )


def test_filter_compatibility_reads_respective_fields_independently():
    db = SessionLocal()
    unique_suffix = str(uuid.uuid4())[:8]

    # Create Job A: experience_level='ENTRY', level='JUNIOR'
    job_a = Job(
        title=f"Dev A {unique_suffix}",
        description="Desc A",
        company_name="Corp A",
        status=JobStatus.APPROVED,
        salary_currency="VND",
        vacancies=1,
        experience_level=ExperienceLevel.ENTRY,
        level=JobLevel.JUNIOR,
    )
    # Create Job B: experience_level='SENIOR', level='SENIOR'
    job_b = Job(
        title=f"Dev B {unique_suffix}",
        description="Desc B",
        company_name="Corp B",
        status=JobStatus.APPROVED,
        salary_currency="VND",
        vacancies=1,
        experience_level=ExperienceLevel.SENIOR,
        level=JobLevel.SENIOR,
    )
    # Create Job C: experience_level=None, level='INTERN'
    job_c = Job(
        title=f"Dev C {unique_suffix}",
        description="Desc C",
        company_name="Corp C",
        status=JobStatus.APPROVED,
        salary_currency="VND",
        vacancies=1,
        experience_level=None,
        level=JobLevel.INTERN,
    )

    db.add_all([job_a, job_b, job_c])
    db.commit()

    try:
        # 1. Filter by experience_level=ENTRY
        # Must return Job A ONLY (not Job C, even though Job C is INTERN).
        # Rule 6: Không tự động chuyển filter legacy experience_level=ENTRY thành level IN (INTERN, JUNIOR)
        resp_entry = client.get(f"/api/v1/jobs?search={unique_suffix}&experience_level=ENTRY")
        assert resp_entry.status_code == 200
        items_entry = resp_entry.json()["items"]
        titles_entry = [j["title"] for j in items_entry]
        assert f"Dev A {unique_suffix}" in titles_entry
        assert f"Dev C {unique_suffix}" not in titles_entry

        # 2. Filter by level=INTERN
        # Must return Job C ONLY
        resp_intern = client.get(f"/api/v1/jobs?search={unique_suffix}&level=INTERN")
        assert resp_intern.status_code == 200
        items_intern = resp_intern.json()["items"]
        titles_intern = [j["title"] for j in items_intern]
        assert f"Dev C {unique_suffix}" in titles_intern
        assert f"Dev A {unique_suffix}" not in titles_intern

        # 3. Filter by level=SENIOR
        resp_senior = client.get(f"/api/v1/jobs?search={unique_suffix}&level=SENIOR")
        assert resp_senior.status_code == 200
        items_senior = resp_senior.json()["items"]
        titles_senior = [j["title"] for j in items_senior]
        assert f"Dev B {unique_suffix}" in titles_senior
        assert f"Dev A {unique_suffix}" not in titles_senior

    finally:
        db.delete(job_a)
        db.delete(job_b)
        db.delete(job_c)
        db.commit()
        db.close()
