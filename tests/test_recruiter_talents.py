import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.main import app
from app.models.candidate_public_profile import CandidatePublicProfile
from app.models.cv import CV, CVSourceType
from app.models.subscription import (
    RecruiterSubscription,
    SubscriptionPlan,
    SubscriptionSource,
    SubscriptionStatus,
)
from app.models.user import User, UserRole
from app.schemas.subscription import RecruiterFeature


client = TestClient(app)
PREFIX = "talent_cv_only_"


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _create_user_and_token(
    role: UserRole,
    *,
    full_name: str = "Talent Test User",
    phone: str | None = "0901234567",
    address: str | None = "72 Trần Đại Nghĩa, Hai Bà Trưng, Hà Nội",
    email_verified: bool = True,
) -> tuple[User, str]:
    db = SessionLocal()
    try:
        user = User(
            email=f"{PREFIX}{uuid.uuid4().hex}@example.com",
            password_hash=hash_password("password123"),
            full_name=full_name,
            role=role,
            phone=phone,
            address=address,
            is_active=True,
            email_verified=email_verified,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        db.expunge(user)
    finally:
        db.close()

    token = ""
    if email_verified:
        login = client.post(
            "/api/v1/auth/login",
            json={"email": user.email, "password": "password123"},
        )
        assert login.status_code == 200
        token = login.json()["access_token"]
    return user, token


def _grant_plan(recruiter_id: uuid.UUID, plan_code: str) -> None:
    db = SessionLocal()
    try:
        plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == plan_code))
        assert plan is not None
        now = datetime.now(timezone.utc)
        db.add(
            RecruiterSubscription(
                recruiter_id=recruiter_id,
                plan_id=plan.id,
                status=SubscriptionStatus.ACTIVE,
                starts_at=now - timedelta(days=1),
                expires_at=now + timedelta(days=30),
                source=SubscriptionSource.ADMIN,
            )
        )
        db.commit()
    finally:
        db.close()


def _create_builder_cv(
    candidate_id: uuid.UUID,
    *,
    title: str,
    skills: list[str],
    position: str = "Backend Engineer",
    company_name: str = "FPT Software",
    start_date: str = "2023-01",
    end_date: str = "2025-03",
    school_name: str = "Đại học Bách Khoa Hà Nội",
    field_of_study: str = "Khoa học máy tính",
    cv_address: str = "Số 99 Ngõ 10, Cầu Giấy, Hà Nội",
    career_objective: str = "Xây dựng hệ thống backend chịu tải cao bằng Python và FastAPI.",
) -> CV:
    db = SessionLocal()
    try:
        cv = CV(
            candidate_id=candidate_id,
            source_type=CVSourceType.BUILDER,
            title=title,
            personal_info={
                "full_name": "Nguyen Van Private",
                "email": "private_cv_email@example.com",
                "phone": "0988777666",
                "address": cv_address,
                "date_of_birth": "1998-05-12",
                "github_url": "https://github.com/talent-demo",
            },
            career_objective=career_objective,
            skills=[{"name": name, "level": "ADVANCED"} for name in skills],
            experiences=[
                {
                    "company_name": company_name,
                    "position": position,
                    "start_date": start_date,
                    "end_date": end_date,
                    "is_current": False,
                    "description": "Developed FastAPI microservices and PostgreSQL pipelines.",
                }
            ],
            educations=[
                {
                    "school_name": school_name,
                    "degree": "Cử nhân",
                    "field_of_study": field_of_study,
                }
            ],
            projects=[
                {
                    "name": "GJob Platform",
                    "role": "Lead Backend",
                    "technologies": skills[:3],
                }
            ],
            languages=[{"name": "Tiếng Anh", "proficiency": "FLUENT"}],
            certificates=[{"name": "IELTS 7.5", "organization": "British Council"}],
        )
        db.add(cv)
        db.commit()
        db.refresh(cv)
        db.expunge(cv)
        return cv
    finally:
        db.close()


@pytest.fixture(autouse=True)
def clean_talent_test_rows():
    yield
    db = SessionLocal()
    try:
        user_ids = list(db.scalars(select(User.id).where(User.email.like(f"{PREFIX}%"))))
        if user_ids:
            db.query(CandidatePublicProfile).filter(
                CandidatePublicProfile.user_id.in_(user_ids)
            ).delete(synchronize_session=False)
            db.query(CV).filter(CV.candidate_id.in_(user_ids)).delete(
                synchronize_session=False
            )
            db.query(RecruiterSubscription).filter(
                RecruiterSubscription.recruiter_id.in_(user_ids)
            ).delete(synchronize_session=False)
            db.query(User).filter(User.id.in_(user_ids)).delete(
                synchronize_session=False
            )
        db.commit()
    finally:
        db.close()


def test_candidate_cv_only_publish_validation_and_idor_protection() -> None:
    cand1, token1 = _create_user_and_token(UserRole.CANDIDATE, full_name="Alice Candidate")
    cand2, _ = _create_user_and_token(UserRole.CANDIDATE, full_name="Bob Candidate")
    foreign_cv = _create_builder_cv(cand2.id, title="Bob Private CV", skills=["Java"])
    own_cv = _create_builder_cv(cand1.id, title="Alice Python CV", skills=["Python", "FastAPI"])

    # Default profile is inactive
    initial = client.get("/api/v1/candidate/public-profile", headers=_headers(token1))
    assert initial.status_code == 200
    assert initial.json()["is_public"] is False

    # Publishing without choosing a CV -> 422
    no_cv = client.put(
        "/api/v1/candidate/public-profile",
        json={"is_public": True},
        headers=_headers(token1),
    )
    assert no_cv.status_code == 422

    # IDOR: attaching another candidate's CV -> 404
    idor_resp = client.put(
        "/api/v1/candidate/public-profile",
        json={"is_public": True, "public_cv_id": str(foreign_cv.id)},
        headers=_headers(token1),
    )
    assert idor_resp.status_code == 404

    # Valid 1-step CV-only publish succeeds with zero extra form fields required
    published = client.put(
        "/api/v1/candidate/public-profile",
        json={"is_public": True, "public_cv_id": str(own_cv.id)},
        headers=_headers(token1),
    )
    assert published.status_code == 200
    body = published.json()
    assert body["is_public"] is True
    assert body["public_cv_id"] == str(own_cv.id)
    assert body["public_cv"]["title"] == "Alice Python CV"
    assert body["published_at"] is not None


def test_free_recruiter_is_blocked_from_all_talent_endpoints() -> None:
    cand, cand_token = _create_user_and_token(UserRole.CANDIDATE, full_name="Public Cand")
    cv = _create_builder_cv(cand.id, title="Public CV", skills=["React"])
    resp = client.put(
        "/api/v1/candidate/public-profile",
        json={"is_public": True, "public_cv_id": str(cv.id)},
        headers=_headers(cand_token),
    )
    assert resp.status_code == 200

    _, free_token = _create_user_and_token(UserRole.RECRUITER, full_name="Free Recruiter")
    for path in (
        "/api/v1/recruiter/talents",
        f"/api/v1/recruiter/talents/{cand.id}",
        f"/api/v1/recruiter/talents/{cand.id}/cv-file",
    ):
        r = client.get(path, headers=_headers(free_token))
        assert r.status_code == 403, f"Expected 403 for {path}, got {r.status_code}"
        assert r.json()["detail"] == {
            "code": "FEATURE_NOT_INCLUDED",
            "feature": RecruiterFeature.TALENT_SEARCH_CONNECT.value,
            "message": "Tính năng này không có trong gói hiện tại.",
        }

    # Candidate role cannot access recruiter talents
    cand_resp = client.get("/api/v1/recruiter/talents", headers=_headers(cand_token))
    assert cand_resp.status_code == 403


def test_pro_recruiter_cv_driven_search_filters_privacy_and_unpublish() -> None:
    # Candidate A: 27 months exp (2023-01 .. 2025-03), Hanoi, FPT Software, HUST
    cand_a, token_a = _create_user_and_token(
        UserRole.CANDIDATE,
        full_name="Nguyen Python Senior",
        address="72 Trần Đại Nghĩa, Hai Bà Trưng, Hà Nội",
    )
    cv_a = _create_builder_cv(
        cand_a.id,
        title="CV Senior Python Backend",
        skills=["Python", "FastAPI", "PostgreSQL", "Docker"],
        position="Senior Backend Engineer",
        company_name="FPT Software",
        start_date="2023-01",
        end_date="2025-03",
        school_name="Đại học Bách Khoa Hà Nội",
        field_of_study="Khoa học máy tính",
        cv_address="Số 99 Ngõ 10, Cầu Giấy, Hà Nội",
    )
    assert client.put(
        "/api/v1/candidate/public-profile",
        json={"is_public": True, "public_cv_id": str(cv_a.id)},
        headers=_headers(token_a),
    ).status_code == 200

    # Candidate B: 3 months exp (2025-01 .. 2025-03), HCMC, VNG, NEU
    cand_b, token_b = _create_user_and_token(
        UserRole.CANDIDATE,
        full_name="Tran Marketing Junior",
        address="Số 15 Lê Lợi, Quận 1, TP. Hồ Chí Minh",
    )
    cv_b = _create_builder_cv(
        cand_b.id,
        title="CV Digital Marketing",
        skills=["SEO", "Google Ads"],
        position="Marketing Intern",
        company_name="VNG Corporation",
        start_date="2025-01",
        end_date="2025-03",
        school_name="Đại học Kinh Tế Quốc Dân",
        field_of_study="Marketing",
        cv_address="Số 15 Lê Lợi, Quận 1, TP. Hồ Chí Minh",
        career_objective="Phát triển chiến dịch SEO và tăng trưởng khách hàng.",
    )
    assert client.put(
        "/api/v1/candidate/public-profile",
        json={"is_public": True, "public_cv_id": str(cv_b.id)},
        headers=_headers(token_b),
    ).status_code == 200

    pro_recruiter, pro_token = _create_user_and_token(UserRole.RECRUITER, full_name="Pro Recruiter")
    _grant_plan(pro_recruiter.id, "PRO_MONTHLY")

    # Accent-insensitive tokenized search + experience_band + multi-tag skills + language_or_cert + company
    filtered = client.get(
        "/api/v1/recruiter/talents",
        params={
            "search": "bach khoa fpt",
            "experience_band": "ONE_TO_THREE_YEARS",
            "skills": ["Python", "Docker"],
            "location": "ha noi",
            "education": "khoa hoc may tinh",
            "language_or_cert": "ielts",
            "company": "FPT Software",
            "exclude_keywords": ["Google Ads"],
        },
        headers=_headers(pro_token),
    )
    assert filtered.status_code == 200
    items = filtered.json()["items"]
    assert [i["candidate_id"] for i in items] == [str(cand_a.id)]
    card = items[0]
    assert card["headline"] == "Senior Backend Engineer"
    assert card["location"] == "Hà Nội"
    assert card["experience_months"] == 27
    assert card["experience_duration_label"] == "2 năm 3 tháng"
    assert card["experience_highlights"][0]["company_name"] == "FPT Software"
    assert card["education_highlights"][0]["school_name"] == "Đại học Bách Khoa Hà Nội"

    # UNDER_1_YEAR band matches cand_b (3 months) and not cand_a (27 months)
    under_year = client.get(
        "/api/v1/recruiter/talents",
        params={"experience_band": "UNDER_1_YEAR", "location": "tphcm"},
        headers=_headers(pro_token),
    )
    assert under_year.status_code == 200
    assert [i["candidate_id"] for i in under_year.json()["items"]] == [str(cand_b.id)]

    # Zero PII leak (email, phone, street numbers)
    for forbidden in (
        cand_a.email,
        "0901234567",
        "0988777666",
        "private_cv_email@example.com",
        "72 Trần Đại Nghĩa",
        "Số 99 Ngõ 10",
        "1998-05-12",
        "storage_key",
    ):
        assert forbidden not in filtered.text, f"PII leaked in list: {forbidden}"

    # Priority sort by experience_desc places cand_a (27m) ahead of cand_b (3m)
    exp_sorted = client.get(
        "/api/v1/recruiter/talents",
        params={"sort_by": "experience_desc"},
        headers=_headers(pro_token),
    )
    assert exp_sorted.status_code == 200
    ids = [i["candidate_id"] for i in exp_sorted.json()["items"]]
    assert ids.index(str(cand_a.id)) < ids.index(str(cand_b.id))

    # Detail view: sanitized CV with zero PII
    detail_resp = client.get(
        f"/api/v1/recruiter/talents/{cand_a.id}",
        headers=_headers(pro_token),
    )
    assert detail_resp.status_code == 200
    assert detail_resp.json()["public_cv"]["title"] == "CV Senior Python Backend"
    for forbidden in (
        cand_a.email,
        "0901234567",
        "0988777666",
        "private_cv_email@example.com",
        "Số 99 Ngõ 10",
        "1998-05-12",
        "storage_key",
    ):
        assert forbidden not in detail_resp.text, f"PII leaked in detail: {forbidden}"

    # Turning off is_public immediately hides candidate and returns 404 on detail
    unpublish = client.put(
        "/api/v1/candidate/public-profile",
        json={"is_public": False, "public_cv_id": str(cv_a.id)},
        headers=_headers(token_a),
    )
    assert unpublish.status_code == 200
    assert client.get(
        f"/api/v1/recruiter/talents/{cand_a.id}", headers=_headers(pro_token)
    ).status_code == 404
    after = client.get(
        "/api/v1/recruiter/talents",
        params={"search": "Nguyen Python Senior"},
        headers=_headers(pro_token),
    )
    assert str(cand_a.id) not in [i["candidate_id"] for i in after.json()["items"]]
