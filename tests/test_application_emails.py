"""Integration & security tests for transactional job-application emails."""

from pathlib import Path
import smtplib
import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.main import app
from app.models.admin_audit_log import AdminAuditLog
from app.models.application import JobApplication, JobApplicationStatus
from app.models.job import Job, JobStatus
from app.models.notification import Notification, NotificationType
from app.models.user import User, UserRole
from app.services.email_service import EmailService
from auth_helpers import mark_email_verified


client = TestClient(app)
JOBS_BASE = "/api/v1/jobs"
CV_BASE = "/api/v1/candidate/cvs"
RECRUITER_APPS_BASE = "/api/v1/recruiters/applications"
MODERN_TEMPLATE_ID = "20000000-0000-0000-0000-000000000001"
EMAIL_PREFIX = "app_mail_test_"


@pytest.fixture(autouse=True)
def cleanup_application_email_test_data():
    yield
    with SessionLocal() as db:
        test_users = db.query(User).filter(User.email.like(f"{EMAIL_PREFIX}%")).all()
        user_ids = [u.id for u in test_users]
        if user_ids:
            jobs = db.query(Job).filter(Job.recruiter_id.in_(user_ids)).all()
            job_ids = [j.id for j in jobs]

            app_q = db.query(JobApplication).filter(
                (JobApplication.candidate_id.in_(user_ids))
                | (JobApplication.job_id.in_(job_ids) if job_ids else False)
            )
            apps = app_q.all()
            app_ids = [a.id for a in apps]

            if app_ids:
                db.query(Notification).filter(Notification.target_id.in_(app_ids)).delete(
                    synchronize_session=False
                )
                for application in apps:
                    db.delete(application)
                db.flush()

            db.query(Notification).filter(Notification.user_id.in_(user_ids)).delete(
                synchronize_session=False
            )
            if job_ids:
                db.query(Notification).filter(Notification.target_id.in_(job_ids)).delete(
                    synchronize_session=False
                )
                db.query(Job).filter(Job.id.in_(job_ids)).delete(synchronize_session=False)
            db.query(AdminAuditLog).filter(AdminAuditLog.admin_user_id.in_(user_ids)).delete(
                synchronize_session=False
            )
            for user in test_users:
                db.delete(user)
            db.commit()


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _register_and_login(role: UserRole, full_name: str) -> tuple[str, str, str]:
    email = f"{EMAIL_PREFIX}{uuid.uuid4().hex[:12]}@example.com"
    registered = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "password123",
            "full_name": full_name,
            "role": role.value,
        },
    )
    assert registered.status_code == 201, registered.text
    mark_email_verified(email)
    logged_in = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "password123"},
    )
    assert logged_in.status_code == 200, logged_in.text
    body = logged_in.json()
    return body["access_token"], body["user"]["id"], email


def _create_approved_job(recruiter_id: str, title: str, company_name: str = "Công ty Công nghệ GJob") -> str:
    with SessionLocal() as db:
        job = Job(
            recruiter_id=uuid.UUID(recruiter_id),
            title=title,
            description="Phát triển hệ thống Python FastAPI.",
            company_name=company_name,
            status=JobStatus.APPROVED,
        )
        db.add(job)
        db.commit()
        return str(job.id)


def _create_cv(candidate_token: str, title: str = "CV Backend Python") -> str:
    response = client.post(
        CV_BASE,
        json={
            "title": title,
            "template_id": MODERN_TEMPLATE_ID,
            "personal_info": {
                "full_name": "Nguyễn Văn Ứng Viên",
                "phone": "0987654321",
                "address": "123 Đường Giải Phóng, Hà Nội",
            },
        },
        headers=_headers(candidate_token),
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest.fixture
def captured_emails(monkeypatch):
    dispatched: list[dict] = []

    def spy_send_email(_self, *, to_email: str, subject: str, text: str, html: str | None = None) -> bool:
        dispatched.append(
            {
                "to_email": to_email,
                "subject": subject,
                "text": text,
                "html": html,
            }
        )
        return True

    monkeypatch.setattr(EmailService, "send_email", spy_send_email)
    return dispatched


def test_missing_mail_host_returns_false_without_opening_smtp_socket(monkeypatch):
    def forbid_socket(*_args, **_kwargs):
        raise AssertionError("smtplib.SMTP must not be called when MAIL_HOST is blank")

    monkeypatch.setattr(smtplib, "SMTP", forbid_socket)
    monkeypatch.setattr(settings, "MAIL_HOST", None)
    monkeypatch.setattr(settings, "MAIL_FROM", "noreply@gjob.vn")

    service = EmailService()
    assert (
        service.send_email(
            to_email="candidate@example.com",
            subject="Test",
            text="Body",
            html="<p>Body</p>",
        )
        is False
    )

    monkeypatch.setattr(settings, "MAIL_HOST", "   ")
    assert (
        service.send_email(
            to_email="candidate@example.com",
            subject="Test",
            text="Body",
        )
        is False
    )


def test_submit_application_sends_candidate_and_recruiter_emails_with_pii_minimization(
    captured_emails,
):
    recruiter_token, recruiter_id, recruiter_email = _register_and_login(
        UserRole.RECRUITER, "HR Công ty Sao Việt"
    )
    _ = recruiter_token
    candidate_token, candidate_id, candidate_email = _register_and_login(
        UserRole.CANDIDATE, "Trần Minh Khoa"
    )

    # Seed private candidate profile PII on User to verify none of it leaks into emails
    with SessionLocal() as db:
        candidate_user = db.get(User, uuid.UUID(candidate_id))
        assert candidate_user is not None
        candidate_user.phone = "0987654321"
        candidate_user.address = "123 Đường Giải Phóng, Hà Nội"
        db.commit()

    job_id = _create_approved_job(recruiter_id, "Kỹ sư Backend FastAPI", "Sao Việt Tech")
    cv_id = _create_cv(candidate_token, title="CV_RiengTu_0987654321.pdf")
    captured_emails.clear()

    applied = client.post(
        f"{JOBS_BASE}/{job_id}/applications",
        json={"cv_id": cv_id},
        headers=_headers(candidate_token),
    )
    assert applied.status_code == 201, applied.text
    app_id = applied.json()["id"]

    assert len(captured_emails) == 2
    by_recipient = {item["to_email"]: item for item in captured_emails}
    assert set(by_recipient.keys()) == {candidate_email, recruiter_email}

    # 1. Candidate confirmation email
    cand_mail = by_recipient[candidate_email]
    assert cand_mail["subject"] == "[GJob] Xác nhận nộp đơn ứng tuyển: Kỹ sư Backend FastAPI"
    assert "Đã ứng tuyển (Đang chờ xem xét)" in cand_mail["text"]
    assert f"/candidate/applications/{app_id}" in cand_mail["text"]
    assert cand_mail["html"] is not None
    assert f"/candidate/applications/{app_id}" in cand_mail["html"]

    # 2. Recruiter new-applicant email — strict PII minimization check
    rec_mail = by_recipient[recruiter_email]
    assert rec_mail["subject"] == "[GJob] Đơn ứng tuyển mới: Kỹ sư Backend FastAPI"
    assert "Trần Minh Khoa" in rec_mail["text"]
    assert f"/recruiter/applications/{app_id}" in rec_mail["text"]
    assert rec_mail["html"] is not None
    assert f"/recruiter/applications/{app_id}" in rec_mail["html"]

    rec_combined = f"{rec_mail['subject']} {rec_mail['text']} {rec_mail['html']}"
    assert candidate_email not in rec_combined
    assert "0987654321" not in rec_combined
    assert "123 Đường Giải Phóng" not in rec_combined
    assert "CV_RiengTu_0987654321.pdf" not in rec_combined

    # Duplicate apply returns 409 and sends zero extra emails
    duplicate = client.post(
        f"{JOBS_BASE}/{job_id}/applications",
        json={"cv_id": cv_id},
        headers=_headers(candidate_token),
    )
    assert duplicate.status_code == 409
    assert len(captured_emails) == 2


def test_recruiter_transitions_send_neutral_emails_and_prevent_duplicate_sends(
    captured_emails,
):
    recruiter_token, recruiter_id, _ = _register_and_login(UserRole.RECRUITER, "HR Minh Anh")
    candidate_token, _, candidate_email = _register_and_login(UserRole.CANDIDATE, "Lê Hoàng Nam")

    job_hire_id = _create_approved_job(recruiter_id, "Chuyên viên Dữ liệu", "FPT Data")
    job_reject_id = _create_approved_job(recruiter_id, "Kỹ sư AI", "FPT Data")
    cv_id = _create_cv(candidate_token)

    app_hire_id = client.post(
        f"{JOBS_BASE}/{job_hire_id}/applications",
        json={"cv_id": cv_id},
        headers=_headers(candidate_token),
    ).json()["id"]
    app_reject_id = client.post(
        f"{JOBS_BASE}/{job_reject_id}/applications",
        json={"cv_id": cv_id},
        headers=_headers(candidate_token),
    ).json()["id"]
    captured_emails.clear()

    # Step 1: SUBMITTED -> REVIEWING
    res_review = client.patch(
        f"{RECRUITER_APPS_BASE}/{app_hire_id}/review",
        headers=_headers(recruiter_token),
    )
    assert res_review.status_code == 200
    assert len(captured_emails) == 1
    assert captured_emails[-1]["to_email"] == candidate_email
    assert "Đang xem xét" in captured_emails[-1]["text"]

    # Idempotency: calling /review again when already REVIEWING -> 409, no duplicate email
    dup_review = client.patch(
        f"{RECRUITER_APPS_BASE}/{app_hire_id}/review",
        headers=_headers(recruiter_token),
    )
    assert dup_review.status_code == 409
    assert len(captured_emails) == 1

    # Step 2: REVIEWING -> SHORTLISTED (neutral wording, never promises interview)
    res_shortlist = client.patch(
        f"{RECRUITER_APPS_BASE}/{app_hire_id}/shortlist",
        headers=_headers(recruiter_token),
    )
    assert res_shortlist.status_code == 200
    assert len(captured_emails) == 2
    shortlist_mail = captured_emails[-1]
    assert "Danh sách ngắn" in shortlist_mail["text"]
    assert "nhà tuyển dụng có thể liên hệ với bạn" in shortlist_mail["text"]
    assert "phỏng vấn" not in shortlist_mail["text"].lower()
    assert "phỏng vấn" not in (shortlist_mail["html"] or "").lower()

    # Idempotency on /shortlist
    assert (
        client.patch(
            f"{RECRUITER_APPS_BASE}/{app_hire_id}/shortlist",
            headers=_headers(recruiter_token),
        ).status_code
        == 409
    )
    assert len(captured_emails) == 2

    # Step 3: SHORTLISTED -> HIRED (clear platform status boundary)
    res_hire = client.patch(
        f"{RECRUITER_APPS_BASE}/{app_hire_id}/hire",
        headers=_headers(recruiter_token),
    )
    assert res_hire.status_code == 200
    assert len(captured_emails) == 3
    hire_mail = captured_emails[-1]
    assert hire_mail["subject"] == "[GJob] Cập nhật trạng thái Đã tuyển: Chuyên viên Dữ liệu"
    assert "Đã tuyển trên hệ thống GJob" in hire_mail["text"]
    assert "do phía doanh nghiệp trao đổi trực tiếp" in hire_mail["text"]

    # Idempotency on /hire
    assert (
        client.patch(
            f"{RECRUITER_APPS_BASE}/{app_hire_id}/hire",
            headers=_headers(recruiter_token),
        ).status_code
        == 409
    )
    assert len(captured_emails) == 3

    # Step 4: SUBMITTED -> REJECTED (respectful, never fabricates rejection reasons)
    res_reject = client.patch(
        f"{RECRUITER_APPS_BASE}/{app_reject_id}/reject",
        headers=_headers(recruiter_token),
    )
    assert res_reject.status_code == 200
    assert len(captured_emails) == 4
    reject_mail = captured_emails[-1]
    assert "hồ sơ chưa được chọn trong đợt tuyển dụng này" in reject_mail["text"]
    for forbidden_reason in ("thiếu kinh nghiệm", "không đủ năng lực", "điểm thấp"):
        assert forbidden_reason not in reject_mail["text"].lower()

    # Idempotency on /reject
    assert (
        client.patch(
            f"{RECRUITER_APPS_BASE}/{app_reject_id}/reject",
            headers=_headers(recruiter_token),
        ).status_code
        == 409
    )
    assert len(captured_emails) == 4


def test_human_in_the_loop_invariant_no_ai_terms_in_emails_or_ai_service_coupling(
    captured_emails,
):
    recruiter_token, recruiter_id, _ = _register_and_login(UserRole.RECRUITER, "HR Kiểm Chứng")
    candidate_token, _, _ = _register_and_login(UserRole.CANDIDATE, "Ứng Viên Kiểm Chứng")
    job_id = _create_approved_job(recruiter_id, "Backend Engineer")
    cv_id = _create_cv(candidate_token)
    captured_emails.clear()

    app_id = client.post(
        f"{JOBS_BASE}/{job_id}/applications",
        json={"cv_id": cv_id},
        headers=_headers(candidate_token),
    ).json()["id"]
    client.patch(f"{RECRUITER_APPS_BASE}/{app_id}/review", headers=_headers(recruiter_token))
    client.patch(f"{RECRUITER_APPS_BASE}/{app_id}/shortlist", headers=_headers(recruiter_token))
    client.patch(f"{RECRUITER_APPS_BASE}/{app_id}/hire", headers=_headers(recruiter_token))

    assert len(captured_emails) == 5
    for mail in captured_emails:
        combined = f"{mail['subject']} {mail['text']}"
        for ai_term in ("ai matching", "điểm phù hợp", "xếp hạng", "ranking", "top n"):
            assert ai_term not in combined.lower()

    services_dir = Path(__file__).resolve().parents[1] / "app" / "services"
    ai_service_files = [
        "applicant_ranking_service.py",
        "baseline_matching_engine.py",
        "semantic_matching_service.py",
        "cv_job_match_service.py",
        "ranking_precompute.py",
    ]
    for filename in ai_service_files:
        source = (services_dir / filename).read_text(encoding="utf-8")
        assert "email_service" not in source, f"{filename} must not import email_service"
        assert "application_email_service" not in source, (
            f"{filename} must not import application_email_service"
        )


def test_smtp_multipart_sanitization_and_outage_does_not_break_apis(monkeypatch):
    sent_messages = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            self.host = host
            self.port = port

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def starttls(self):
            return None

        def login(self, username, password):
            return None

        def send_message(self, msg):
            sent_messages.append(msg)

    monkeypatch.setattr(settings, "MAIL_HOST", "smtp.test.local")
    monkeypatch.setattr(settings, "MAIL_FROM", "noreply@gjob.vn")
    monkeypatch.setattr(settings, "MAIL_USERNAME", "noreply@gjob.vn")
    monkeypatch.setattr(settings, "MAIL_PASSWORD", "app-password-mock")
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)

    recruiter_token, recruiter_id, _ = _register_and_login(UserRole.RECRUITER, "HR Bảo Mật")
    candidate_token, _, _ = _register_and_login(
        UserRole.CANDIDATE, "<script>alert(1)</script> Nguyễn An"
    )
    sent_messages.clear()

    job_id = _create_approved_job(
        recruiter_id,
        "DevOps\r\nBcc: attacker@evil.com <b>Pro</b>",
        "Công ty <img src=x onerror=alert(1)>",
    )
    cv_id = _create_cv(candidate_token)

    applied = client.post(
        f"{JOBS_BASE}/{job_id}/applications",
        json={"cv_id": cv_id},
        headers=_headers(candidate_token),
    )
    assert applied.status_code == 201
    app_id = applied.json()["id"]
    assert len(sent_messages) == 2

    for msg in sent_messages:
        assert "\r" not in msg["Subject"]
        assert "\n" not in msg["Subject"]
        assert msg.is_multipart()
        html_part = msg.get_body(preferencelist=("html",))
        assert html_part is not None
        html_content = html_part.get_content()
        assert "<script>" not in html_content
        assert "<img" not in html_content

    # Simulate total SMTP network outage — transition must still return 200 and commit DB
    class BrokenSMTP:
        def __init__(self, *_args, **_kwargs):
            raise TimeoutError("SMTP connection timed out")

    monkeypatch.setattr(smtplib, "SMTP", BrokenSMTP)

    reviewed = client.patch(
        f"{RECRUITER_APPS_BASE}/{app_id}/review",
        headers=_headers(recruiter_token),
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == JobApplicationStatus.REVIEWING.value

    with SessionLocal() as db:
        persisted = db.get(JobApplication, uuid.UUID(app_id))
        assert persisted is not None
        assert persisted.status == JobApplicationStatus.REVIEWING
        in_app_notif = (
            db.query(Notification)
            .filter(
                Notification.target_id == uuid.UUID(app_id),
                Notification.type == NotificationType.APPLICATION_STATUS_CHANGED,
            )
            .first()
        )
        assert in_app_notif is not None


def test_admin_job_approve_and_reject_send_recruiter_emails_and_prevent_duplicates(
    captured_emails,
):
    admin_email = f"{EMAIL_PREFIX}admin_{uuid.uuid4().hex[:10]}@example.com"
    with SessionLocal() as db:
        db.add(
            User(
                email=admin_email,
                password_hash=hash_password("password123"),
                full_name="Admin Kiểm Duyệt",
                role=UserRole.ADMIN,
            )
        )
        db.commit()
    admin_login = client.post(
        "/api/v1/auth/login",
        json={"email": admin_email, "password": "password123"},
    )
    assert admin_login.status_code == 200
    admin_token = admin_login.json()["access_token"]

    _, recruiter_id, recruiter_email = _register_and_login(
        UserRole.RECRUITER, "HR Công ty Bình Minh"
    )

    with SessionLocal() as db:
        pending_approve = Job(
            recruiter_id=uuid.UUID(recruiter_id),
            title="Kỹ sư Phần mềm Nhúng",
            description="Lập trình C/C++.",
            company_name="Công ty Bình Minh",
            status=JobStatus.PENDING,
        )
        pending_reject = Job(
            recruiter_id=uuid.UUID(recruiter_id),
            title="Cộng tác viên Nhập liệu",
            description="Xử lý tài liệu.",
            company_name="Công ty Bình Minh",
            status=JobStatus.PENDING,
        )
        db.add_all([pending_approve, pending_reject])
        db.commit()
        approve_job_id = str(pending_approve.id)
        reject_job_id = str(pending_reject.id)

    captured_emails.clear()

    # 1. Admin approves pending job -> sends 1 email to recruiter
    res_approve = client.patch(
        f"/api/v1/admin/jobs/{approve_job_id}/approve",
        headers=_headers(admin_token),
    )
    assert res_approve.status_code == 200, res_approve.text
    assert len(captured_emails) == 1
    approve_mail = captured_emails[-1]
    assert approve_mail["to_email"] == recruiter_email
    assert approve_mail["subject"] == "[GJob] Tin tuyển dụng đã được duyệt: Kỹ sư Phần mềm Nhúng"
    assert "Đang hiển thị" in approve_mail["text"]
    assert f"/recruiter/jobs/{approve_job_id}" in approve_mail["text"]
    assert approve_mail["html"] is not None
    assert f"/recruiter/jobs/{approve_job_id}" in approve_mail["html"]

    # Duplicate approve returns 409 and sends NO extra email
    dup_approve = client.patch(
        f"/api/v1/admin/jobs/{approve_job_id}/approve",
        headers=_headers(admin_token),
    )
    assert dup_approve.status_code == 409
    assert len(captured_emails) == 1

    # 2. Admin rejects pending job -> sends 1 neutral email to recruiter without fabricated reason
    res_reject = client.patch(
        f"/api/v1/admin/jobs/{reject_job_id}/reject",
        headers=_headers(admin_token),
    )
    assert res_reject.status_code == 200, res_reject.text
    assert len(captured_emails) == 2
    reject_mail = captured_emails[-1]
    assert reject_mail["to_email"] == recruiter_email
    assert (
        reject_mail["subject"]
        == "[GJob] Cập nhật kiểm duyệt tin tuyển dụng: Cộng tác viên Nhập liệu"
    )
    assert "Chưa được duyệt" in reject_mail["text"]
    assert "tin đăng chưa được phê duyệt hiển thị" in reject_mail["text"]
    assert f"/recruiter/jobs/{reject_job_id}" in reject_mail["text"]
    assert reject_mail["html"] is not None

    # Duplicate reject returns 409 and sends NO extra email
    dup_reject = client.patch(
        f"/api/v1/admin/jobs/{reject_job_id}/reject",
        headers=_headers(admin_token),
    )
    assert dup_reject.status_code == 409
    assert len(captured_emails) == 2
