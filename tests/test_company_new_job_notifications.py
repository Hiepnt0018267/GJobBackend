"""Integration and unit tests for COMPANY_NEW_JOB notifications on job approval.

Mandatory test coverage:
- PENDING -> APPROVED sends notification to followers.
- PENDING does not send.
- REJECTED does not send.
- CLOSED does not send.
- APPROVED -> APPROVED does not send again (re-approval / re-moderation after edit).
- Only followers of the exact company receive notification.
- Candidate who unfollowed before approval does not receive notification.
- Candidate following a different company does not receive notification.
- Legacy job missing recruiter_id approves safely without error.
- Company with 0 followers approves normally without error (no HTTP 500).
- Recruiter still receives JOB_APPROVED as before.
- Notification has target_type=JOB and target_id=job.id.
- Title and message are properly sanitized against HTML tags, whitespace, and excessive length.
- Transaction safety: one failed recipient does not drop notifications for other recipients.
"""

import uuid
import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.models.admin_audit_log import AdminAuditLog
from app.models.candidate_company_follow import CandidateCompanyFollow
from app.models.job import EmploymentType, ExperienceLevel, Job, JobLevel, JobStatus, SalaryType
from app.models.notification import Notification, NotificationTargetType, NotificationType
from app.models.recruiter_profile import RecruiterProfile
from app.models.user import User, UserRole
from app.repositories.company_follow_repository import CompanyFollowRepository
from app.schemas.job import JobUpdateRequest
from app.services.admin_job_service import AdminJobService
from app.services.notification_event_service import (
    build_company_new_job_notification,
    NotificationEventService,
)
from app.services.recruiter_job_service import RecruiterJobService


PREFIX = "test_comp_notif_"


def _create_user(db, role: UserRole, label: str) -> User:
    user = User(
        email=f"{PREFIX}{label}_{uuid.uuid4().hex[:8]}@example.com",
        password_hash="fake-hash",
        full_name=f"User {label}",
        phone="0911000000" if role is UserRole.CANDIDATE else "0922000000",
        role=role,
        is_active=True,
        email_verified=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _create_recruiter_with_profile(db, company_name: str) -> tuple[User, RecruiterProfile]:
    user = _create_user(db, UserRole.RECRUITER, f"rec_{company_name}")
    profile = RecruiterProfile(
        user_id=user.id,
        company_name=company_name,
        company_website="https://example.com",
        company_description="A good company",
    )
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return user, profile


def _create_job(db, recruiter_id: uuid.UUID | None, title: str, company_name: str, status: JobStatus = JobStatus.PENDING) -> Job:
    job = Job(
        recruiter_id=recruiter_id,
        title=title,
        description="Job description for test",
        company_name=company_name,
        salary_type=SalaryType.NEGOTIABLE,
        salary_currency="VND",
        vacancies=1,
        requirements="Requirements text",
        status=status,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def test_build_company_new_job_notification_sanitization():
    # 1. Normal clean copy
    copy = build_company_new_job_notification("VNG Corporation", "Senior Python Engineer")
    assert copy.title == "VNG Corporation vừa có việc làm mới"
    assert copy.message == "VNG Corporation đang tuyển Senior Python Engineer. Xem thông tin và ứng tuyển ngay."

    # 2. HTML stripping and whitespace collapsing
    xss_copy = build_company_new_job_notification(
        "  <script>alert('xss')</script><b>TechCorp</b>   ",
        "  <div>Backend <a href='#'>Lead</a></div>  \n\t",
    )
    assert xss_copy.title == "TechCorp vừa có việc làm mới"
    assert xss_copy.message == "TechCorp đang tuyển Backend Lead. Xem thông tin và ứng tuyển ngay."

    # 3. Fallback when empty or whitespace
    fallback_copy = build_company_new_job_notification("", "   ")
    assert fallback_copy.title == "Công ty vừa có việc làm mới"
    assert fallback_copy.message == "Công ty đang tuyển vị trí mới. Xem thông tin và ứng tuyển ngay."

    # 4. Length truncation
    huge_company = "A" * 300
    huge_title = "B" * 500
    long_copy = build_company_new_job_notification(huge_company, huge_title)
    assert len(long_copy.title) <= 200
    assert len(long_copy.message) <= 2000


def test_pending_to_approved_sends_company_new_job_notification_to_followers():
    db = SessionLocal()
    admin_user = _create_user(db, UserRole.ADMIN, "admin")
    recruiter_a, profile_a = _create_recruiter_with_profile(db, "Alpha Corp")
    recruiter_b, profile_b = _create_recruiter_with_profile(db, "Beta Corp")

    candidate_1 = _create_user(db, UserRole.CANDIDATE, "cand1")
    candidate_2 = _create_user(db, UserRole.CANDIDATE, "cand2")
    candidate_other = _create_user(db, UserRole.CANDIDATE, "cand_other")
    candidate_unfollowed = _create_user(db, UserRole.CANDIDATE, "cand_unfollowed")

    # Candidate 1 and 2 follow Alpha Corp
    follow_repo = CompanyFollowRepository(db)
    follow_repo.create(CandidateCompanyFollow(candidate_id=candidate_1.id, recruiter_profile_id=profile_a.id))
    follow_repo.create(CandidateCompanyFollow(candidate_id=candidate_2.id, recruiter_profile_id=profile_a.id))

    # Candidate other follows Beta Corp only
    follow_repo.create(CandidateCompanyFollow(candidate_id=candidate_other.id, recruiter_profile_id=profile_b.id))

    # Candidate unfollowed follows Alpha Corp, then unfollows before approval
    follow_repo.create(CandidateCompanyFollow(candidate_id=candidate_unfollowed.id, recruiter_profile_id=profile_a.id))
    follow_repo.delete(candidate_unfollowed.id, profile_a.id)

    # Recruiter A creates a pending job
    job = _create_job(db, recruiter_a.id, "Fullstack Developer", "Alpha Corp", JobStatus.PENDING)

    # Verify no notifications exist while PENDING
    pending_notifs = db.query(Notification).filter(
        Notification.type == NotificationType.COMPANY_NEW_JOB,
        Notification.target_id == job.id,
    ).all()
    assert len(pending_notifs) == 0

    try:
        # Admin approves the job
        admin_service = AdminJobService(db)
        approved_job_resp = admin_service.approve_job(job.id, admin_user)
        assert approved_job_resp.status == JobStatus.APPROVED

        # Check candidate 1 notifications
        c1_notifs = db.query(Notification).filter(
            Notification.user_id == candidate_1.id,
            Notification.type == NotificationType.COMPANY_NEW_JOB,
            Notification.target_id == job.id,
        ).all()
        assert len(c1_notifs) == 1
        assert c1_notifs[0].title == "Alpha Corp vừa có việc làm mới"
        assert c1_notifs[0].message == "Alpha Corp đang tuyển Fullstack Developer. Xem thông tin và ứng tuyển ngay."
        assert c1_notifs[0].target_type == NotificationTargetType.JOB
        assert c1_notifs[0].target_id == job.id

        # Check candidate 2 notifications
        c2_notifs = db.query(Notification).filter(
            Notification.user_id == candidate_2.id,
            Notification.type == NotificationType.COMPANY_NEW_JOB,
            Notification.target_id == job.id,
        ).all()
        assert len(c2_notifs) == 1

        # Check candidate following another company receives NOTHING
        c_other_notifs = db.query(Notification).filter(
            Notification.user_id == candidate_other.id,
            Notification.type == NotificationType.COMPANY_NEW_JOB,
            Notification.target_id == job.id,
        ).all()
        assert len(c_other_notifs) == 0

        # Check candidate who unfollowed receives NOTHING
        c_unfollowed_notifs = db.query(Notification).filter(
            Notification.user_id == candidate_unfollowed.id,
            Notification.type == NotificationType.COMPANY_NEW_JOB,
            Notification.target_id == job.id,
        ).all()
        assert len(c_unfollowed_notifs) == 0

        # Check Recruiter A does NOT receive COMPANY_NEW_JOB, but receives JOB_APPROVED
        recruiter_new_job_notifs = db.query(Notification).filter(
            Notification.user_id == recruiter_a.id,
            Notification.type == NotificationType.COMPANY_NEW_JOB,
        ).all()
        assert len(recruiter_new_job_notifs) == 0

        recruiter_approved_notifs = db.query(Notification).filter(
            Notification.user_id == recruiter_a.id,
            Notification.type == NotificationType.JOB_APPROVED,
            Notification.target_id == job.id,
        ).all()
        assert len(recruiter_approved_notifs) == 1

    finally:
        db.close()


def test_rejected_and_closed_do_not_send_notification():
    db = SessionLocal()
    admin_user = _create_user(db, UserRole.ADMIN, "admin2")
    recruiter, profile = _create_recruiter_with_profile(db, "Gamma Corp")
    candidate = _create_user(db, UserRole.CANDIDATE, "cand_gamma")

    follow_repo = CompanyFollowRepository(db)
    follow_repo.create(CandidateCompanyFollow(candidate_id=candidate.id, recruiter_profile_id=profile.id))

    # Job 1 rejected
    job_rejected = _create_job(db, recruiter.id, "Rejected Job", "Gamma Corp", JobStatus.PENDING)
    admin_service = AdminJobService(db)
    admin_service.reject_job(job_rejected.id, admin_user)

    notifs_rejected = db.query(Notification).filter(
        Notification.user_id == candidate.id,
        Notification.type == NotificationType.COMPANY_NEW_JOB,
        Notification.target_id == job_rejected.id,
    ).all()
    assert len(notifs_rejected) == 0

    # Job 2 closed by recruiter
    job_to_close = _create_job(db, recruiter.id, "Closed Job", "Gamma Corp", JobStatus.PENDING)
    admin_service.approve_job(job_to_close.id, admin_user)
    # Clear the approval notification to test closing
    db.query(Notification).filter(Notification.target_id == job_to_close.id).delete()
    db.commit()

    recruiter_service = RecruiterJobService(db)
    recruiter_service.close_job(recruiter, job_to_close.id)

    notifs_closed = db.query(Notification).filter(
        Notification.user_id == candidate.id,
        Notification.type == NotificationType.COMPANY_NEW_JOB,
        Notification.target_id == job_to_close.id,
    ).all()
    assert len(notifs_closed) == 0
    db.close()


def test_approved_to_approved_does_not_send_again():
    db = SessionLocal()
    admin_user = _create_user(db, UserRole.ADMIN, "admin3")
    recruiter, profile = _create_recruiter_with_profile(db, "Delta Corp")
    candidate = _create_user(db, UserRole.CANDIDATE, "cand_delta")

    follow_repo = CompanyFollowRepository(db)
    follow_repo.create(CandidateCompanyFollow(candidate_id=candidate.id, recruiter_profile_id=profile.id))

    job = _create_job(db, recruiter.id, "Original Delta Job", "Delta Corp", JobStatus.PENDING)
    admin_service = AdminJobService(db)

    # 1. First approval -> Sends notification
    admin_service.approve_job(job.id, admin_user)
    first_notifs = db.query(Notification).filter(
        Notification.user_id == candidate.id,
        Notification.type == NotificationType.COMPANY_NEW_JOB,
        Notification.target_id == job.id,
    ).all()
    assert len(first_notifs) == 1

    # 2. Calling approve on an already approved job fails with 409
    with pytest.raises(Exception):
        admin_service.approve_job(job.id, admin_user)

    # 3. Recruiter edits job -> status reverts to PENDING
    recruiter_service = RecruiterJobService(db)
    recruiter_service.update_job(
        recruiter,
        job.id,
        JobUpdateRequest(title="Updated Delta Job Title"),
    )
    db.refresh(job)
    assert job.status == JobStatus.PENDING

    # 4. Admin approves the edited job again -> Must NOT send COMPANY_NEW_JOB again!
    admin_service.approve_job(job.id, admin_user)
    second_notifs = db.query(Notification).filter(
        Notification.user_id == candidate.id,
        Notification.type == NotificationType.COMPANY_NEW_JOB,
        Notification.target_id == job.id,
    ).all()
    # Still exactly 1 from the first approval, no new notification added!
    assert len(second_notifs) == 1
    db.close()


def test_legacy_job_without_recruiter_id_approves_safely():
    db = SessionLocal()
    admin_user = _create_user(db, UserRole.ADMIN, "admin4")
    legacy_job = _create_job(db, None, "Legacy Job", "Unknown Corp", JobStatus.PENDING)

    admin_service = AdminJobService(db)
    resp = admin_service.approve_job(legacy_job.id, admin_user)
    assert resp.status == JobStatus.APPROVED

    notifs = db.query(Notification).filter(
        Notification.type == NotificationType.COMPANY_NEW_JOB,
        Notification.target_id == legacy_job.id,
    ).all()
    assert len(notifs) == 0
    db.close()


def test_company_with_zero_followers_approves_safely():
    db = SessionLocal()
    admin_user = _create_user(db, UserRole.ADMIN, "admin5")
    recruiter, profile = _create_recruiter_with_profile(db, "Zero Follower Corp")
    job = _create_job(db, recruiter.id, "Lonely Job", "Zero Follower Corp", JobStatus.PENDING)

    admin_service = AdminJobService(db)
    resp = admin_service.approve_job(job.id, admin_user)
    assert resp.status == JobStatus.APPROVED

    notifs = db.query(Notification).filter(
        Notification.type == NotificationType.COMPANY_NEW_JOB,
        Notification.target_id == job.id,
    ).all()
    assert len(notifs) == 0

    # Recruiter still gets JOB_APPROVED
    recruiter_notifs = db.query(Notification).filter(
        Notification.user_id == recruiter.id,
        Notification.type == NotificationType.JOB_APPROVED,
        Notification.target_id == job.id,
    ).all()
    assert len(recruiter_notifs) == 1
    db.close()


def test_one_failed_recipient_does_not_drop_other_recipients():
    db = SessionLocal()
    candidate_1 = _create_user(db, UserRole.CANDIDATE, "robust1")
    candidate_2 = _create_user(db, UserRole.CANDIDATE, "robust2")
    job = _create_job(db, None, "Robust Test Job", "Robust Corp", JobStatus.APPROVED)
    fake_user_id = uuid.uuid4()  # Does not exist in users table

    event_service = NotificationEventService(db)
    # Include valid users and invalid non-existent user ID
    recipient_ids = [candidate_1.id, fake_user_id, candidate_2.id]
    created_count = event_service.create_company_new_job_notifications(
        recipient_ids,
        "Robust Corp",
        job.id,
        job.title,
    )
    db.commit()

    assert created_count == 2
    # Verify candidate 1 and candidate 2 both received notification
    assert db.query(Notification).filter(Notification.user_id == candidate_1.id, Notification.target_id == job.id).count() == 1
    assert db.query(Notification).filter(Notification.user_id == candidate_2.id, Notification.target_id == job.id).count() == 1
    db.close()


def test_company_new_job_idempotent_event_replay():
    db = SessionLocal()
    candidate = _create_user(db, UserRole.CANDIDATE, "replay_cand")
    recruiter, profile = _create_recruiter_with_profile(db, "Replay Corp")
    job = _create_job(db, recruiter.id, "Replay Job", "Replay Corp", JobStatus.APPROVED)

    event_service = NotificationEventService(db)
    from app.services.notification_service import NotificationService
    notif_service = NotificationService(db)

    # First event delivery
    first_run_created = event_service.create_company_new_job_notifications(
        [candidate.id],
        "Replay Corp",
        job.id,
        job.title,
    )
    db.commit()
    assert first_run_created == 1
    unread_after_first = notif_service.unread_count(candidate).unread_count
    assert unread_after_first == 1

    # Second event delivery (replay)
    second_run_created = event_service.create_company_new_job_notifications(
        [candidate.id],
        "Replay Corp",
        job.id,
        job.title,
    )
    db.commit()
    assert second_run_created == 0

    # Ensure unread count has NOT increased and total records is exactly 1
    unread_after_second = notif_service.unread_count(candidate).unread_count
    assert unread_after_second == 1

    total_records = db.query(Notification).filter(
        Notification.user_id == candidate.id,
        Notification.type == NotificationType.COMPANY_NEW_JOB,
        Notification.target_id == job.id,
    ).count()
    assert total_records == 1
    db.close()


def test_batch_streaming_across_multiple_batches():
    db = SessionLocal()
    admin_user = _create_user(db, UserRole.ADMIN, "batch_admin")
    recruiter, profile = _create_recruiter_with_profile(db, "Batch Corp")
    job = _create_job(db, recruiter.id, "Batch Engineer", "Batch Corp", JobStatus.PENDING)

    # Create 5 followers
    candidate_ids = []
    for i in range(5):
        cand = _create_user(db, UserRole.CANDIDATE, f"batch_cand_{i}")
        candidate_ids.append(cand.id)
        follow = CandidateCompanyFollow(
            candidate_id=cand.id,
            recruiter_profile_id=profile.id,
        )
        db.add(follow)
    db.commit()

    admin_service = AdminJobService(db)
    # Stream in small batch_size = 2 (will produce 3 batches: 2, 2, 1)
    admin_service._notify_company_followers_new_job(job, batch_size=2)
    db.commit()

    # All 5 candidates must have received the notification
    created_notifs = db.query(Notification).filter(
        Notification.type == NotificationType.COMPANY_NEW_JOB,
        Notification.target_id == job.id,
    ).all()
    assert len(created_notifs) == 5
    notified_user_ids = {n.user_id for n in created_notifs}
    assert notified_user_ids == set(candidate_ids)
    db.close()


def test_deactivated_candidate_is_skipped():
    db = SessionLocal()
    recruiter, profile = _create_recruiter_with_profile(db, "Deact Corp")
    job = _create_job(db, recruiter.id, "Deact Job", "Deact Corp", JobStatus.APPROVED)

    active_cand = _create_user(db, UserRole.CANDIDATE, "active_user")
    inactive_cand = _create_user(db, UserRole.CANDIDATE, "inactive_user")
    inactive_cand.is_active = False
    db.commit()

    # Both follow
    db.add(CandidateCompanyFollow(candidate_id=active_cand.id, recruiter_profile_id=profile.id))
    db.add(CandidateCompanyFollow(candidate_id=inactive_cand.id, recruiter_profile_id=profile.id))
    db.commit()

    follow_repo = CompanyFollowRepository(db)
    streamed_ids = []
    for batch in follow_repo.stream_candidate_follower_ids(profile.id, batch_size=10):
        streamed_ids.extend(batch)

    # Inactive candidate is not streamed
    assert active_cand.id in streamed_ids
    assert inactive_cand.id not in streamed_ids

    # Bulk insert directly also refuses inactive candidates
    event_service = NotificationEventService(db)
    created = event_service.create_company_new_job_notifications(
        [active_cand.id, inactive_cand.id],
        "Deact Corp",
        job.id,
        job.title,
    )
    db.commit()
    assert created == 1

    assert db.query(Notification).filter(Notification.user_id == active_cand.id, Notification.target_id == job.id).count() == 1
    assert db.query(Notification).filter(Notification.user_id == inactive_cand.id, Notification.target_id == job.id).count() == 0
    db.close()


def test_partial_unique_constraint_enforces_idempotency_without_blocking_other_types():
    from sqlalchemy.exc import IntegrityError
    db = SessionLocal()
    candidate = _create_user(db, UserRole.CANDIDATE, "uniq_cand")
    job_id = uuid.uuid4()

    # First COMPANY_NEW_JOB notification
    n1 = Notification(
        user_id=candidate.id,
        type=NotificationType.COMPANY_NEW_JOB,
        title="Title 1",
        message="Msg 1",
        target_type=NotificationTargetType.JOB,
        target_id=job_id,
    )
    db.add(n1)
    db.commit()

    # Attempting to add an exact duplicate COMPANY_NEW_JOB notification directly raises IntegrityError
    n2 = Notification(
        user_id=candidate.id,
        type=NotificationType.COMPANY_NEW_JOB,
        title="Title 2",
        message="Msg 2",
        target_type=NotificationTargetType.JOB,
        target_id=job_id,
    )
    db.add(n2)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()

    # But adding another notification type for the same user and target DOES NOT conflict!
    app_id = job_id  # same UUID target
    n_app_status_1 = Notification(
        user_id=candidate.id,
        type=NotificationType.APPLICATION_STATUS_CHANGED,
        title="Status 1",
        message="Msg Status 1",
        target_type=NotificationTargetType.JOB,
        target_id=app_id,
    )
    n_app_status_2 = Notification(
        user_id=candidate.id,
        type=NotificationType.APPLICATION_STATUS_CHANGED,
        title="Status 2",
        message="Msg Status 2",
        target_type=NotificationTargetType.JOB,
        target_id=app_id,
    )
    db.add(n_app_status_1)
    db.commit()
    db.add(n_app_status_2)
    db.commit()  # Must not raise IntegrityError!

    assert db.query(Notification).filter(
        Notification.user_id == candidate.id,
        Notification.type == NotificationType.APPLICATION_STATUS_CHANGED,
    ).count() == 2
    db.close()


def test_no_n_plus_one_queries_during_batch_notifications():
    from sqlalchemy import event
    db = SessionLocal()
    recruiter, profile = _create_recruiter_with_profile(db, "NPlusOne Corp")
    job = _create_job(db, recruiter.id, "Scale Job", "NPlusOne Corp", JobStatus.APPROVED)

    # 10 candidates
    candidates = [_create_user(db, UserRole.CANDIDATE, f"scale_cand_{i}") for i in range(10)]
    candidate_ids = [c.id for c in candidates]

    query_count = 0
    def count_queries(conn, cursor, statement, parameters, context, executemany):
        nonlocal query_count
        query_count += 1

    engine = db.get_bind()
    event.listen(engine, "before_cursor_execute", count_queries)

    try:
        event_service = NotificationEventService(db)
        created = event_service.create_company_new_job_notifications(
            candidate_ids,
            "NPlusOne Corp",
            job.id,
            job.title,
        )
        db.commit()
        assert created == 10

        # For 10 users, batch insert must be O(1) queries (1 query for user validation + 1 bulk INSERT stmt = ~2 queries)
        # Definitely << 10 (which would indicate N+1)
        assert query_count <= 3, f"Expected <= 3 queries, but executed {query_count}"
    finally:
        event.remove(engine, "before_cursor_execute", count_queries)
        db.close()


