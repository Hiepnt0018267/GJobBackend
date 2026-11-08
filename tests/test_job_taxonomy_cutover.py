"""Tests for Job Taxonomy Cutover (JOB-TAXONOMY-CUTOVER-01).

Verifies that:
1. Legacy queries (?industry=...) continue to function without regressions.
2. New taxonomy queries (?industry_group=..., ?job_position=...) work seamlessly.
3. Unmapped jobs remain visible in general searches.
4. Jobs referencing inactive taxonomy remain readable via public detail and list.
5. Admin taxonomy stats endpoint (/admin/job-taxonomy/stats) accurately counts mapped,
   unmapped, and inactive reference jobs.
6. Public job detail and list endpoints return populated industry_group_taxonomy and
   job_position_taxonomy objects.
7. Matching baseline mapper remains untouched and identical.
"""

import uuid
import pytest
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.main import app
from app.models.cv_template_taxonomy import CVIndustryGroup, CVJobPosition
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
from app.models.user import User, UserRole
from app.services.matching_input_mapper import build_job_matching_input

client = TestClient(app)
JOBS_BASE = "/api/v1/jobs"
ADMIN_TAXONOMY_BASE = "/api/v1/admin/job-taxonomy"


def _admin_token() -> str:
    db = SessionLocal()
    try:
        user = User(
            email=f"admin_cutover_{uuid.uuid4().hex[:8]}@example.com",
            password_hash=hash_password("password123"),
            full_name="Cutover Admin",
            role=UserRole.ADMIN,
            email_verified=True,
        )
        db.add(user)
        db.commit()
        email = user.email
    finally:
        db.close()
    res = client.post("/api/v1/auth/login", json={"email": email, "password": "password123"})
    assert res.status_code == 200
    return res.json()["access_token"]


@pytest.fixture
def cutover_fixture():
    db = SessionLocal()
    suffix = uuid.uuid4().hex[:8].upper()

    ind_active = CVIndustryGroup(
        code=f"CUTOVER_IND_{suffix}",
        display_name=f"Ngành Hoạt Động {suffix}",
        is_active=True,
        sort_order=10,
    )
    ind_inactive = CVIndustryGroup(
        code=f"CUTOVER_INACT_IND_{suffix}",
        display_name=f"Ngành Tạm Ẩn {suffix}",
        is_active=False,
        sort_order=20,
    )
    pos_active = CVJobPosition(
        code=f"CUTOVER_POS_{suffix}",
        display_name=f"Vị Trí Hoạt Động {suffix}",
        is_active=True,
        sort_order=10,
        industry_groups=[ind_active],
    )
    pos_inactive = CVJobPosition(
        code=f"CUTOVER_INACT_POS_{suffix}",
        display_name=f"Vị Trí Tạm Ẩn {suffix}",
        is_active=False,
        sort_order=20,
        industry_groups=[ind_inactive],
    )
    db.add_all([ind_active, ind_inactive, pos_active, pos_inactive])
    db.commit()
    db.refresh(ind_active)
    db.refresh(ind_inactive)
    db.refresh(pos_active)
    db.refresh(pos_inactive)

    recruiter = User(
        email=f"recruiter_cutover_{suffix}@example.com",
        password_hash=hash_password("password123"),
        full_name=f"Recruiter {suffix}",
        role=UserRole.RECRUITER,
        email_verified=True,
    )
    db.add(recruiter)
    db.commit()
    db.refresh(recruiter)

    # 1. Fully mapped job (active taxonomy)
    job_mapped = Job(
        title=f"Kỹ sư Phần mềm {suffix}",
        description="Lập trình hệ thống backend",
        requirements="Python, PostgreSQL",
        company_name="Tech Corp",
        status=JobStatus.APPROVED,
        industry=Industry.INFORMATION_TECHNOLOGY,
        industry_group_id=ind_active.id,
        job_position_id=pos_active.id,
        level=JobLevel.SENIOR,
        vacancies=2,
        salary_type=SalaryType.NEGOTIABLE,
        salary_currency="VND",
        recruiter_id=recruiter.id,
    )
    # 2. Unmapped legacy job (null taxonomy, legacy industry)
    job_unmapped = Job(
        title=f"Nhân viên Bán hàng {suffix}",
        description="Tư vấn khách hàng",
        requirements="Giao tiếp tốt",
        company_name="Sales Corp",
        status=JobStatus.APPROVED,
        industry=Industry.SALES,
        industry_group_id=None,
        job_position_id=None,
        level=JobLevel.JUNIOR,
        vacancies=3,
        salary_type=SalaryType.NEGOTIABLE,
        salary_currency="VND",
        recruiter_id=recruiter.id,
    )
    # 3. Job referencing inactive taxonomy
    job_inactive_ref = Job(
        title=f"Vị trí Lưu trữ {suffix}",
        description="Công việc theo danh mục cũ",
        requirements="Kinh nghiệm",
        company_name="Archive Corp",
        status=JobStatus.APPROVED,
        industry=Industry.MANUFACTURING,
        industry_group_id=ind_inactive.id,
        job_position_id=pos_inactive.id,
        level=JobLevel.STAFF,
        vacancies=1,
        salary_type=SalaryType.NEGOTIABLE,
        salary_currency="VND",
        recruiter_id=recruiter.id,
    )
    db.add_all([job_mapped, job_unmapped, job_inactive_ref])
    db.commit()
    db.refresh(job_mapped)
    db.refresh(job_unmapped)
    db.refresh(job_inactive_ref)

    yield {
        "ind_active": ind_active,
        "ind_inactive": ind_inactive,
        "pos_active": pos_active,
        "pos_inactive": pos_inactive,
        "job_mapped": job_mapped,
        "job_unmapped": job_unmapped,
        "job_inactive_ref": job_inactive_ref,
        "recruiter": recruiter,
    }

    # Cleanup
    db.delete(job_mapped)
    db.delete(job_unmapped)
    db.delete(job_inactive_ref)
    db.delete(pos_active)
    db.delete(pos_inactive)
    db.delete(ind_active)
    db.delete(ind_inactive)
    db.delete(recruiter)
    db.commit()
    db.close()


def test_public_job_detail_returns_taxonomy_projections(cutover_fixture):
    job_mapped = cutover_fixture["job_mapped"]
    res = client.get(f"{JOBS_BASE}/{job_mapped.id}")
    assert res.status_code == 200
    data = res.json()

    assert data["industry_group_taxonomy"] is not None
    assert data["industry_group_taxonomy"]["code"] == cutover_fixture["ind_active"].code
    assert data["industry_group_taxonomy"]["display_name"] == cutover_fixture["ind_active"].display_name
    assert data["industry_group_taxonomy"]["is_active"] is True

    assert data["job_position_taxonomy"] is not None
    assert data["job_position_taxonomy"]["code"] == cutover_fixture["pos_active"].code
    assert data["job_position_taxonomy"]["display_name"] == cutover_fixture["pos_active"].display_name
    assert data["job_position_taxonomy"]["is_active"] is True

    # Legacy fields remain intact
    assert data["industry"] == Industry.INFORMATION_TECHNOLOGY.value
    assert data["level"] == JobLevel.SENIOR.value


def test_unmapped_job_detail_returns_null_taxonomy_and_legacy_fields(cutover_fixture):
    job_unmapped = cutover_fixture["job_unmapped"]
    res = client.get(f"{JOBS_BASE}/{job_unmapped.id}")
    assert res.status_code == 200
    data = res.json()

    assert data["industry_group_taxonomy"] is None
    assert data["job_position_taxonomy"] is None
    assert data["industry"] == Industry.SALES.value


def test_inactive_taxonomy_reference_keeps_content_readable(cutover_fixture):
    job_inactive = cutover_fixture["job_inactive_ref"]
    res = client.get(f"{JOBS_BASE}/{job_inactive.id}")
    assert res.status_code == 200
    data = res.json()

    # Content is completely preserved
    assert data["title"] == job_inactive.title
    assert data["description"] == job_inactive.description
    # Inactive taxonomy reference is projected with is_active = False
    assert data["industry_group_taxonomy"] is not None
    assert data["industry_group_taxonomy"]["is_active"] is False
    assert data["job_position_taxonomy"] is not None
    assert data["job_position_taxonomy"]["is_active"] is False


def test_legacy_filter_industry_regression(cutover_fixture):
    job_mapped = cutover_fixture["job_mapped"]
    job_unmapped = cutover_fixture["job_unmapped"]

    # Filter with legacy industry parameter
    res = client.get(f"{JOBS_BASE}?industry=SALES")
    assert res.status_code == 200
    items = res.json()["items"]
    ids = [item["id"] for item in items]
    assert str(job_unmapped.id) in ids
    assert str(job_mapped.id) not in ids


def test_new_taxonomy_filter(cutover_fixture):
    job_mapped = cutover_fixture["job_mapped"]
    ind_code = cutover_fixture["ind_active"].code
    pos_code = cutover_fixture["pos_active"].code

    res = client.get(f"{JOBS_BASE}?industry_group={ind_code}&job_position={pos_code}")
    assert res.status_code == 200
    items = res.json()["items"]
    ids = [item["id"] for item in items]
    assert str(job_mapped.id) in ids


def test_general_search_includes_unmapped_jobs(cutover_fixture):
    job_unmapped = cutover_fixture["job_unmapped"]
    res = client.get(f"{JOBS_BASE}?keyword=B%C3%A1n+h%C3%A0ng")
    assert res.status_code == 200
    items = res.json()["items"]
    ids = [item["id"] for item in items]
    assert str(job_unmapped.id) in ids


def test_admin_taxonomy_stats_endpoint(cutover_fixture):
    token = _admin_token()
    headers = {"Authorization": f"Bearer {token}"}

    res = client.get(f"{ADMIN_TAXONOMY_BASE}/stats", headers=headers)
    assert res.status_code == 200
    stats = res.json()

    assert stats["total_jobs"] >= 3
    assert stats["mapped_jobs"] >= 1
    assert stats["unmapped_jobs"] >= 1
    assert stats["inactive_reference_jobs"] >= 1
    assert stats["total_jobs"] == stats["mapped_jobs"] + stats["unmapped_jobs"]

    # Also verified in the main list endpoint
    list_res = client.get(ADMIN_TAXONOMY_BASE, headers=headers)
    assert list_res.status_code == 200
    body = list_res.json()
    assert "job_stats" in body
    assert body["job_stats"]["total_jobs"] == stats["total_jobs"]


def test_matching_input_mapper_immutability(cutover_fixture):
    job_mapped = cutover_fixture["job_mapped"]
    job_unmapped = cutover_fixture["job_unmapped"]

    mapped_input = build_job_matching_input(job_mapped)
    unmapped_input = build_job_matching_input(job_unmapped)

    # Matching mapper uses title, description, skills, industry enum value, level
    assert mapped_input.title == job_mapped.title
    assert mapped_input.industry == job_mapped.industry.value
    assert mapped_input.level == job_mapped.level.value

    assert unmapped_input.title == job_unmapped.title
    assert unmapped_input.industry == job_unmapped.industry.value
    assert unmapped_input.level == job_unmapped.level.value

