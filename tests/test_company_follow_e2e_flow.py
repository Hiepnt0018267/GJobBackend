"""End-to-end integration test for the complete Company Follow & Notification flow:

Flow:
1. Candidate theo dõi công ty.
2. Candidate xem danh sách công ty đang theo dõi (hiển thị đúng, active_job_count = 0).
3. Recruiter đăng Job (PENDING) -> Candidate CHƯA nhận thông báo.
4. Admin REJECT một tin khác -> Candidate KHÔNG nhận thông báo.
5. Admin APPROVED tin tuyển dụng lần đầu -> Candidate nhận COMPANY_NEW_JOB notification, unread count = 1.
   (Candidate công ty khác KHÔNG nhận thông báo).
6. Candidate mở Job Detail qua target_id -> Thành công.
7. Đánh dấu đã đọc -> unread count = 0.
8. Admin duyệt lại (re-approval) -> KHÔNG phát thông báo trùng.
9. Candidate bỏ theo dõi công ty -> Danh sách theo dõi trống, follower_count giảm.
   (Notification cũ vẫn đọc được trong lịch sử).
10. Recruiter đăng Job thứ 2 và Admin duyệt -> Candidate KHÔNG nhận thông báo mới.
"""

import uuid
import pytest
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.main import app
from app.models.candidate_company_follow import CandidateCompanyFollow
from app.models.job import Job, JobStatus, SalaryType
from app.models.notification import Notification, NotificationTargetType, NotificationType
from app.models.recruiter_profile import RecruiterProfile
from app.models.user import User, UserRole
from app.services.admin_job_service import AdminJobService
from auth_helpers import mark_email_verified


client = TestClient(app)
MARKER = "__e2e_follow_flow__"


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _create_user(role: UserRole = UserRole.CANDIDATE, name_suffix: str = "") -> dict[str, str]:
    email = f"{MARKER}{role.value.lower()}-{uuid.uuid4().hex[:8]}@example.com"
    registration_role = UserRole.CANDIDATE if role is UserRole.ADMIN else role
    registration = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "password123",
            "full_name": f"E2E {role.value} {name_suffix}".strip(),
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


def _create_company(recruiter_id: str, company_name: str) -> RecruiterProfile:
    db = SessionLocal()
    profile = RecruiterProfile(
        user_id=uuid.UUID(recruiter_id),
        company_name=company_name,
        company_logo_url="https://cdn.example.test/logo.png",
        company_description="Top tech workplace",
        company_website="https://innovators.example.test",
        industry="Công nghệ thông tin",
        company_address="Tầng 10, Keangnam Landmark 72, Hà Nội",
        company_size=250,
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    db.expunge(profile)
    db.close()
    return profile


def test_complete_company_follow_and_notification_lifecycle():
    # 0. Setup actors
    candidate_1 = _create_user(UserRole.CANDIDATE, "Follower")
    candidate_2 = _create_user(UserRole.CANDIDATE, "NonFollower")
    recruiter = _create_user(UserRole.RECRUITER, "TechCorp")
    admin = _create_user(UserRole.ADMIN, "Mod")

    company = _create_company(recruiter["id"], f"{MARKER} Tech Innovators Corp")
    c1_headers = _headers(candidate_1["token"])
    c2_headers = _headers(candidate_2["token"])
    admin_headers = _headers(admin["token"])

    # 1. Candidate 1 follows company
    follow_res = client.post(
        f"/api/v1/candidate/followed-companies/{company.id}",
        headers=c1_headers,
    )
    assert follow_res.status_code == 200
    assert follow_res.json()["is_following"] is True
    assert follow_res.json()["follower_count"] == 1

    # 2. Candidate 1 views followed companies list
    list_res = client.get(
        "/api/v1/candidate/followed-companies",
        headers=c1_headers,
    )
    assert list_res.status_code == 200
    list_data = list_res.json()
    assert list_data["total"] == 1
    assert list_data["items"][0]["company"]["id"] == str(company.id)
    assert list_data["items"][0]["company"]["name"] == f"{MARKER} Tech Innovators Corp"
    assert list_data["items"][0]["active_job_count"] == 0
    assert list_data["items"][0]["follower_count"] == 1

    # 3. Recruiter creates Job 1 (PENDING)
    db = SessionLocal()
    job_1 = Job(
        recruiter_id=uuid.UUID(recruiter["id"]),
        title="Senior Python Backend Engineer",
        company_name=company.company_name,
        description="Build scalable services with FastAPI and PostgreSQL.",
        requirements="Python 3.12+, SQL, Docker",
        location="Hà Nội",
        salary_type=SalaryType.NEGOTIABLE,
        status=JobStatus.PENDING,
    )
    db.add(job_1)
    db.commit()
    db.refresh(job_1)
    job_1_id = job_1.id
    db.close()

    # Candidate 1 must NOT receive notification yet
    notif_res = client.get("/api/v1/notifications", headers=c1_headers)
    assert notif_res.status_code == 200
    assert notif_res.json()["total"] == 0
    unread_res = client.get("/api/v1/notifications/unread-count", headers=c1_headers)
    assert unread_res.json()["unread_count"] == 0

    # 4. Negative test: Rejected job creates NO notification for followers
    db = SessionLocal()
    rejected_job = Job(
        recruiter_id=uuid.UUID(recruiter["id"]),
        title="Spam Job That Gets Rejected",
        company_name=company.company_name,
        description="Spam description",
        status=JobStatus.PENDING,
    )
    db.add(rejected_job)
    db.commit()
    db.refresh(rejected_job)
    rejected_job_id = rejected_job.id
    db.close()

    admin_job_service = AdminJobService(SessionLocal())
    admin_user = SessionLocal().query(User).filter(User.id == uuid.UUID(admin["id"])).first()
    admin_job_service.reject_job(rejected_job_id, admin_user)

    # Candidate 1 still has 0 notifications
    notif_res = client.get("/api/v1/notifications", headers=c1_headers)
    assert notif_res.json()["total"] == 0

    # 5. Admin APPROVED Job 1 for the first time
    admin_service = AdminJobService(SessionLocal())
    admin_service.approve_job(job_1_id, admin_user)

    # Now Candidate 1 must receive COMPANY_NEW_JOB notification
    notif_res = client.get("/api/v1/notifications", headers=c1_headers)
    assert notif_res.status_code == 200
    notif_data = notif_res.json()
    assert notif_data["total"] == 1
    notif_item = notif_data["items"][0]
    assert notif_item["type"] == NotificationType.COMPANY_NEW_JOB.value
    assert "Tech Innovators Corp vừa có việc làm mới" in notif_item["title"]
    assert "Senior Python Backend Engineer" in notif_item["message"]
    assert notif_item["target_type"] == "JOB"
    assert notif_item["target_id"] == str(job_1_id)
    assert notif_item["is_read"] is False

    # Candidate 1 unread count is 1
    unread_res = client.get("/api/v1/notifications/unread-count", headers=c1_headers)
    assert unread_res.json()["unread_count"] == 1

    # Candidate 2 (non-follower) received 0 notifications
    c2_notif_res = client.get("/api/v1/notifications", headers=c2_headers)
    assert c2_notif_res.json()["total"] == 0

    # Followed companies list now reflects active_job_count = 1
    list_res = client.get("/api/v1/candidate/followed-companies", headers=c1_headers)
    assert list_res.json()["items"][0]["active_job_count"] == 1

    # 6. Candidate 1 clicks notification -> opens Job Detail
    job_detail_res = client.get(f"/api/v1/jobs/{notif_item['target_id']}", headers=c1_headers)
    assert job_detail_res.status_code == 200
    assert job_detail_res.json()["title"] == "Senior Python Backend Engineer"

    # 7. Candidate 1 marks notification as read
    notif_id = notif_item["id"]
    mark_read_res = client.patch(f"/api/v1/notifications/{notif_id}/read", headers=c1_headers)
    assert mark_read_res.status_code == 200
    assert mark_read_res.json()["is_read"] is True

    unread_res = client.get("/api/v1/notifications/unread-count", headers=c1_headers)
    assert unread_res.json()["unread_count"] == 0

    # 8. Re-approval / idempotent event: no duplicate notification generated
    admin_service_retry = AdminJobService(SessionLocal())
    job_db = SessionLocal().query(Job).filter(Job.id == job_1_id).first()
    # Trigger notification logic again directly
    created = admin_service_retry._notify_company_followers_new_job(job_db)
    assert created == 0

    # Total notifications remains 1
    notif_res = client.get("/api/v1/notifications", headers=c1_headers)
    assert notif_res.json()["total"] == 1

    # 9. Candidate 1 UNFOLLOWS the company
    unfollow_res = client.delete(
        f"/api/v1/candidate/followed-companies/{company.id}",
        headers=c1_headers,
    )
    assert unfollow_res.status_code == 200
    assert unfollow_res.json()["is_following"] is False
    assert unfollow_res.json()["follower_count"] == 0

    # Company disappears from followed companies list
    list_res = client.get("/api/v1/candidate/followed-companies", headers=c1_headers)
    assert list_res.json()["total"] == 0
    assert len(list_res.json()["items"]) == 0

    # But historical notification is still readable
    notif_res = client.get("/api/v1/notifications", headers=c1_headers)
    assert notif_res.json()["total"] == 1

    # 10. Recruiter creates Job 2 and Admin approves it
    db = SessionLocal()
    job_2 = Job(
        recruiter_id=uuid.UUID(recruiter["id"]),
        title="DevOps Engineer",
        company_name=company.company_name,
        description="Kubernetes, Terraform, CI/CD pipelines.",
        location="Hà Nội",
        salary_type=SalaryType.NEGOTIABLE,
        status=JobStatus.PENDING,
    )
    db.add(job_2)
    db.commit()
    db.refresh(job_2)
    job_2_id = job_2.id
    db.close()

    admin_service.approve_job(job_2_id, admin_user)

    # Candidate 1 must NOT receive any notification for Job 2!
    notif_res = client.get("/api/v1/notifications", headers=c1_headers)
    assert notif_res.json()["total"] == 1  # Still only the first one
    job_ids = [n["target_id"] for n in notif_res.json()["items"]]
    assert str(job_2_id) not in job_ids

