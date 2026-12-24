"""Task 18 hardening tests: security headers, rate limits, race conditions,
centralized DomainError, TEST_DATABASE_URL isolation, AI privacy, entitlements,
and O(1) query counts (no N+1) on Talent Search & GJob Connect.
"""

from datetime import datetime, timezone
from unittest.mock import patch
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.core.database import SessionLocal
from app.core.exceptions import ConflictError, NotFoundError, RateLimitExceededError
from app.core.rate_limit import SlidingWindowRateLimiter
from app.core.security import create_access_token, hash_password
from app.core.test_database import DatabaseSafetyError, validate_test_database_url
from app.main import app
from app.models.application import JobApplication, JobApplicationStatus
from app.models.candidate_public_profile import CandidatePublicProfile
from app.models.connect import ConnectConversation, ConnectConversationStatus, ConnectSourceType
from app.models.cv import CV, CVSourceType
from app.models.job import Job, JobStatus
from app.models.recruiter_profile import RecruiterProfile
from app.models.user import User, UserRole
from app.schemas.connect import ConnectOutreachRequest
from app.services.connect_service import ConnectService
from app.services.matching_text_privacy import sanitize_matching_text
from app.services.recruiter_talent_service import RecruiterTalentService


client = TestClient(app)


def _make_user(db, *, role: UserRole, verified: bool = True) -> User:
    uid = uuid.uuid4()
    user = User(
        id=uid,
        email=f"t18_{role.value.lower()}_{uid.hex[:10]}@example.com",
        password_hash=hash_password("StrongPass123!"),
        full_name=f"Task18 {role.value}",
        role=role,
        is_active=True,
        email_verified=verified,
    )
    db.add(user)
    db.flush()
    if role == UserRole.RECRUITER:
        db.add(
            RecruiterProfile(
                user_id=user.id,
                company_name=f"Corp {uid.hex[:6]}",
                industry="IT",
                company_address="Hà Nội",
            )
        )
        db.flush()
    return user


def _auth_header(user: User) -> dict[str, str]:
    token = create_access_token(
        data={
            "sub": str(user.id),
            "role": user.role.value,
            "auth_version": user.auth_version,
        }
    )
    return {"Authorization": f"Bearer {token}"}


def test_security_headers_and_cors_configuration():
    res = client.get("/")
    assert res.status_code == 200
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["X-Frame-Options"] == "DENY"
    assert res.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "Permissions-Policy" in res.headers

    custom = Settings(
        DATABASE_URL="postgresql://u:p@localhost:5432/gjob",
        SECRET_KEY="s" * 32,
        FRONTEND_BASE_URL="https://gjob.example.com/",
        CORS_ALLOWED_ORIGINS="https://app.example.com/, https://gjob.example.com",
    )
    assert custom.cors_origins == ["https://app.example.com", "https://gjob.example.com"]


def test_test_database_url_isolation_guards():
    dev_url = "postgresql+psycopg2://postgres:secret@localhost:5432/gjob_dev"

    with pytest.raises(DatabaseSafetyError, match="TEST_DATABASE_URL is required"):
        validate_test_database_url(dev_url, None)

    with pytest.raises(DatabaseSafetyError, match="targets the development database"):
        validate_test_database_url(
            dev_url, "postgresql+psycopg2://postgres:secret@127.0.0.1:5432/gjob_dev"
        )

    with pytest.raises(DatabaseSafetyError, match="must end with '_test'"):
        validate_test_database_url(
            dev_url, "postgresql+psycopg2://postgres:secret@localhost:5432/gjob_staging"
        )

    valid = validate_test_database_url(
        dev_url, "postgresql+psycopg2://postgres:secret@localhost:5432/gjob_test"
    )
    assert valid.database == "gjob_test"


def test_sliding_window_rate_limiter_and_auth_429():
    limiter = SlidingWindowRateLimiter()
    for i in range(3):
        limiter.check(scope="unit", subject="u1", max_requests=3, window_seconds=30, now=100.0 + i)

    with pytest.raises(RateLimitExceededError) as exc_info:
        limiter.check(scope="unit", subject="u1", max_requests=3, window_seconds=30, now=105.0)

    assert exc_info.value.status_code == 429
    assert exc_info.value.headers is not None
    assert int(exc_info.value.headers["Retry-After"]) == 25
    assert exc_info.value.detail["code"] == "RATE_LIMITED"

    # Window slides past first entry -> request allowed again
    limiter.check(scope="unit", subject="u1", max_requests=3, window_seconds=30, now=131.0)

    # HTTP integration on /api/v1/auth/forgot-password (limit = 6 / 60s)
    for _ in range(6):
        r = client.post("/api/v1/auth/forgot-password", json={"email": "nobody@example.com"})
        assert r.status_code == 202

    blocked = client.post("/api/v1/auth/forgot-password", json={"email": "nobody@example.com"})
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers
    assert blocked.json()["detail"]["code"] == "RATE_LIMITED"


def test_free_recruiter_cannot_bypass_paid_entitlements():
    with SessionLocal() as db:
        free_recruiter = _make_user(db, role=UserRole.RECRUITER)
        db.commit()
        headers = _auth_header(free_recruiter)

    for method, path, body in [
        ("GET", "/api/v1/recruiter/talents", None),
        ("GET", f"/api/v1/recruiter/talents/{uuid.uuid4()}", None),
        ("GET", f"/api/v1/connect/outreach-status/{uuid.uuid4()}", None),
        (
            "POST",
            "/api/v1/connect/outreach",
            {"candidate_id": str(uuid.uuid4()), "initial_message": "Chào bạn, mời bạn trao đổi cơ hội việc làm."},
        ),
        ("POST", f"/api/v1/recruiters/applications/{uuid.uuid4()}/match", None),
    ]:
        resp = client.request(method, path, headers=headers, json=body)
        assert resp.status_code == 403, f"Expected 403 on {method} {path}, got {resp.status_code}"
        detail = resp.json()["detail"]
        assert detail["code"] == "FEATURE_NOT_INCLUDED"


def test_ai_privacy_contact_minimization():
    raw = (
        "Senior Python Engineer. Email: candidate.real@gmail.com | "
        "SĐT: 0912 345 678 | LinkedIn: https://www.linkedin.com/in/nguyenvana "
        "Built FastAPI microservices handling 2025-12 traffic."
    )
    sanitized = sanitize_matching_text(raw)
    assert "candidate.real@gmail.com" not in sanitized
    assert "0912 345 678" not in sanitized
    assert "linkedin.com/in/nguyenvana" not in sanitized
    assert "FastAPI microservices" in sanitized
    assert "2025-12" in sanitized


def test_connect_concurrent_integrity_error_recovery():
    with SessionLocal() as db:
        recruiter = _make_user(db, role=UserRole.RECRUITER)
        candidate = _make_user(db, role=UserRole.CANDIDATE)
        cv = CV(
            candidate_id=candidate.id,
            title="CV Backend",
            source_type=CVSourceType.BUILDER,
            is_default=True,
            personal_info={"full_name": "Candidate A"},
            skills=[{"name": "Python"}],
        )
        db.add(cv)
        db.flush()
        pub = CandidatePublicProfile(
            user_id=candidate.id,
            is_public=True,
            public_cv_id=cv.id,
            published_at=datetime.now(timezone.utc),
        )
        job = Job(
            recruiter_id=recruiter.id,
            title="Backend Developer",
            description="FastAPI developer",
            company_name="Corp",
            status=JobStatus.APPROVED,
        )
        db.add_all([pub, job])
        db.flush()
        app_row = JobApplication(
            job_id=job.id,
            candidate_id=candidate.id,
            cv_id=cv.id,
            status=JobApplicationStatus.SUBMITTED,
        )
        db.add(app_row)
        db.flush()
        existing_conv = ConnectConversation(
            source_type=ConnectSourceType.APPLICATION,
            status=ConnectConversationStatus.ACCEPTED,
            recruiter_id=recruiter.id,
            candidate_id=candidate.id,
            application_id=app_row.id,
            job_id=job.id,
            cv_id=cv.id,
        )
        db.add(existing_conv)
        db.commit()

        service = ConnectService(db)
        # Simulate race condition: initial check sees None, insert hits IntegrityError, fallback recovers existing
        original_get = service.repo.get_by_application_id
        calls = {"count": 0}

        def simulated_get(app_id):
            calls["count"] += 1
            if calls["count"] == 1:
                return None
            return original_get(app_id)

        with (
            patch.object(service.repo, "get_by_application_id", side_effect=simulated_get),
            patch.object(
                service.repo,
                "create_application_conversation",
                side_effect=IntegrityError("INSERT", {}, Exception("duplicate key")),
            ),
        ):
            recovered = service.open_from_application(candidate, app_row.id)
            assert recovered.id == existing_conv.id

        # Simulate concurrent outreach duplicate -> clean ConflictError (409), never 500
        with (
            patch("app.services.recruiter_entitlement_service.RecruiterEntitlementService.require_feature"),
            patch.object(service.repo, "get_outreach_pair", return_value=None),
            patch.object(
                service.repo,
                "create_outreach_conversation",
                side_effect=IntegrityError("INSERT", {}, Exception("duplicate outreach")),
            ),
        ):
            with pytest.raises(ConflictError) as conflict_exc:
                service.create_outreach(
                    recruiter,
                    ConnectOutreachRequest(
                        candidate_id=candidate.id,
                        initial_message="Xin chào bạn, mời bạn kết nối trao đổi công việc.",
                    ),
                )
            assert conflict_exc.value.status_code == 409


def test_talent_search_and_connect_execute_constant_queries_without_n_plus_1():
    with SessionLocal() as db:
        recruiter = _make_user(db, role=UserRole.RECRUITER)
        recruiter_id = recruiter.id
        for idx in range(6):
            cand = _make_user(db, role=UserRole.CANDIDATE)
            cv = CV(
                candidate_id=cand.id,
                title=f"CV Engineer {idx}",
                source_type=CVSourceType.BUILDER,
                is_default=True,
                personal_info={"full_name": cand.full_name, "address": "Hà Nội"},
                experiences=[{"company_name": "GJob", "position": "Engineer", "is_current": True}],
                educations=[{"school_name": "Bách Khoa"}],
                skills=[{"name": "FastAPI"}, {"name": "PostgreSQL"}],
            )
            db.add(cv)
            db.flush()
            db.add(
                CandidatePublicProfile(
                    user_id=cand.id,
                    is_public=True,
                    public_cv_id=cv.id,
                    desired_location="Hà Nội",
                    published_at=datetime.now(timezone.utc),
                )
            )
            db.add(
                ConnectConversation(
                    source_type=ConnectSourceType.TALENT_OUTREACH,
                    status=ConnectConversationStatus.ACCEPTED,
                    recruiter_id=recruiter_id,
                    candidate_id=cand.id,
                    cv_id=cv.id,
                    last_message_preview="Hello",
                )
            )
        db.commit()

    with SessionLocal() as fresh_db:
        rec = fresh_db.get(User, recruiter_id)
        assert rec is not None
        statements: list[str] = []

        def count_sql(_conn, _cursor, statement, *_args):
            statements.append(statement)

        engine_target = fresh_db.get_bind()
        event.listen(engine_target, "before_cursor_execute", count_sql)
        try:
            statements.clear()
            talents = RecruiterTalentService(fresh_db).list_talents(page=1, page_size=5)
            assert len(talents.items) >= 5
            # SQL pagination uses 2 queries total: COUNT(*) + 1 joinedload SELECT (never O(N))
            assert len(statements) <= 3, f"Expected O(1) queries for talents, got {len(statements)}"

            statements.clear()
            convs = ConnectService(fresh_db).list_conversations(rec)
            assert convs.total >= 6
            # Connect inbox uses 2 queries total: 1 joinedload SELECT + 1 GROUP BY unread counts
            assert len(statements) <= 3, f"Expected O(1) queries for connect inbox, got {len(statements)}"
        finally:
            event.remove(engine_target, "before_cursor_execute", count_sql)
