import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.core.database import SessionLocal
from app.main import app
from app.models.candidate_company_follow import CandidateCompanyFollow
from app.models.job import Job, JobStatus
from app.models.recruiter_profile import RecruiterProfile
from app.models.user import User, UserRole
from auth_helpers import mark_email_verified


client = TestClient(app)
BASE = "/api/v1/candidate/followed-companies"
MARKER = "__company_follow_test__"


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _identity(role: UserRole = UserRole.CANDIDATE) -> dict[str, str]:
    email = f"{MARKER}{role.value.lower()}-{uuid.uuid4().hex}@example.com"
    registration_role = UserRole.CANDIDATE if role is UserRole.ADMIN else role
    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "password123",
            "full_name": f"Company Follow {role.value}",
            "role": registration_role.value,
        },
    )
    assert registration.status_code == 201, registration.text
    mark_email_verified(email)
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "password123"},
    )
    assert login.status_code == 200, login.text
    if role is UserRole.ADMIN:
        db = SessionLocal()
        db.query(User).filter(User.email == email).update({"role": UserRole.ADMIN})
        db.commit()
        db.close()
    return {
        "id": login.json()["user"]["id"],
        "token": login.json()["access_token"],
        "email": email,
    }


def _company(**overrides) -> tuple[RecruiterProfile, dict[str, str]]:
    recruiter = _identity(UserRole.RECRUITER)
    values = {
        "company_name": f"{MARKER} GJob Company",
        "company_logo_url": "https://cdn.example.test/company.png",
        "company_description": "Public company description",
        "company_website": "https://company.example.test",
        "industry": "Công nghệ thông tin",
        "company_address": "Hà Nội",
        "company_size": 120,
    }
    values.update(overrides)
    db = SessionLocal()
    profile = RecruiterProfile(
        user_id=uuid.UUID(recruiter["id"]),
        **values,
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    db.expunge(profile)
    db.close()
    return profile, recruiter


@pytest.fixture(autouse=True)
def cleanup_company_follow_test_data():
    yield
    db = SessionLocal()
    user_ids = [
        row[0]
        for row in db.query(User.id).filter(User.email.like(f"{MARKER}%")).all()
    ]
    profile_ids = [
        row[0]
        for row in db.query(RecruiterProfile.id)
        .filter(RecruiterProfile.user_id.in_(user_ids))
        .all()
    ] if user_ids else []
    if user_ids:
        db.query(CandidateCompanyFollow).filter(
            CandidateCompanyFollow.candidate_id.in_(user_ids)
        ).delete(synchronize_session=False)
    if profile_ids:
        db.query(CandidateCompanyFollow).filter(
            CandidateCompanyFollow.recruiter_profile_id.in_(profile_ids)
        ).delete(synchronize_session=False)
        db.query(RecruiterProfile).filter(
            RecruiterProfile.id.in_(profile_ids)
        ).delete(synchronize_session=False)
    if user_ids:
        db.query(User).filter(User.id.in_(user_ids)).delete(synchronize_session=False)
    db.commit()
    db.close()


def test_candidate_can_follow_get_status_and_unfollow_idempotently():
    candidate = _identity()
    company, _ = _company()
    headers = _headers(candidate["token"])

    initial = client.get(f"{BASE}/{company.id}", headers=headers)
    first = client.post(f"{BASE}/{company.id}", headers=headers)
    duplicate = client.post(f"{BASE}/{company.id}", headers=headers)
    removed = client.delete(f"{BASE}/{company.id}", headers=headers)
    removed_again = client.delete(f"{BASE}/{company.id}", headers=headers)

    assert initial.status_code == 200
    assert initial.json() == {
        "company_id": str(company.id),
        "is_following": False,
        "follower_count": 0,
    }
    assert first.status_code == 200
    assert first.json()["is_following"] is True
    assert first.json()["follower_count"] == 1
    assert duplicate.status_code == 200
    assert duplicate.json() == first.json()
    assert removed.status_code == 200
    assert removed.json()["is_following"] is False
    assert removed.json()["follower_count"] == 0
    assert removed_again.status_code == 200
    assert removed_again.json() == removed.json()

    db = SessionLocal()
    assert db.query(CandidateCompanyFollow).filter(
        CandidateCompanyFollow.candidate_id == uuid.UUID(candidate["id"]),
        CandidateCompanyFollow.recruiter_profile_id == company.id,
    ).count() == 0
    db.close()


def test_follower_count_and_paginated_list_are_candidate_owned_and_public():
    first_candidate = _identity()
    second_candidate = _identity()
    first_company, first_recruiter = _company(company_name="First Public Company")
    second_company, _ = _company(company_name="Second Public Company")

    first_headers = _headers(first_candidate["token"])
    second_headers = _headers(second_candidate["token"])
    assert client.post(f"{BASE}/{first_company.id}", headers=first_headers).status_code == 200
    assert client.post(f"{BASE}/{first_company.id}", headers=second_headers).status_code == 200
    assert client.post(f"{BASE}/{second_company.id}", headers=first_headers).status_code == 200

    status_response = client.get(f"{BASE}/{first_company.id}", headers=first_headers)
    assert status_response.json()["follower_count"] == 2

    first_page = client.get(
        BASE,
        params={"page": 1, "page_size": 1},
        headers=first_headers,
    )
    second_page = client.get(
        BASE,
        params={"page": 2, "page_size": 1},
        headers=first_headers,
    )
    assert first_page.status_code == 200, first_page.text
    assert first_page.json()["total"] == 2
    assert first_page.json()["total_pages"] == 2
    assert len(first_page.json()["items"]) == 1
    assert len(second_page.json()["items"]) == 1
    combined = first_page.json()["items"] + second_page.json()["items"]
    by_id = {item["company"]["id"]: item for item in combined}
    first_item = by_id[str(first_company.id)]
    assert first_item["company"] == {
        "id": str(first_company.id),
        "name": "First Public Company",
        "logo_url": "https://cdn.example.test/company.png",
        "description": "Public company description",
        "website": "https://company.example.test",
        "industry": "Công nghệ thông tin",
        "address": "Hà Nội",
        "size": 120,
    }
    assert first_item["follower_count"] == 2
    assert first_item["active_job_count"] == 0
    serialized = first_page.text + second_page.text
    assert first_recruiter["email"] not in serialized
    assert first_recruiter["id"] not in serialized
    assert "password" not in serialized


def test_followed_company_list_counts_only_approved_jobs():
    candidate = _identity()
    company, recruiter = _company(company_name="Approved jobs only company")
    headers = _headers(candidate["token"])
    db = SessionLocal()
    try:
        for status in (JobStatus.APPROVED, JobStatus.PENDING, JobStatus.REJECTED, JobStatus.CLOSED):
            db.add(Job(
                recruiter_id=uuid.UUID(recruiter["id"]),
                title=f"{MARKER} {status.value}",
                company_name="Approved jobs only company",
                description="Synthetic job for company follow API testing.",
                requirements="Synthetic requirements.",
                location="Ha Noi",
                status=status,
            ))
        db.commit()
    finally:
        db.close()

    assert client.post(f"{BASE}/{company.id}", headers=headers).status_code == 200
    response = client.get(BASE, headers=headers)
    assert response.status_code == 200, response.text
    item = next(item for item in response.json()["items"] if item["company"]["id"] == str(company.id))
    assert item["active_job_count"] == 1


def test_guest_recruiter_and_admin_are_denied():
    recruiter = _identity(UserRole.RECRUITER)
    admin = _identity(UserRole.ADMIN)
    company, _ = _company()
    endpoints = [
        ("get", BASE),
        ("get", f"{BASE}/{company.id}"),
        ("post", f"{BASE}/{company.id}"),
        ("delete", f"{BASE}/{company.id}"),
    ]

    for method, endpoint in endpoints:
        assert client.request(method, endpoint).status_code == 401
        assert client.request(
            method,
            endpoint,
            headers=_headers(recruiter["token"]),
        ).status_code == 403
        assert client.request(
            method,
            endpoint,
            headers=_headers(admin["token"]),
        ).status_code == 403


def test_missing_and_non_recruiter_company_profiles_return_stable_404():
    candidate = _identity()
    headers = _headers(candidate["token"])
    missing_id = uuid.uuid4()

    for method in ("get", "post", "delete"):
        missing = client.request(method, f"{BASE}/{missing_id}", headers=headers)
        assert missing.status_code == 404
        assert missing.json()["detail"]["code"] == "COMPANY_NOT_FOUND"

    fake_owner = _identity(UserRole.CANDIDATE)
    db = SessionLocal()
    invalid_profile = RecruiterProfile(
        user_id=uuid.UUID(fake_owner["id"]),
        company_name="Not A Recruiter Company",
    )
    db.add(invalid_profile)
    db.commit()
    db.refresh(invalid_profile)
    invalid_profile_id = invalid_profile.id
    db.close()

    invalid = client.post(f"{BASE}/{invalid_profile_id}", headers=headers)
    assert invalid.status_code == 404
    assert invalid.json()["detail"]["code"] == "COMPANY_NOT_FOUND"


def test_follow_request_rejects_unknown_fields():
    candidate = _identity()
    company, _ = _company()
    response = client.post(
        f"{BASE}/{company.id}",
        json={"notify_new_jobs": True},
        headers=_headers(candidate["token"]),
    )
    assert response.status_code == 422


def test_database_unique_constraint_prevents_duplicate_follows():
    candidate = _identity()
    company, _ = _company()
    candidate_id = uuid.UUID(candidate["id"])
    db = SessionLocal()
    try:
        db.add(CandidateCompanyFollow(
            candidate_id=candidate_id,
            recruiter_profile_id=company.id,
        ))
        db.commit()
        db.add(CandidateCompanyFollow(
            candidate_id=candidate_id,
            recruiter_profile_id=company.id,
        ))
        with pytest.raises(IntegrityError):
            db.commit()
    finally:
        db.rollback()
        db.close()


def test_follows_cascade_when_candidate_or_recruiter_profile_is_deleted():
    deleted_candidate = _identity()
    surviving_candidate = _identity()
    first_company, _ = _company(company_name="Candidate Cascade Company")
    second_company, _ = _company(company_name="Profile Cascade Company")
    assert client.post(
        f"{BASE}/{first_company.id}",
        headers=_headers(deleted_candidate["token"]),
    ).status_code == 200
    assert client.post(
        f"{BASE}/{second_company.id}",
        headers=_headers(surviving_candidate["token"]),
    ).status_code == 200

    db = SessionLocal()
    db.query(User).filter(
        User.id == uuid.UUID(deleted_candidate["id"])
    ).delete(synchronize_session=False)
    db.query(RecruiterProfile).filter(
        RecruiterProfile.id == second_company.id
    ).delete(synchronize_session=False)
    db.commit()
    assert db.query(CandidateCompanyFollow).filter(
        CandidateCompanyFollow.candidate_id == uuid.UUID(deleted_candidate["id"])
    ).count() == 0
    assert db.query(CandidateCompanyFollow).filter(
        CandidateCompanyFollow.recruiter_profile_id == second_company.id
    ).count() == 0
    db.close()
