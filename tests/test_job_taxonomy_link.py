import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.main import app
from app.models.cv_template_taxonomy import CVIndustryGroup, CVJobPosition
from app.models.job import Job, JobStatus
from auth_helpers import mark_email_verified


client = TestClient(app)
BASE = "/api/v1/recruiters/jobs"
COMPANY_NAME = "GJob Taxonomy Link QA"


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _recruiter_token() -> str:
    email = f"job_taxonomy_link_{uuid.uuid4().hex}@example.com"
    registered = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "password123",
            "full_name": "Taxonomy Link QA",
            "role": "RECRUITER",
        },
    )
    assert registered.status_code == 201, registered.text
    mark_email_verified(email)
    logged_in = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "password123"},
    )
    assert logged_in.status_code == 200, logged_in.text
    token = logged_in.json()["access_token"]
    completed = client.patch(
        "/api/v1/recruiters/me",
        headers=_headers(token),
        json={
            "phone": "0901234567",
            "company_name": COMPANY_NAME,
            "company_description": "Synthetic taxonomy integration fixture",
            "company_address": "Synthetic City",
            "industry": "Technology",
            "company_size": 10,
        },
    )
    assert completed.status_code == 200, completed.text
    return token


def _payload(**overrides) -> dict:
    payload = {
        "title": "Backend Engineer",
        "description": "Build reliable APIs.",
        "company_name": COMPANY_NAME,
        "location": "Synthetic City",
        "employment_type": "FULL_TIME",
        "level": "JUNIOR",
        "experience_requirement": "ONE_TO_THREE_YEARS",
        "work_mode": "HYBRID",
        "industry": "INFORMATION_TECHNOLOGY",
        "vacancies": 1,
        "salary_type": "NEGOTIABLE",
        "skills": ["Python", "FastAPI"],
        "requirements": "Python experience",
    }
    payload.update(overrides)
    return payload


@pytest.fixture(autouse=True)
def clean_synthetic_jobs():
    yield
    db = SessionLocal()
    try:
        db.query(Job).filter(Job.company_name == COMPANY_NAME).delete(
            synchronize_session=False
        )
        db.commit()
    finally:
        db.close()


@pytest.fixture
def taxonomy_pair():
    suffix = uuid.uuid4().hex.upper()
    primary = CVIndustryGroup(
        code=f"LINK_PRIMARY_{suffix}",
        display_name="Primary synthetic industry",
        is_active=True,
        sort_order=99_990,
    )
    secondary = CVIndustryGroup(
        code=f"LINK_SECONDARY_{suffix}",
        display_name="Secondary synthetic industry",
        is_active=True,
        sort_order=99_991,
    )
    position = CVJobPosition(
        code=f"LINK_POSITION_{suffix}",
        display_name="Synthetic position",
        is_active=True,
        sort_order=99_990,
        industry_groups=[primary],
    )
    db = SessionLocal()
    try:
        db.add_all([primary, secondary, position])
        db.commit()
        values = {
            "primary_id": primary.id,
            "secondary_id": secondary.id,
            "position_id": position.id,
            "primary_code": primary.code,
        }
    finally:
        db.close()

    yield values

    db = SessionLocal()
    try:
        db.query(Job).filter(
            Job.industry_group_id.in_([values["primary_id"], values["secondary_id"]])
        ).delete(synchronize_session=False)
        stored_position = db.get(CVJobPosition, values["position_id"])
        if stored_position is not None:
            db.delete(stored_position)
        for industry_id in (values["primary_id"], values["secondary_id"]):
            stored_industry = db.get(CVIndustryGroup, industry_id)
            if stored_industry is not None:
                db.delete(stored_industry)
        db.commit()
    finally:
        db.close()


def test_legacy_client_and_null_taxonomy_jobs_remain_compatible():
    token = _recruiter_token()
    created = client.post(BASE, json=_payload(), headers=_headers(token))
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["industry_group_id"] is None
    assert body["job_position_id"] is None

    read = client.get(f"{BASE}/{body['id']}", headers=_headers(token))
    assert read.status_code == 200
    assert read.json()["industry_group_id"] is None
    assert read.json()["job_position_id"] is None

    extra = client.post(
        BASE,
        json=_payload(unknown_taxonomy_field=True),
        headers=_headers(token),
    )
    assert extra.status_code == 422


def test_valid_pair_is_persisted_and_unrelated_pair_has_stable_error(taxonomy_pair):
    token = _recruiter_token()
    valid = client.post(
        BASE,
        json=_payload(
            industry_group_id=str(taxonomy_pair["primary_id"]),
            job_position_id=str(taxonomy_pair["position_id"]),
        ),
        headers=_headers(token),
    )
    assert valid.status_code == 201, valid.text
    assert valid.json()["industry_group_id"] == str(taxonomy_pair["primary_id"])
    assert valid.json()["job_position_id"] == str(taxonomy_pair["position_id"])

    mismatch = client.post(
        BASE,
        json=_payload(
            industry_group_id=str(taxonomy_pair["secondary_id"]),
            job_position_id=str(taxonomy_pair["position_id"]),
        ),
        headers=_headers(token),
    )
    assert mismatch.status_code == 422
    assert mismatch.json()["detail"]["code"] == "JOB_TAXONOMY_MISMATCH"

    unknown = client.post(
        BASE,
        json=_payload(industry_group_id=str(uuid.uuid4())),
        headers=_headers(token),
    )
    assert unknown.status_code == 422
    assert unknown.json()["detail"]["code"] == "JOB_TAXONOMY_NOT_FOUND"


def test_partial_update_can_link_or_clear_taxonomy_and_rejects_mismatch(
    taxonomy_pair,
):
    token = _recruiter_token()
    created = client.post(BASE, json=_payload(), headers=_headers(token))
    assert created.status_code == 201, created.text
    job_url = f"{BASE}/{created.json()['id']}"

    linked = client.patch(
        job_url,
        json={
            "industry_group_id": str(taxonomy_pair["primary_id"]),
            "job_position_id": str(taxonomy_pair["position_id"]),
        },
        headers=_headers(token),
    )
    assert linked.status_code == 200, linked.text
    assert linked.json()["job_position_id"] == str(taxonomy_pair["position_id"])

    mismatch = client.patch(
        job_url,
        json={"industry_group_id": str(taxonomy_pair["secondary_id"])},
        headers=_headers(token),
    )
    assert mismatch.status_code == 422
    assert mismatch.json()["detail"]["code"] == "JOB_TAXONOMY_MISMATCH"

    cleared = client.patch(
        job_url,
        json={"industry_group_id": None, "job_position_id": None},
        headers=_headers(token),
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["industry_group_id"] is None
    assert cleared.json()["job_position_id"] is None


def test_inactive_taxonomy_is_rejected_for_new_data_but_existing_job_is_readable(
    taxonomy_pair,
):
    token = _recruiter_token()
    created = client.post(
        BASE,
        json=_payload(
            industry_group_id=str(taxonomy_pair["primary_id"]),
            job_position_id=str(taxonomy_pair["position_id"]),
        ),
        headers=_headers(token),
    )
    assert created.status_code == 201, created.text

    db = SessionLocal()
    try:
        industry = db.get(CVIndustryGroup, taxonomy_pair["primary_id"])
        position = db.get(CVJobPosition, taxonomy_pair["position_id"])
        position.is_active = False
        job = db.get(Job, uuid.UUID(created.json()["id"]))
        job.status = JobStatus.APPROVED
        db.commit()
    finally:
        db.close()

    rejected_position = client.post(
        BASE,
        json=_payload(
            industry_group_id=str(taxonomy_pair["primary_id"]),
            job_position_id=str(taxonomy_pair["position_id"]),
        ),
        headers=_headers(token),
    )
    assert rejected_position.status_code == 422
    assert rejected_position.json()["detail"] == {
        "code": "JOB_TAXONOMY_INACTIVE",
        "field": "job_position_id",
        "value": str(taxonomy_pair["position_id"]),
    }

    db = SessionLocal()
    try:
        db.get(CVJobPosition, taxonomy_pair["position_id"]).is_active = True
        db.get(CVIndustryGroup, taxonomy_pair["primary_id"]).is_active = False
        db.commit()
    finally:
        db.close()
    rejected_industry = client.post(
        BASE,
        json=_payload(
            industry_group_id=str(taxonomy_pair["primary_id"]),
            job_position_id=str(taxonomy_pair["position_id"]),
        ),
        headers=_headers(token),
    )
    assert rejected_industry.status_code == 422
    assert rejected_industry.json()["detail"]["field"] == "industry_group_id"

    recruiter_read = client.get(
        f"{BASE}/{created.json()['id']}", headers=_headers(token)
    )
    assert recruiter_read.status_code == 200
    assert recruiter_read.json()["industry_group_id"] == str(
        taxonomy_pair["primary_id"]
    )
    public_read = client.get(f"/api/v1/jobs/{created.json()['id']}")
    assert public_read.status_code == 200
    assert public_read.json()["job_position_id"] == str(
        taxonomy_pair["position_id"]
    )


def test_neutral_read_only_endpoint_exposes_only_active_taxonomy(taxonomy_pair):
    visible = client.get("/api/v1/job-taxonomy")
    assert visible.status_code == 200
    industry = next(
        item
        for item in visible.json()["industries"]
        if item["id"] == str(taxonomy_pair["primary_id"])
    )
    assert industry["code"] == taxonomy_pair["primary_code"]
    assert [item["id"] for item in industry["positions"]] == [
        str(taxonomy_pair["position_id"])
    ]
    assert client.post("/api/v1/job-taxonomy", json={}).status_code == 405

    db = SessionLocal()
    try:
        db.get(CVJobPosition, taxonomy_pair["position_id"]).is_active = False
        db.commit()
    finally:
        db.close()
    hidden_position = client.get("/api/v1/job-taxonomy").json()
    industry = next(
        item
        for item in hidden_position["industries"]
        if item["id"] == str(taxonomy_pair["primary_id"])
    )
    assert industry["positions"] == []

    db = SessionLocal()
    try:
        db.get(CVIndustryGroup, taxonomy_pair["primary_id"]).is_active = False
        db.commit()
    finally:
        db.close()
    hidden_industry = client.get("/api/v1/job-taxonomy").json()
    assert all(
        item["id"] != str(taxonomy_pair["primary_id"])
        for item in hidden_industry["industries"]
    )
