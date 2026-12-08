"""Tests for FEEDBACK-01: Product feedback system for GJob.

Covers:
- Guest submitting feedback (user_id is None).
- Candidate submitting feedback (user_id resolved from JWT).
- Recruiter submitting feedback (user_id resolved from JWT).
- Fake user_id in client body is ignored.
- Validation: invalid topic, rating < 1, rating > 5, empty content, > 1000 chars, HTML/script injection.
- Role authorization: Guest gets 401 on admin endpoints, Candidate/Recruiter get 403, Admin gets 200.
- Admin feedback list, filters (topic, status, rating, search), pagination.
- Admin get detail and update status (NEW -> IN_REVIEW -> RESOLVED).
- Double submit and rate limit protection (429 Too Many Requests).
- Database safety and migration roundtrip on TEST DB.
"""

import uuid
import pytest
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.main import app
from app.models.feedback import FeedbackStatus, FeedbackTopic, UserFeedback
from app.models.notification import Notification, NotificationTargetType, NotificationType
from app.models.user import User, UserRole
from app.services.feedback_service import _rate_limiter
from auth_helpers import mark_email_verified


client = TestClient(app)
MARKER = "__feedback_test__"


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _create_user(role: UserRole = UserRole.CANDIDATE) -> dict[str, str]:
    email = f"{MARKER}{role.value.lower()}-{uuid.uuid4().hex[:8]}@example.com"
    registration_role = UserRole.CANDIDATE if role is UserRole.ADMIN else role
    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "password123",
            "full_name": f"Feedback {role.value}",
            "role": registration_role.value,
        },
    )
    assert registration.status_code == 201, registration.text
    mark_email_verified(email)

    if role is UserRole.ADMIN:
        db = SessionLocal()
        db.query(User).filter(User.email == email).update({"role": UserRole.ADMIN})
        db.commit()
        db.close()

    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "password123"},
    )
    assert login.status_code == 200, login.text
    return {
        "id": login.json()["user"]["id"],
        "token": login.json()["access_token"],
        "email": email,
    }


@pytest.fixture(autouse=True)
def cleanup_feedback_test_data():
    # Clear in-memory rate limiter state before each test
    with _rate_limiter._lock:
        _rate_limiter._history.clear()
        _rate_limiter._last_content.clear()
    yield
    db = SessionLocal()
    # Clean up test feedbacks and users
    test_user_ids = [
        row[0]
        for row in db.query(User.id).filter(User.email.like(f"{MARKER}%")).all()
    ]
    if test_user_ids:
        db.query(UserFeedback).filter(UserFeedback.user_id.in_(test_user_ids)).delete(
            synchronize_session=False
        )
        db.query(User).filter(User.id.in_(test_user_ids)).delete(synchronize_session=False)
    # Also clean up guest feedbacks created during test
    db.query(UserFeedback).filter(UserFeedback.content.like(f"%{MARKER}%")).delete(
        synchronize_session=False
    )
    db.commit()
    db.close()


def test_guest_can_submit_feedback_successfully():
    payload = {
        "topic": FeedbackTopic.WEBSITE_UI_UX.value,
        "content": f"{MARKER} Giao dien trang chu rat truc quan va muot ma.",
        "rating": 5,
    }
    response = client.post("/api/v1/feedbacks", json=payload)
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["topic"] == FeedbackTopic.WEBSITE_UI_UX.value
    assert data["content"] == payload["content"]
    assert data["rating"] == 5
    assert data["status"] == FeedbackStatus.NEW.value
    assert data["user_id"] is None
    assert data["sender"] is None

    # Check database persistence
    db = SessionLocal()
    fb = db.query(UserFeedback).filter(UserFeedback.id == uuid.UUID(data["id"])).first()
    assert fb is not None
    assert fb.user_id is None
    assert fb.rating == 5
    db.close()


def test_candidate_can_submit_feedback_with_jwt_identity():
    candidate = _create_user(UserRole.CANDIDATE)
    payload = {
        "topic": FeedbackTopic.CV_TOOL.value,
        "content": f"{MARKER} Cong cu tao CV voi cac mau layout rat dep va chuyen nghiep.",
        "rating": 4,
    }
    response = client.post(
        "/api/v1/feedbacks",
        json=payload,
        headers=_headers(candidate["token"]),
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["user_id"] == candidate["id"]
    assert data["sender"] is not None
    assert data["sender"]["email"] == candidate["email"]
    assert data["sender"]["role"] == "CANDIDATE"

    # Verify in DB
    db = SessionLocal()
    fb = db.query(UserFeedback).filter(UserFeedback.id == uuid.UUID(data["id"])).first()
    assert fb.user_id == uuid.UUID(candidate["id"])
    db.close()


def test_recruiter_can_submit_feedback():
    recruiter = _create_user(UserRole.RECRUITER)
    payload = {
        "topic": FeedbackTopic.JOB_SEARCH.value,
        "content": f"{MARKER} Toi muon co them bo loc tim kiem theo muc luong chi tiet hon.",
        "rating": 3,
    }
    response = client.post(
        "/api/v1/feedbacks",
        json=payload,
        headers=_headers(recruiter["token"]),
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["user_id"] == recruiter["id"]
    assert data["sender"]["role"] == "RECRUITER"


def test_client_spoofed_user_id_is_ignored():
    fake_id = str(uuid.uuid4())
    payload = {
        "user_id": fake_id,  # Client attempts to spoof user_id
        "topic": FeedbackTopic.OTHER.value,
        "content": f"{MARKER} Thu nghiem bao mat khong tin tuong user_id tu body.",
        "rating": 3,
    }
    # Unauthenticated submission
    response = client.post("/api/v1/feedbacks", json=payload)
    assert response.status_code == 201
    assert response.json()["user_id"] is None  # Must remain None, not fake_id


def test_invalid_topic_is_rejected():
    payload = {
        "topic": "NON_EXISTENT_TOPIC",
        "content": f"{MARKER} Chu de khong hop le.",
        "rating": 3,
    }
    response = client.post("/api/v1/feedbacks", json=payload)
    assert response.status_code == 422


def test_rating_out_of_bounds_is_rejected():
    # Rating < 1
    res_low = client.post(
        "/api/v1/feedbacks",
        json={"topic": "OTHER", "content": f"{MARKER} Rating 0", "rating": 0},
    )
    assert res_low.status_code == 422

    # Rating > 5
    res_high = client.post(
        "/api/v1/feedbacks",
        json={"topic": "OTHER", "content": f"{MARKER} Rating 6", "rating": 6},
    )
    assert res_high.status_code == 422


def test_content_validation_rejects_empty_and_excessive_length():
    # Empty / whitespace only
    res_empty = client.post(
        "/api/v1/feedbacks",
        json={"topic": "OTHER", "content": "   ", "rating": 3},
    )
    assert res_empty.status_code == 422

    # Content > 1000 characters
    long_content = "A" * 1001
    res_long = client.post(
        "/api/v1/feedbacks",
        json={"topic": "OTHER", "content": long_content, "rating": 3},
    )
    assert res_long.status_code == 422


def test_html_script_injection_in_content_is_rejected():
    payload = {
        "topic": FeedbackTopic.WEBSITE_UI_UX.value,
        "content": f"{MARKER} <script>alert('xss')</script> Noi dung tan cong",
        "rating": 1,
    }
    response = client.post("/api/v1/feedbacks", json=payload)
    assert response.status_code == 422


def test_double_submit_is_blocked_by_rate_limiter():
    candidate = _create_user(UserRole.CANDIDATE)
    payload = {
        "topic": FeedbackTopic.AI_MATCHING.value,
        "content": f"{MARKER} AI matching goi y rat dung nganh nghe va ky nang.",
        "rating": 5,
    }
    # First submit succeeds
    res1 = client.post("/api/v1/feedbacks", json=payload, headers=_headers(candidate["token"]))
    assert res1.status_code == 201

    # Immediate second identical submit within 5 seconds gets 429
    res2 = client.post("/api/v1/feedbacks", json=payload, headers=_headers(candidate["token"]))
    assert res2.status_code == 429
    assert "gửi lặp lại" in res2.json()["detail"]


def test_rapid_submissions_trigger_rate_limit():
    candidate = _create_user(UserRole.CANDIDATE)
    # 5 submissions within window succeed
    for i in range(5):
        payload = {
            "topic": FeedbackTopic.OTHER.value,
            "content": f"{MARKER} Noi dung y kien thu {i}",
            "rating": 4,
        }
        res = client.post("/api/v1/feedbacks", json=payload, headers=_headers(candidate["token"]))
        assert res.status_code == 201

    # 6th submission hits rate limit (max 5 per 60s)
    res_exceeded = client.post(
        "/api/v1/feedbacks",
        json={"topic": "OTHER", "content": f"{MARKER} Vuot qua gioi han", "rating": 4},
        headers=_headers(candidate["token"]),
    )
    assert res_exceeded.status_code == 429
    assert "quá nhanh" in res_exceeded.json()["detail"]


def test_non_admin_cannot_access_admin_feedback_endpoints():
    candidate = _create_user(UserRole.CANDIDATE)
    recruiter = _create_user(UserRole.RECRUITER)
    fake_id = uuid.uuid4()

    # Guest gets 401
    assert client.get("/api/v1/admin/feedbacks").status_code == 401
    assert client.get(f"/api/v1/admin/feedbacks/{fake_id}").status_code == 401
    assert client.patch(f"/api/v1/admin/feedbacks/{fake_id}/status", json={"status": "IN_REVIEW"}).status_code == 401

    # Candidate gets 403
    assert client.get("/api/v1/admin/feedbacks", headers=_headers(candidate["token"])).status_code == 403
    assert client.get(f"/api/v1/admin/feedbacks/{fake_id}", headers=_headers(candidate["token"])).status_code == 403
    assert client.patch(f"/api/v1/admin/feedbacks/{fake_id}/status", json={"status": "IN_REVIEW"}, headers=_headers(candidate["token"])).status_code == 403

    # Recruiter gets 403
    assert client.get("/api/v1/admin/feedbacks", headers=_headers(recruiter["token"])).status_code == 403
    assert client.get(f"/api/v1/admin/feedbacks/{fake_id}", headers=_headers(recruiter["token"])).status_code == 403
    assert client.patch(f"/api/v1/admin/feedbacks/{fake_id}/status", json={"status": "IN_REVIEW"}, headers=_headers(recruiter["token"])).status_code == 403


def test_admin_can_list_filter_paginate_and_update_status():
    admin = _create_user(UserRole.ADMIN)
    admin_headers = _headers(admin["token"])

    # Create several feedbacks directly in DB
    db = SessionLocal()
    f1 = UserFeedback(
        topic=FeedbackTopic.CV_TOOL,
        content=f"{MARKER} CV Tool Test A",
        rating=5,
        status=FeedbackStatus.NEW,
    )
    f2 = UserFeedback(
        topic=FeedbackTopic.AI_MATCHING,
        content=f"{MARKER} AI Matching Test B",
        rating=2,
        status=FeedbackStatus.IN_REVIEW,
    )
    f3 = UserFeedback(
        topic=FeedbackTopic.CV_TOOL,
        content=f"{MARKER} CV Tool Test C",
        rating=4,
        status=FeedbackStatus.RESOLVED,
    )
    db.add_all([f1, f2, f3])
    db.commit()
    f1_id, f2_id, f3_id = f1.id, f2.id, f3.id
    db.close()

    # 1. Admin list all with search marker
    list_res = client.get("/api/v1/admin/feedbacks", params={"search": MARKER}, headers=admin_headers)
    assert list_res.status_code == 200
    assert list_res.json()["total"] >= 3

    # 2. Filter by topic
    topic_res = client.get(
        "/api/v1/admin/feedbacks",
        params={"topic": FeedbackTopic.CV_TOOL.value, "search": MARKER},
        headers=admin_headers,
    )
    assert topic_res.status_code == 200
    assert topic_res.json()["total"] == 2
    for item in topic_res.json()["items"]:
        assert item["topic"] == FeedbackTopic.CV_TOOL.value

    # 3. Filter by status
    status_res = client.get(
        "/api/v1/admin/feedbacks",
        params={"status": FeedbackStatus.IN_REVIEW.value, "search": MARKER},
        headers=admin_headers,
    )
    assert status_res.status_code == 200
    assert status_res.json()["total"] == 1
    assert status_res.json()["items"][0]["id"] == str(f2_id)

    # 4. Filter by rating
    rating_res = client.get(
        "/api/v1/admin/feedbacks",
        params={"rating": 5, "search": MARKER},
        headers=admin_headers,
    )
    assert rating_res.status_code == 200
    assert rating_res.json()["total"] == 1
    assert rating_res.json()["items"][0]["id"] == str(f1_id)

    # 5. Pagination
    page_res = client.get(
        "/api/v1/admin/feedbacks",
        params={"page": 1, "page_size": 2, "search": MARKER},
        headers=admin_headers,
    )
    assert page_res.status_code == 200
    assert len(page_res.json()["items"]) == 2
    assert page_res.json()["page"] == 1
    assert page_res.json()["page_size"] == 2

    # 6. Detail
    detail_res = client.get(f"/api/v1/admin/feedbacks/{f1_id}", headers=admin_headers)
    assert detail_res.status_code == 200
    assert detail_res.json()["id"] == str(f1_id)
    assert detail_res.json()["content"] == f"{MARKER} CV Tool Test A"

    # 7. Update status: NEW -> IN_REVIEW -> RESOLVED
    patch_res1 = client.patch(
        f"/api/v1/admin/feedbacks/{f1_id}/status",
        json={"status": FeedbackStatus.IN_REVIEW.value},
        headers=admin_headers,
    )
    assert patch_res1.status_code == 200
    assert patch_res1.json()["status"] == FeedbackStatus.IN_REVIEW.value

    patch_res2 = client.patch(
        f"/api/v1/admin/feedbacks/{f1_id}/status",
        json={"status": FeedbackStatus.RESOLVED.value},
        headers=admin_headers,
    )
    assert patch_res2.status_code == 200
    assert patch_res2.json()["status"] == FeedbackStatus.RESOLVED.value

    # Verify 404 on missing feedback
    missing_id = uuid.uuid4()
    assert client.get(f"/api/v1/admin/feedbacks/{missing_id}", headers=admin_headers).status_code == 404
    assert client.patch(f"/api/v1/admin/feedbacks/{missing_id}/status", json={"status": "RESOLVED"}, headers=admin_headers).status_code == 404


def test_feedback_submission_commits_admin_notification_and_detail_marks_read():
    admin = _create_user(UserRole.ADMIN)
    candidate = _create_user(UserRole.CANDIDATE)
    admin_id = uuid.UUID(admin["id"])
    admin_headers = _headers(admin["token"])

    # Establish baseline unread count before submitting feedback
    baseline_res = client.get("/api/v1/notifications/unread-count", headers=admin_headers)
    assert baseline_res.status_code == 200
    baseline_count = baseline_res.json()["unread_count"]

    payload = {
        "topic": FeedbackTopic.JOB_NOTIFICATION.value,
        "content": f"{MARKER} Kiem tra commit thong bao feedback cho admin.",
        "rating": 5,
    }
    submit_res = client.post(
        "/api/v1/feedbacks",
        json=payload,
        headers=_headers(candidate["token"]),
    )
    assert submit_res.status_code == 201, submit_res.text
    feedback_id = uuid.UUID(submit_res.json()["id"])

    # Verify Notification was committed immediately (WITHOUT triggering _sync_admin_feedback_notifications)
    db = SessionLocal()
    notif = (
        db.query(Notification)
        .filter(
            Notification.user_id == admin_id,
            Notification.target_type == NotificationTargetType.FEEDBACK,
            Notification.target_id == feedback_id,
            Notification.type == NotificationType.FEEDBACK_RECEIVED,
        )
        .first()
    )
    assert notif is not None, "Feedback notification must be committed immediately on POST /api/v1/feedbacks"
    assert notif.read_at is None
    db.close()

    # Unread count increments by exactly 1
    after_submit_res = client.get("/api/v1/notifications/unread-count", headers=admin_headers)
    assert after_submit_res.status_code == 200
    assert after_submit_res.json()["unread_count"] == baseline_count + 1

    # Viewing feedback detail marks the notification read in DB and decrements unread count
    detail_res = client.get(f"/api/v1/admin/feedbacks/{feedback_id}", headers=admin_headers)
    assert detail_res.status_code == 200

    db = SessionLocal()
    refreshed = (
        db.query(Notification)
        .filter(
            Notification.user_id == admin_id,
            Notification.target_type == NotificationTargetType.FEEDBACK,
            Notification.target_id == feedback_id,
        )
        .first()
    )
    assert refreshed is not None
    assert refreshed.read_at is not None
    db.close()

    after_read_res = client.get("/api/v1/notifications/unread-count", headers=admin_headers)
    assert after_read_res.status_code == 200
    assert after_read_res.json()["unread_count"] == baseline_count


def test_recruiter_feedback_with_recruiter_topic_creates_role_labeled_admin_notification():
    admin = _create_user(UserRole.ADMIN)
    recruiter = _create_user(UserRole.RECRUITER)
    admin_id = uuid.UUID(admin["id"])

    payload = {
        "topic": FeedbackTopic.JOB_POSTING.value,
        "content": f"{MARKER} Dang tin tuyen dung muot, de xuat them mau mo ta cong viec.",
        "rating": 5,
    }
    submit_res = client.post(
        "/api/v1/feedbacks",
        json=payload,
        headers=_headers(recruiter["token"]),
    )
    assert submit_res.status_code == 201, submit_res.text
    feedback_id = uuid.UUID(submit_res.json()["id"])
    assert submit_res.json()["topic"] == FeedbackTopic.JOB_POSTING.value

    db = SessionLocal()
    notif = (
        db.query(Notification)
        .filter(
            Notification.user_id == admin_id,
            Notification.target_type == NotificationTargetType.FEEDBACK,
            Notification.target_id == feedback_id,
        )
        .first()
    )
    assert notif is not None
    assert "Đăng & quản lý tin tuyển dụng" in notif.title
    assert notif.message.startswith("[Nhà tuyển dụng] ")
    db.close()


def test_recruiter_profile_company_id_opens_public_company_page():
    recruiter = _create_user(UserRole.RECRUITER)
    profile_res = client.get("/api/v1/recruiters/me", headers=_headers(recruiter["token"]))
    assert profile_res.status_code == 200, profile_res.text
    profile_data = profile_res.json()
    assert "company_id" in profile_data
    assert profile_data["company_id"] != profile_data["id"]

    # Public company endpoint must succeed with company_id (recruiter_profiles.id)
    company_res = client.get(f"/api/v1/companies/{profile_data['company_id']}")
    assert company_res.status_code == 200, company_res.text
    assert company_res.json()["id"] == profile_data["company_id"]



