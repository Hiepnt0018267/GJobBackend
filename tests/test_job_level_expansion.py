import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.main import app
from app.models.job import Job, JobStatus
from auth_helpers import mark_email_verified


client = TestClient(app)
BASE = "/api/v1/recruiters/jobs"
COMPANY_NAME = "GJob Leadership Level QA"


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _recruiter_token() -> str:
    email = f"job_level_expansion_{uuid.uuid4().hex}@example.com"
    registered = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "password123",
            "full_name": "Leadership Level QA",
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
            "company_description": "Synthetic leadership level fixture",
            "company_address": "Synthetic City",
            "industry": "Technology",
            "company_size": 10,
        },
    )
    assert completed.status_code == 200, completed.text
    return token


def _payload(level: str, title: str) -> dict:
    return {
        "title": title,
        "description": "Synthetic job level contract.",
        "company_name": COMPANY_NAME,
        "location": "Synthetic City",
        "employment_type": "FULL_TIME",
        "level": level,
        "experience_requirement": "MORE_THAN_FIVE_YEARS",
        "work_mode": "HYBRID",
        "industry": "INFORMATION_TECHNOLOGY",
        "vacancies": 1,
        "salary_type": "NEGOTIABLE",
        "skills": ["Leadership"],
        "requirements": "Leadership experience",
    }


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


def test_old_and_leadership_levels_support_create_update_read_and_filter():
    token = _recruiter_token()
    created: dict[str, dict] = {}
    for level in ("STAFF", "DIRECTOR", "EXECUTIVE", "MANAGER"):
        response = client.post(
            BASE,
            json=_payload(level, f"__job_level_expansion__ {level}"),
            headers=_headers(token),
        )
        assert response.status_code == 201, response.text
        assert response.json()["level"] == level
        created[level] = response.json()

    updated = client.patch(
        f"{BASE}/{created['MANAGER']['id']}",
        json={"level": "DIRECTOR"},
        headers=_headers(token),
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["level"] == "DIRECTOR"

    db = SessionLocal()
    try:
        for item in created.values():
            db.get(Job, uuid.UUID(item["id"])).status = JobStatus.APPROVED
        db.commit()
    finally:
        db.close()

    old_read = client.get(f"/api/v1/jobs/{created['STAFF']['id']}")
    assert old_read.status_code == 200
    assert old_read.json()["level"] == "STAFF"

    for level in ("DIRECTOR", "EXECUTIVE"):
        filtered = client.get(
            "/api/v1/jobs",
            params={"level": level, "search": "__job_level_expansion__"},
        )
        assert filtered.status_code == 200, filtered.text
        assert filtered.json()["items"]
        assert all(item["level"] == level for item in filtered.json()["items"])


def test_invalid_job_level_is_rejected_by_create_update_and_filter():
    token = _recruiter_token()
    invalid_create = client.post(
        BASE,
        json=_payload("VICE_PRESIDENT", "__job_level_expansion__ Invalid"),
        headers=_headers(token),
    )
    assert invalid_create.status_code == 422

    valid = client.post(
        BASE,
        json=_payload("MANAGER", "__job_level_expansion__ Valid"),
        headers=_headers(token),
    )
    assert valid.status_code == 201, valid.text
    invalid_update = client.patch(
        f"{BASE}/{valid.json()['id']}",
        json={"level": "VICE_PRESIDENT"},
        headers=_headers(token),
    )
    assert invalid_update.status_code == 422
    assert client.get(
        "/api/v1/jobs", params={"level": "VICE_PRESIDENT"}
    ).status_code == 422
