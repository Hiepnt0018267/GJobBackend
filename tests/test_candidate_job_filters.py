import uuid
import pytest
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.main import app
from app.models.cv_template_taxonomy import CVIndustryGroup, CVJobPosition
from app.models.job import (
    EmploymentType,
    ExperienceRequirement,
    Industry,
    Job,
    JobLevel,
    JobStatus,
    SalaryType,
    WorkMode,
)

client = TestClient(app)
BASE = "/api/v1/jobs"


@pytest.fixture
def test_taxonomy_data():
    suffix = uuid.uuid4().hex[:8].upper()
    ind_tech = CVIndustryGroup(
        code=f"TECH_{suffix}",
        display_name=f"Technology {suffix}",
        is_active=True,
        sort_order=100,
    )
    ind_biz = CVIndustryGroup(
        code=f"BIZ_{suffix}",
        display_name=f"Business {suffix}",
        is_active=True,
        sort_order=101,
    )
    ind_inactive = CVIndustryGroup(
        code=f"INACTIVE_IND_{suffix}",
        display_name=f"Inactive Ind {suffix}",
        is_active=False,
        sort_order=102,
    )
    pos_dev = CVJobPosition(
        code=f"DEV_{suffix}",
        display_name=f"Software Developer {suffix}",
        is_active=True,
        sort_order=100,
        industry_groups=[ind_tech],
    )
    pos_sales = CVJobPosition(
        code=f"SALES_{suffix}",
        display_name=f"Sales Rep {suffix}",
        is_active=True,
        sort_order=101,
        industry_groups=[ind_biz],
    )
    pos_inactive = CVJobPosition(
        code=f"INACTIVE_POS_{suffix}",
        display_name=f"Inactive Pos {suffix}",
        is_active=False,
        sort_order=102,
        industry_groups=[ind_tech],
    )

    db = SessionLocal()
    try:
        db.add_all([ind_tech, ind_biz, ind_inactive, pos_dev, pos_sales, pos_inactive])
        db.commit()

        # Create jobs
        # 1. Tech Senior Job
        job_tech_sr = Job(
            title=f"Senior Python Architect {suffix}",
            description="Leading backend systems architecture.",
            company_name=f"TechCorp {suffix}",
            location="Ha Noi",
            employment_type=EmploymentType.FULL_TIME,
            level=JobLevel.SENIOR,
            experience_requirement=ExperienceRequirement.THREE_TO_FIVE_YEARS,
            work_mode=WorkMode.HYBRID,
            industry=Industry.INFORMATION_TECHNOLOGY,
            industry_group_id=ind_tech.id,
            job_position_id=pos_dev.id,
            salary_type=SalaryType.RANGE,
            salary_min=30_000_000,
            salary_max=50_000_000,
            status=JobStatus.APPROVED,
        )
        # 2. Tech Junior Job (title does NOT contain Developer, test structured relation)
        job_tech_jr = Job(
            title=f"Code Specialist Trainee {suffix}",
            description="Developing web services.",
            company_name=f"TechCorp {suffix}",
            location="Ho Chi Minh",
            employment_type=EmploymentType.FULL_TIME,
            level=JobLevel.JUNIOR,
            experience_requirement=ExperienceRequirement.ONE_TO_THREE_YEARS,
            work_mode=WorkMode.ONSITE,
            industry=Industry.INFORMATION_TECHNOLOGY,
            industry_group_id=ind_tech.id,
            job_position_id=pos_dev.id,
            salary_type=SalaryType.RANGE,
            salary_min=15_000_000,
            salary_max=25_000_000,
            status=JobStatus.APPROVED,
        )
        # 3. Biz Senior Job (sales)
        job_biz_sr = Job(
            title=f"Senior Account Executive {suffix}",
            description="Client relationship and sales.",
            company_name=f"BizGroup {suffix}",
            location="Ha Noi",
            employment_type=EmploymentType.FULL_TIME,
            level=JobLevel.SENIOR,
            experience_requirement=ExperienceRequirement.THREE_TO_FIVE_YEARS,
            work_mode=WorkMode.REMOTE,
            industry=Industry.SALES,
            industry_group_id=ind_biz.id,
            job_position_id=pos_sales.id,
            salary_type=SalaryType.NEGOTIABLE,
            status=JobStatus.APPROVED,
        )
        # 4. Legacy Job (no new taxonomy IDs)
        job_legacy = Job(
            title=f"Legacy General Specialist {suffix}",
            description="Legacy role without taxonomy reference.",
            company_name=f"OldCorp {suffix}",
            location="Da Nang",
            employment_type=EmploymentType.FULL_TIME,
            level=JobLevel.STAFF,
            industry=Industry.OTHER,
            industry_group_id=None,
            job_position_id=None,
            salary_type=SalaryType.NEGOTIABLE,
            status=JobStatus.APPROVED,
        )
        # 5. Job with Inactive Position (to test detail view)
        job_with_inactive_pos = Job(
            title=f"Archived Special Role {suffix}",
            description="Role linked to inactive taxonomy.",
            company_name=f"InactiveCorp {suffix}",
            location="Ha Noi",
            status=JobStatus.APPROVED,
            industry_group_id=ind_tech.id,
            job_position_id=pos_inactive.id,
        )

        db.add_all([job_tech_sr, job_tech_jr, job_biz_sr, job_legacy, job_with_inactive_pos])
        db.commit()

        data = {
            "suffix": suffix,
            "ind_tech": ind_tech.code,
            "ind_tech_id": ind_tech.id,
            "ind_biz": ind_biz.code,
            "ind_biz_id": ind_biz.id,
            "ind_inactive": ind_inactive.code,
            "pos_dev": pos_dev.code,
            "pos_dev_id": pos_dev.id,
            "pos_sales": pos_sales.code,
            "pos_inactive": pos_inactive.code,
            "job_tech_sr_id": str(job_tech_sr.id),
            "job_tech_jr_id": str(job_tech_jr.id),
            "job_biz_sr_id": str(job_biz_sr.id),
            "job_legacy_id": str(job_legacy.id),
            "job_with_inactive_pos_id": str(job_with_inactive_pos.id),
        }
    finally:
        db.close()

    yield data

    # Cleanup
    db = SessionLocal()
    try:
        db.query(Job).filter(
            Job.id.in_([
                data["job_tech_sr_id"],
                data["job_tech_jr_id"],
                data["job_biz_sr_id"],
                data["job_legacy_id"],
                data["job_with_inactive_pos_id"],
            ])
        ).delete(synchronize_session=False)

        db.query(CVJobPosition).filter(
            CVJobPosition.code.in_([data["pos_dev"], data["pos_sales"], data["pos_inactive"]])
        ).delete(synchronize_session=False)

        db.query(CVIndustryGroup).filter(
            CVIndustryGroup.code.in_([data["ind_tech"], data["ind_biz"], data["ind_inactive"]])
        ).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


def test_old_filters_preserve_results(test_taxonomy_data):
    """Old industry filter works without change."""
    resp = client.get(f"{BASE}?industry=INFORMATION_TECHNOLOGY&search={test_taxonomy_data['suffix']}")
    assert resp.status_code == 200
    ids = [item["id"] for item in resp.json()["items"]]
    assert test_taxonomy_data["job_tech_sr_id"] in ids
    assert test_taxonomy_data["job_tech_jr_id"] in ids
    assert test_taxonomy_data["job_biz_sr_id"] not in ids


def test_filter_by_new_industry_group(test_taxonomy_data):
    """Filter by new industry_group stable code."""
    resp = client.get(f"{BASE}?industry_group={test_taxonomy_data['ind_tech']}&search={test_taxonomy_data['suffix']}")
    assert resp.status_code == 200
    ids = [item["id"] for item in resp.json()["items"]]
    assert test_taxonomy_data["job_tech_sr_id"] in ids
    assert test_taxonomy_data["job_tech_jr_id"] in ids
    assert test_taxonomy_data["job_biz_sr_id"] not in ids
    assert test_taxonomy_data["job_legacy_id"] not in ids


def test_filter_by_new_job_position_structured_relation(test_taxonomy_data):
    """Filter by job_position uses structured relation, not title string match."""
    # job_tech_jr has title 'Code Specialist Trainee', no 'Developer' word in title
    resp = client.get(f"{BASE}?job_position={test_taxonomy_data['pos_dev']}&search={test_taxonomy_data['suffix']}")
    assert resp.status_code == 200
    ids = [item["id"] for item in resp.json()["items"]]
    assert test_taxonomy_data["job_tech_sr_id"] in ids
    assert test_taxonomy_data["job_tech_jr_id"] in ids
    assert test_taxonomy_data["job_biz_sr_id"] not in ids


def test_combine_position_and_level(test_taxonomy_data):
    """Combine job_position and level."""
    resp = client.get(
        f"{BASE}?job_position={test_taxonomy_data['pos_dev']}&level=SENIOR&search={test_taxonomy_data['suffix']}"
    )
    assert resp.status_code == 200
    ids = [item["id"] for item in resp.json()["items"]]
    assert test_taxonomy_data["job_tech_sr_id"] in ids
    assert test_taxonomy_data["job_tech_jr_id"] not in ids  # junior excluded


def test_combine_all_criteria(test_taxonomy_data):
    """Combine industry_group, job_position, level, experience_requirement, keyword, location."""
    resp = client.get(
        f"{BASE}?industry_group={test_taxonomy_data['ind_tech']}"
        f"&job_position={test_taxonomy_data['pos_dev']}"
        f"&level=SENIOR"
        f"&experience_requirement=THREE_TO_FIVE_YEARS"
        f"&search=Python"
        f"&location=Ha Noi"
    )
    assert resp.status_code == 200
    ids = [item["id"] for item in resp.json()["items"]]
    assert test_taxonomy_data["job_tech_sr_id"] in ids


def test_invalid_taxonomy_code_returns_422(test_taxonomy_data):
    """Unknown taxonomy code returns 422 with stable error code."""
    resp_ind = client.get(f"{BASE}?industry_group=NON_EXISTENT_CODE_XYZ")
    assert resp_ind.status_code == 422
    assert resp_ind.json()["detail"]["code"] == "JOB_TAXONOMY_NOT_FOUND"
    assert resp_ind.json()["detail"]["field"] == "industry_group"

    resp_pos = client.get(f"{BASE}?job_position=NON_EXISTENT_CODE_XYZ")
    assert resp_pos.status_code == 422
    assert resp_pos.json()["detail"]["code"] == "JOB_TAXONOMY_NOT_FOUND"
    assert resp_pos.json()["detail"]["field"] == "job_position"


def test_inactive_taxonomy_code_returns_422(test_taxonomy_data):
    """Inactive taxonomy code returns 422 with stable error code."""
    resp_ind = client.get(f"{BASE}?industry_group={test_taxonomy_data['ind_inactive']}")
    assert resp_ind.status_code == 422
    assert resp_ind.json()["detail"]["code"] == "JOB_TAXONOMY_INACTIVE"
    assert resp_ind.json()["detail"]["field"] == "industry_group"

    resp_pos = client.get(f"{BASE}?job_position={test_taxonomy_data['pos_inactive']}")
    assert resp_pos.status_code == 422
    assert resp_pos.json()["detail"]["code"] == "JOB_TAXONOMY_INACTIVE"
    assert resp_pos.json()["detail"]["field"] == "job_position"


def test_mismatched_industry_and_position_returns_422(test_taxonomy_data):
    """job_position does not belong to industry_group -> 422 JOB_TAXONOMY_MISMATCH."""
    resp = client.get(
        f"{BASE}?industry_group={test_taxonomy_data['ind_biz']}&job_position={test_taxonomy_data['pos_dev']}"
    )
    assert resp.status_code == 422
    assert resp.json()["detail"]["code"] == "JOB_TAXONOMY_MISMATCH"


def test_legacy_jobs_without_taxonomy_appear_in_general_search(test_taxonomy_data):
    """Legacy jobs with null taxonomy IDs still appear in general search."""
    resp = client.get(f"{BASE}?search={test_taxonomy_data['suffix']}")
    assert resp.status_code == 200
    ids = [item["id"] for item in resp.json()["items"]]
    assert test_taxonomy_data["job_legacy_id"] in ids


def test_job_with_inactive_taxonomy_still_viewable_in_detail(test_taxonomy_data):
    """Job referencing inactive taxonomy is still readable on detail endpoint."""
    resp = client.get(f"{BASE}/{test_taxonomy_data['job_with_inactive_pos_id']}")
    assert resp.status_code == 200
    assert resp.json()["id"] == test_taxonomy_data["job_with_inactive_pos_id"]
