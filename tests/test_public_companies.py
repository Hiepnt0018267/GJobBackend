import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.main import app
from app.models.candidate_company_follow import CandidateCompanyFollow
from app.models.job import Job, JobStatus, SalaryType, WorkMode
from app.models.recruiter_profile import RecruiterProfile
from app.models.user import User, UserRole


client = TestClient(app)
BASE = "/api/v1/companies"
MARKER = "__public_company_test__"


def _company(
    *,
    owner_role: UserRole = UserRole.RECRUITER,
    company_name: str = "GJob Public Company",
) -> tuple[RecruiterProfile, uuid.UUID]:
    db = SessionLocal()
    owner = User(
        email=f"{MARKER}{uuid.uuid4().hex}@example.com",
        password_hash="private-password-hash",
        full_name="Private Recruiter Name",
        phone="0901234567",
        role=owner_role,
        email_verified=True,
    )
    db.add(owner)
    db.flush()
    profile = RecruiterProfile(
        user_id=owner.id,
        company_name=company_name,
        company_logo_url="https://cdn.example.test/public-company.png",
        company_website="https://public-company.example.test",
        company_description="Thông tin công khai của công ty.",
        industry="Công nghệ thông tin",
        company_address="Hà Nội",
        company_size=250,
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    owner_id = owner.id
    db.expunge(profile)
    db.close()
    return profile, owner_id


def _job(
    recruiter_id: uuid.UUID,
    *,
    title: str,
    status: JobStatus,
    created_at: datetime | None = None,
) -> Job:
    db = SessionLocal()
    job = Job(
        recruiter_id=recruiter_id,
        title=f"{MARKER}{title}",
        description="Public company job description",
        company_name="Posting Company Name",
        location="Hà Nội",
        salary_type=SalaryType.NEGOTIABLE,
        work_mode=WorkMode.HYBRID,
        status=status,
        created_at=created_at or datetime.now(timezone.utc),
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    db.expunge(job)
    db.close()
    return job


def _followers(company_id: uuid.UUID, count: int) -> list[uuid.UUID]:
    db = SessionLocal()
    candidate_ids: list[uuid.UUID] = []
    for _ in range(count):
        candidate = User(
            email=f"{MARKER}candidate-{uuid.uuid4().hex}@example.com",
            password_hash="private-candidate-password",
            full_name="Private Candidate",
            role=UserRole.CANDIDATE,
            email_verified=True,
        )
        db.add(candidate)
        db.flush()
        candidate_ids.append(candidate.id)
        db.add(CandidateCompanyFollow(
            candidate_id=candidate.id,
            recruiter_profile_id=company_id,
        ))
    db.commit()
    db.close()
    return candidate_ids


@pytest.fixture(autouse=True)
def cleanup_public_company_test_data():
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
        db.query(Job).filter(Job.recruiter_id.in_(user_ids)).delete(
            synchronize_session=False
        )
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
        db.query(User).filter(User.id.in_(user_ids)).delete(
            synchronize_session=False
        )
    db.commit()
    db.close()


def test_public_company_detail_returns_counts_without_private_recruiter_data():
    company, recruiter_id = _company()
    _followers(company.id, 2)
    _job(recruiter_id, title="Approved One", status=JobStatus.APPROVED)
    _job(recruiter_id, title="Approved Two", status=JobStatus.APPROVED)
    _job(recruiter_id, title="Pending", status=JobStatus.PENDING)
    _job(recruiter_id, title="Rejected", status=JobStatus.REJECTED)
    _job(recruiter_id, title="Closed", status=JobStatus.CLOSED)

    response = client.get(f"{BASE}/{company.id}")
    assert response.status_code == 200, response.text
    assert response.json() == {
        "id": str(company.id),
        "name": "GJob Public Company",
        "logo_url": "https://cdn.example.test/public-company.png",
        "website": "https://public-company.example.test",
        "description": "Thông tin công khai của công ty.",
        "industry": "Công nghệ thông tin",
        "address": "Hà Nội",
        "size": 250,
        "follower_count": 2,
        "active_job_count": 2,
    }
    serialized = response.text
    assert str(recruiter_id) not in serialized
    assert "0901234567" not in serialized
    assert "private-password-hash" not in serialized
    assert "email" not in response.json()
    assert "phone" not in response.json()


def test_company_jobs_only_return_approved_with_stable_pagination_and_sort():
    company, recruiter_id = _company()
    other_company, other_recruiter_id = _company(company_name="Other Company")
    del other_company
    base_time = datetime(2026, 1, 1, tzinfo=timezone.utc)
    oldest = _job(
        recruiter_id,
        title="Oldest",
        status=JobStatus.APPROVED,
        created_at=base_time,
    )
    middle = _job(
        recruiter_id,
        title="Middle",
        status=JobStatus.APPROVED,
        created_at=base_time + timedelta(days=1),
    )
    newest = _job(
        recruiter_id,
        title="Newest",
        status=JobStatus.APPROVED,
        created_at=base_time + timedelta(days=2),
    )
    _job(recruiter_id, title="Pending", status=JobStatus.PENDING)
    _job(recruiter_id, title="Rejected", status=JobStatus.REJECTED)
    _job(recruiter_id, title="Closed", status=JobStatus.CLOSED)
    _job(other_recruiter_id, title="Other Recruiter", status=JobStatus.APPROVED)

    newest_page = client.get(
        f"{BASE}/{company.id}/jobs",
        params={"page": 1, "page_size": 2, "sort": "newest"},
    )
    oldest_page = client.get(
        f"{BASE}/{company.id}/jobs",
        params={"page": 1, "page_size": 2, "sort": "oldest"},
    )
    remaining_page = client.get(
        f"{BASE}/{company.id}/jobs",
        params={"page": 2, "page_size": 2, "sort": "newest"},
    )

    assert newest_page.status_code == 200, newest_page.text
    assert newest_page.json()["total"] == 3
    assert newest_page.json()["total_pages"] == 2
    assert [item["id"] for item in newest_page.json()["items"]] == [
        str(newest.id),
        str(middle.id),
    ]
    assert [item["id"] for item in oldest_page.json()["items"]] == [
        str(oldest.id),
        str(middle.id),
    ]
    assert [item["id"] for item in remaining_page.json()["items"]] == [
        str(oldest.id),
    ]
    all_items = newest_page.json()["items"] + remaining_page.json()["items"]
    assert {item["status"] for item in all_items} == {JobStatus.APPROVED.value}
    assert all(
        item["company_logo_url"] == "https://cdn.example.test/public-company.png"
        for item in all_items
    )
    assert all("recruiter_id" not in item for item in all_items)


def test_company_without_jobs_returns_valid_empty_page():
    company, _ = _company()
    detail = client.get(f"{BASE}/{company.id}")
    jobs = client.get(f"{BASE}/{company.id}/jobs")

    assert detail.status_code == 200
    assert detail.json()["active_job_count"] == 0
    assert jobs.status_code == 200
    assert jobs.json() == {
        "items": [],
        "page": 1,
        "page_size": 10,
        "total": 0,
        "total_pages": 0,
    }


@pytest.mark.parametrize("suffix", ["", "/jobs"])
def test_missing_company_returns_stable_404(suffix: str):
    response = client.get(f"{BASE}/{uuid.uuid4()}{suffix}")
    assert response.status_code == 404
    assert response.json()["detail"] == {
        "code": "COMPANY_NOT_FOUND",
        "message": "Company not found.",
    }


@pytest.mark.parametrize("suffix", ["", "/jobs"])
def test_profile_owned_by_non_recruiter_is_not_a_public_company(suffix: str):
    profile, _ = _company(owner_role=UserRole.CANDIDATE)
    response = client.get(f"{BASE}/{profile.id}{suffix}")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "COMPANY_NOT_FOUND"


def test_company_job_query_rejects_unsupported_sort():
    company, _ = _company()
    response = client.get(
        f"{BASE}/{company.id}/jobs",
        params={"sort": "salary_high"},
    )
    assert response.status_code == 422
