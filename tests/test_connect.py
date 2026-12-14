import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from starlette.websockets import WebSocketDisconnect

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.main import app
from app.models.application import JobApplication, JobApplicationStatus
from app.models.candidate_public_profile import CandidatePublicProfile
from app.models.connect import (
    ConnectConversation,
    ConnectConversationStatus,
    ConnectMessage,
)
from app.models.cv import CV, CVSourceType
from app.models.job import EmploymentType, Job, JobStatus, SalaryType, WorkMode
from app.models.notification import Notification, NotificationTargetType, NotificationType
from app.models.recruiter_profile import RecruiterProfile
from app.models.subscription import (
    RecruiterSubscription,
    SubscriptionPlan,
    SubscriptionSource,
    SubscriptionStatus,
)
from app.models.user import User, UserRole
from app.schemas.subscription import RecruiterFeature
from app.services.connect_attachment_storage import delete_connect_attachment


client = TestClient(app)
PREFIX = "connect_phase2_"


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _create_user_and_token(
    role: UserRole,
    *,
    full_name: str,
    company_name: str | None = None,
) -> tuple[User, str]:
    db = SessionLocal()
    try:
        user = User(
            email=f"{PREFIX}{uuid.uuid4().hex}@example.com",
            password_hash=hash_password("password123"),
            full_name=full_name,
            role=role,
            phone="0909888777",
            address="72 Trần Đại Nghĩa, Hai Bà Trưng, Hà Nội",
            is_active=True,
            email_verified=True,
        )
        db.add(user)
        db.flush()
        if role == UserRole.RECRUITER and company_name:
            db.add(
                RecruiterProfile(
                    user_id=user.id,
                    company_name=company_name,
                )
            )
        db.commit()
        db.refresh(user)
        db.expunge(user)
    finally:
        db.close()

    login = client.post(
        "/api/v1/auth/login",
        json={"email": user.email, "password": "password123"},
    )
    assert login.status_code == 200
    return user, login.json()["access_token"]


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


def _create_public_cv(candidate_id: uuid.UUID, *, is_public: bool = True) -> CV:
    db = SessionLocal()
    try:
        cv = CV(
            candidate_id=candidate_id,
            source_type=CVSourceType.BUILDER,
            title="Senior Python Backend CV",
            personal_info={
                "full_name": "Candidate Private Name",
                "email": "secret_candidate_cv@example.com",
                "phone": "0988111222",
                "address": "Số 18 Ngõ 4, Cầu Giấy, Hà Nội",
            },
            skills=[
                {"name": "Python", "level": "ADVANCED"},
                {"name": "FastAPI", "level": "ADVANCED"},
                {"name": "PostgreSQL", "level": "INTERMEDIATE"},
            ],
            experiences=[
                {
                    "company_name": "FPT Software",
                    "position": "Backend Engineer",
                    "start_date": "2023-01",
                    "end_date": "2025-12",
                }
            ],
        )
        db.add(cv)
        db.flush()
        if is_public:
            db.add(
                CandidatePublicProfile(
                    user_id=candidate_id,
                    public_cv_id=cv.id,
                    is_public=True,
                )
            )
        db.commit()
        db.refresh(cv)
        db.expunge(cv)
        return cv
    finally:
        db.close()


def _create_job_and_application(
    recruiter_id: uuid.UUID,
    candidate_id: uuid.UUID,
    cv_id: uuid.UUID,
) -> tuple[Job, JobApplication]:
    db = SessionLocal()
    try:
        job = Job(
            recruiter_id=recruiter_id,
            title="Backend Python Developer",
            company_name="TechCorp Vietnam",
            location="Hà Nội",
            employment_type=EmploymentType.FULL_TIME,
            work_mode=WorkMode.HYBRID,
            salary_type=SalaryType.RANGE,
            salary_min=25000000,
            salary_max=40000000,
            salary_currency="VND",
            description="Build scalable APIs with FastAPI and PostgreSQL.",
            status=JobStatus.APPROVED,
        )
        db.add(job)
        db.flush()
        application = JobApplication(
            job_id=job.id,
            candidate_id=candidate_id,
            cv_id=cv_id,
            status=JobApplicationStatus.SUBMITTED,
        )
        db.add(application)
        db.commit()
        db.refresh(job)
        db.refresh(application)
        db.expunge(job)
        db.expunge(application)
        return job, application
    finally:
        db.close()


@pytest.fixture(autouse=True)
def clean_connect_test_rows():
    yield
    db = SessionLocal()
    try:
        users = list(db.scalars(select(User).where(User.email.like(f"{PREFIX}%"))))
        user_ids = [u.id for u in users]
        if user_ids:
            convs = list(
                db.scalars(
                    select(ConnectConversation).where(
                        (ConnectConversation.recruiter_id.in_(user_ids))
                        | (ConnectConversation.candidate_id.in_(user_ids))
                    )
                )
            )
            conv_ids = [c.id for c in convs]
            if conv_ids:
                for msg in db.scalars(
                    select(ConnectMessage).where(ConnectMessage.conversation_id.in_(conv_ids))
                ):
                    delete_connect_attachment(msg.attachment_storage_key)
                    db.delete(msg)
                db.flush()
                for conv in convs:
                    db.delete(conv)
                db.flush()

            for notif in db.scalars(select(Notification).where(Notification.user_id.in_(user_ids))):
                db.delete(notif)
            for app_row in db.scalars(
                select(JobApplication).where(JobApplication.candidate_id.in_(user_ids))
            ):
                db.delete(app_row)
            db.flush()
            for job in db.scalars(select(Job).where(Job.recruiter_id.in_(user_ids))):
                db.delete(job)
            for pub in db.scalars(
                select(CandidatePublicProfile).where(
                    CandidatePublicProfile.user_id.in_(user_ids)
                )
            ):
                db.delete(pub)
            for cv in db.scalars(select(CV).where(CV.candidate_id.in_(user_ids))):
                db.delete(cv)
            for sub in db.scalars(
                select(RecruiterSubscription).where(
                    RecruiterSubscription.recruiter_id.in_(user_ids)
                )
            ):
                db.delete(sub)
            for prof in db.scalars(
                select(RecruiterProfile).where(RecruiterProfile.user_id.in_(user_ids))
            ):
                db.delete(prof)
            db.flush()
            for user in users:
                db.delete(user)
            db.commit()
    finally:
        db.close()


def test_free_recruiter_blocked_from_outreach_and_status():
    free_rec, free_token = _create_user_and_token(
        UserRole.RECRUITER, full_name="Free Recruiter", company_name="Free Co"
    )
    cand, _ = _create_user_and_token(UserRole.CANDIDATE, full_name="Public Candidate")
    _create_public_cv(cand.id, is_public=True)

    status_res = client.get(
        f"/api/v1/connect/outreach-status/{cand.id}", headers=_headers(free_token)
    )
    assert status_res.status_code == 403
    assert status_res.json()["detail"]["code"] == "FEATURE_NOT_INCLUDED"
    assert status_res.json()["detail"]["feature"] == RecruiterFeature.TALENT_SEARCH_CONNECT.value

    outreach_res = client.post(
        "/api/v1/connect/outreach",
        headers=_headers(free_token),
        json={
            "candidate_id": str(cand.id),
            "initial_message": "Chào bạn, bên mình muốn mời bạn trao đổi vị trí Backend Engineer.",
        },
    )
    assert outreach_res.status_code == 403
    assert outreach_res.json()["detail"]["code"] == "FEATURE_NOT_INCLUDED"


def test_outreach_accept_chat_read_notifications_and_anti_spam():
    pro_rec, pro_token = _create_user_and_token(
        UserRole.RECRUITER, full_name="Minh HR", company_name="GJob Tech JSC"
    )
    _grant_plan(pro_rec.id, "PRO_MONTHLY")

    hidden_cand, _ = _create_user_and_token(UserRole.CANDIDATE, full_name="Hidden Candidate")
    _create_public_cv(hidden_cand.id, is_public=False)

    cand, cand_token = _create_user_and_token(UserRole.CANDIDATE, full_name="Lan Dev")
    _create_public_cv(cand.id, is_public=True)

    # Hidden candidate cannot be outreached
    hidden_res = client.post(
        "/api/v1/connect/outreach",
        headers=_headers(pro_token),
        json={
            "candidate_id": str(hidden_cand.id),
            "initial_message": "Chào bạn, mình rất ấn tượng với hồ sơ của bạn.",
        },
    )
    assert hidden_res.status_code == 404

    # Outreach status before invite
    before = client.get(f"/api/v1/connect/outreach-status/{cand.id}", headers=_headers(pro_token))
    assert before.status_code == 200
    assert before.json()["exists"] is False

    # Send outreach invite (mock EmailService so no SMTP call is made)
    with patch("app.services.connect_service.EmailService.send_email") as mock_email:
        create_res = client.post(
            "/api/v1/connect/outreach",
            headers=_headers(pro_token),
            json={
                "candidate_id": str(cand.id),
                "initial_message": "Chào Lan, GJob Tech JSC rất ấn tượng với CV Backend Python của bạn!",
            },
        )
    assert create_res.status_code == 201
    conv = create_res.json()
    conv_id = conv["id"]
    assert conv["status"] == ConnectConversationStatus.PENDING.value
    assert conv["candidate"]["full_name"] == "Lan Dev"
    assert conv["candidate"]["location"] == "Hà Nội"
    # Verify no PII leak in payload
    dumped = str(conv)
    assert "secret_candidate_cv@example.com" not in dumped
    assert "0988111222" not in dumped
    assert "0909888777" not in dumped
    mock_email.assert_called_once()

    # Duplicate outreach rejected (409)
    dup_res = client.post(
        "/api/v1/connect/outreach",
        headers=_headers(pro_token),
        json={
            "candidate_id": str(cand.id),
            "initial_message": "Mình gửi lại lời mời thứ 2 cho bạn nhé!",
        },
    )
    assert dup_res.status_code == 409

    # Anti-spam: recruiter cannot send a 2nd message while PENDING
    spam_res = client.post(
        f"/api/v1/connect/conversations/{conv_id}/messages",
        headers=_headers(pro_token),
        json={"content": "Ping lại bạn lần 2!"},
    )
    assert spam_res.status_code == 409

    # Outreach status reports PENDING
    after = client.get(f"/api/v1/connect/outreach-status/{cand.id}", headers=_headers(pro_token))
    assert after.status_code == 200
    assert after.json()["exists"] is True
    assert after.json()["status"] == ConnectConversationStatus.PENDING.value

    # Candidate unread summary shows 1 unread message + 1 pending invite
    cand_unread = client.get("/api/v1/connect/unread-count", headers=_headers(cand_token))
    assert cand_unread.status_code == 200
    assert cand_unread.json() == {"unread_count": 1, "pending_count": 1}

    # Connect alerts live exclusively in Connect (not duplicated in the general bell table)
    db = SessionLocal()
    try:
        notifs = list(db.scalars(select(Notification).where(Notification.user_id == cand.id)))
        assert len(notifs) == 0
    finally:
        db.close()

    # Candidate accepts invite
    acc_res = client.post(
        f"/api/v1/connect/conversations/{conv_id}/respond",
        headers=_headers(cand_token),
        json={"action": "ACCEPT"},
    )
    assert acc_res.status_code == 200
    assert acc_res.json()["status"] == ConnectConversationStatus.ACCEPTED.value

    # Recruiter bell stays clean (Connect acceptance is shown in Connect UI)
    db = SessionLocal()
    try:
        rec_notifs = list(db.scalars(select(Notification).where(Notification.user_id == pro_rec.id)))
        assert len(rec_notifs) == 0
    finally:
        db.close()

    # Candidate sends reply
    msg_res = client.post(
        f"/api/v1/connect/conversations/{conv_id}/messages",
        headers=_headers(cand_token),
        json={"content": "Cảm ơn anh Minh, mình rất quan tâm đến vị trí này!"},
    )
    assert msg_res.status_code == 201
    assert msg_res.json()["sender_id"] == str(cand.id)

    # Recruiter sees unread_count == 1, then marks read
    rec_unread = client.get("/api/v1/connect/unread-count", headers=_headers(pro_token))
    assert rec_unread.status_code == 200
    assert rec_unread.json()["unread_count"] == 1

    read_res = client.post(
        f"/api/v1/connect/conversations/{conv_id}/read",
        headers=_headers(pro_token),
    )
    assert read_res.status_code == 200
    assert read_res.json()["marked_count"] == 1
    assert read_res.json()["read_at"] is not None

    rec_unread_after = client.get("/api/v1/connect/unread-count", headers=_headers(pro_token))
    assert rec_unread_after.json()["unread_count"] == 0

    # Messages list includes both messages and read_at on candidate's message
    msgs_res = client.get(
        f"/api/v1/connect/conversations/{conv_id}/messages",
        headers=_headers(cand_token),
    )
    assert msgs_res.status_code == 200
    items = msgs_res.json()["items"]
    assert len(items) == 2
    assert items[1]["read_at"] is not None


def test_decline_locks_conversation_and_blocks_reinvite():
    pro_rec, pro_token = _create_user_and_token(
        UserRole.RECRUITER, full_name="HR Decline Test", company_name="Acme Co"
    )
    _grant_plan(pro_rec.id, "PRO_MONTHLY")
    cand, cand_token = _create_user_and_token(UserRole.CANDIDATE, full_name="Candidate Decline")
    _create_public_cv(cand.id, is_public=True)

    with patch("app.services.connect_service.EmailService.send_email"):
        create_res = client.post(
            "/api/v1/connect/outreach",
            headers=_headers(pro_token),
            json={
                "candidate_id": str(cand.id),
                "initial_message": "Chào bạn, mời bạn xem qua cơ hội làm việc bên mình.",
            },
        )
    assert create_res.status_code == 201
    conv_id = create_res.json()["id"]

    dec_res = client.post(
        f"/api/v1/connect/conversations/{conv_id}/respond",
        headers=_headers(cand_token),
        json={"action": "DECLINE"},
    )
    assert dec_res.status_code == 200
    assert dec_res.json()["status"] == ConnectConversationStatus.DECLINED.value

    # Recruiter cannot send messages
    send_res = client.post(
        f"/api/v1/connect/conversations/{conv_id}/messages",
        headers=_headers(pro_token),
        json={"content": "Xin hãy suy nghĩ lại nhé!"},
    )
    assert send_res.status_code == 409

    # Recruiter cannot re-invite the same candidate
    reinvite_res = client.post(
        "/api/v1/connect/outreach",
        headers=_headers(pro_token),
        json={
            "candidate_id": str(cand.id),
            "initial_message": "Mình gửi lại lời mời mới cho bạn đây.",
        },
    )
    assert reinvite_res.status_code == 409


def test_from_application_idempotent_and_idor_protection():
    rec, rec_token = _create_user_and_token(
        UserRole.RECRUITER, full_name="App Recruiter", company_name="TechCorp Vietnam"
    )
    cand, cand_token = _create_user_and_token(UserRole.CANDIDATE, full_name="App Candidate")
    outsider, outsider_token = _create_user_and_token(
        UserRole.CANDIDATE, full_name="Outsider User"
    )
    cv = _create_public_cv(cand.id, is_public=False)
    job, application = _create_job_and_application(rec.id, cand.id, cv.id)

    # Free recruiter CAN open Connect from an existing application
    res1 = client.post(
        f"/api/v1/connect/from-application/{application.id}",
        headers=_headers(rec_token),
    )
    assert res1.status_code == 200
    conv1 = res1.json()
    assert conv1["status"] == ConnectConversationStatus.ACCEPTED.value
    assert conv1["job"]["id"] == str(job.id)
    assert conv1["application"]["id"] == str(application.id)

    # Candidate calling same endpoint gets the exact same conversation (idempotent)
    res2 = client.post(
        f"/api/v1/connect/from-application/{application.id}",
        headers=_headers(cand_token),
    )
    assert res2.status_code == 200
    assert res2.json()["id"] == conv1["id"]

    # Outsider gets 404 on from-application, messages, and send
    assert (
        client.post(
            f"/api/v1/connect/from-application/{application.id}",
            headers=_headers(outsider_token),
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/connect/conversations/{conv1['id']}/messages",
            headers=_headers(outsider_token),
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/connect/conversations/{conv1['id']}/messages",
            headers=_headers(outsider_token),
            json={"content": "Hack attempt"},
        ).status_code
        == 404
    )


def test_connect_websocket_auth_and_ping():
    user, token = _create_user_and_token(UserRole.CANDIDATE, full_name="WS Candidate")

    # Invalid token closes with 4401
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/api/v1/connect/ws?token=invalid-token"):
            pass
    assert exc_info.value.code == 4401

    # Valid token receives ready + pong
    with client.websocket_connect(f"/api/v1/connect/ws?token={token}") as ws:
        ready = ws.receive_json()
        assert ready["event"] == "connect.ready"
        assert ready["user_id"] == str(user.id)
        ws.send_text("ping")
        pong = ws.receive_json()
        assert pong == {"event": "pong"}


def test_connect_attachments_upload_download_validation_and_idor():
    rec, rec_token = _create_user_and_token(
        UserRole.RECRUITER, full_name="Attach HR", company_name="Attach Co"
    )
    _grant_plan(rec.id, "PRO_MONTHLY")
    cand, cand_token = _create_user_and_token(UserRole.CANDIDATE, full_name="Attach Candidate")
    outsider, outsider_token = _create_user_and_token(UserRole.CANDIDATE, full_name="Outsider")
    _create_public_cv(cand.id, is_public=True)

    with patch("app.services.connect_service.EmailService.send_email"):
        outreach = client.post(
            "/api/v1/connect/outreach",
            headers=_headers(rec_token),
            json={
                "candidate_id": str(cand.id),
                "initial_message": "Chào bạn, bên mình muốn trao đổi về vị trí mới.",
            },
        )
    assert outreach.status_code == 201
    conv_id = outreach.json()["id"]

    # Minimal valid PNG header & minimal PDF header
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n"

    # Blocked while conversation is PENDING (anti-spam)
    pending_upload = client.post(
        f"/api/v1/connect/conversations/{conv_id}/attachments",
        headers=_headers(rec_token),
        files={"file": ("jd.pdf", pdf_bytes, "application/pdf")},
    )
    assert pending_upload.status_code == 409

    # Candidate accepts invite
    acc = client.post(
        f"/api/v1/connect/conversations/{conv_id}/respond",
        headers=_headers(cand_token),
        json={"action": "ACCEPT"},
    )
    assert acc.status_code == 200

    # Unsupported extension rejected (422)
    bad_ext = client.post(
        f"/api/v1/connect/conversations/{conv_id}/attachments",
        headers=_headers(rec_token),
        files={"file": ("malware.exe", b"MZ123456", "application/octet-stream")},
    )
    assert bad_ext.status_code == 422

    # Spoofed magic bytes rejected (422)
    spoofed = client.post(
        f"/api/v1/connect/conversations/{conv_id}/attachments",
        headers=_headers(rec_token),
        files={"file": ("fake.png", b"<html>alert(1)</html>", "image/png")},
    )
    assert spoofed.status_code == 422

    # Valid PNG upload without text caption succeeds
    img_res = client.post(
        f"/api/v1/connect/conversations/{conv_id}/attachments",
        headers=_headers(cand_token),
        files={"file": ("portfolio.png", png_bytes, "image/png")},
    )
    assert img_res.status_code == 201
    img_msg = img_res.json()
    assert img_msg["content"] == ""
    assert img_msg["attachment"]["filename"] == "portfolio.png"
    assert img_msg["attachment"]["mime_type"] == "image/png"
    assert img_msg["attachment"]["is_image"] is True
    assert "storage_key" not in str(img_msg)

    # Recruiter can fetch image inline with nosniff; outsider gets 404 (IDOR)
    fetch_img = client.get(
        f"/api/v1/connect/conversations/{conv_id}/messages/{img_msg['id']}/attachment",
        headers=_headers(rec_token),
    )
    assert fetch_img.status_code == 200
    assert fetch_img.headers["content-type"] == "image/png"
    assert fetch_img.headers.get("x-content-type-options") == "nosniff"
    assert fetch_img.content == png_bytes

    outsider_fetch = client.get(
        f"/api/v1/connect/conversations/{conv_id}/messages/{img_msg['id']}/attachment",
        headers=_headers(outsider_token),
    )
    assert outsider_fetch.status_code == 404

    # Valid PDF upload with caption succeeds and supports ?download=true
    pdf_res = client.post(
        f"/api/v1/connect/conversations/{conv_id}/attachments",
        headers=_headers(rec_token),
        files={"file": ("JD_Backend.pdf", pdf_bytes, "application/pdf")},
        data={"content": "Mình gửi bạn mô tả công việc chi tiết nhé!"},
    )
    assert pdf_res.status_code == 201
    pdf_msg = pdf_res.json()
    assert pdf_msg["content"] == "Mình gửi bạn mô tả công việc chi tiết nhé!"
    assert pdf_msg["attachment"]["is_image"] is False
    assert pdf_msg["attachment"]["filename"] == "JD_Backend.pdf"

    dl_pdf = client.get(
        f"/api/v1/connect/conversations/{conv_id}/messages/{pdf_msg['id']}/attachment?download=true",
        headers=_headers(cand_token),
    )
    assert dl_pdf.status_code == 200
    assert "attachment" in dl_pdf.headers.get("content-disposition", "")
    assert dl_pdf.content == pdf_bytes


def test_connect_websocket_typing_relay_and_idor_guard():
    rec, rec_token = _create_user_and_token(
        UserRole.RECRUITER, full_name="Typing HR", company_name="Typing Co"
    )
    cand, _ = _create_user_and_token(UserRole.CANDIDATE, full_name="Typing Candidate")
    _, outsider_token = _create_user_and_token(UserRole.CANDIDATE, full_name="Outsider Typist")
    cv = _create_public_cv(cand.id, is_public=False)
    _, application = _create_job_and_application(rec.id, cand.id, cv.id)

    conv_res = client.post(
        f"/api/v1/connect/from-application/{application.id}",
        headers=_headers(rec_token),
    )
    assert conv_res.status_code == 200
    conv_id = conv_res.json()["id"]

    with patch("app.routers.connect.connect_ws_manager.send_to_user", new_callable=AsyncMock) as mock_send:
        # Outsider typing event must NOT be relayed (IDOR guard)
        with client.websocket_connect(f"/api/v1/connect/ws?token={outsider_token}") as out_ws:
            assert out_ws.receive_json()["event"] == "connect.ready"
            out_ws.send_json(
                {"event": "connect.typing", "conversation_id": conv_id, "is_typing": True}
            )
            out_ws.send_text("ping")
            assert out_ws.receive_json() == {"event": "pong"}
        mock_send.assert_not_called()

        # Recruiter typing event IS relayed immediately to candidate
        with client.websocket_connect(f"/api/v1/connect/ws?token={rec_token}") as rec_ws:
            assert rec_ws.receive_json()["event"] == "connect.ready"
            rec_ws.send_json(
                {"event": "connect.typing", "conversation_id": conv_id, "is_typing": True}
            )
            rec_ws.send_text("ping")
            assert rec_ws.receive_json() == {"event": "pong"}

        mock_send.assert_awaited_once_with(
            cand.id,
            {
                "event": "connect.typing",
                "conversation_id": conv_id,
                "sender_id": str(rec.id),
                "is_typing": True,
            },
        )
