import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import delete, or_, select

from app.main import app
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import decode_access_token, hash_password
from app.models.auth_token import GoogleFlowToken, PasswordResetToken
from app.models.notification import Notification, NotificationTargetType, NotificationType
from app.models.subscription import RecruiterSubscription, SubscriptionPlan, SubscriptionSource, SubscriptionStatus
from app.models.user import User, UserRole
from app.models.user_identity import IdentityProvider, UserIdentity
from app.services import google_verifier as google_verifier_module
from app.services.google_verifier import GoogleCredentialVerifier, VerifiedGoogleIdentity

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_google_test_rows():
    yield
    with SessionLocal() as db:
        user_ids = list(db.scalars(select(User.id).where(or_(
            User.email.like("google-%@example.com"),
            User.email.like("local-%@example.com"),
            User.email.like("victim-%@example.com"),
            User.email.like("set-password-%@example.com"),
        ))))
        if user_ids:
            db.execute(delete(RecruiterSubscription).where(RecruiterSubscription.recruiter_id.in_(user_ids)))
        db.execute(delete(User).where(or_(
            User.email.like("google-%@example.com"),
            User.email.like("local-%@example.com"),
            User.email.like("victim-%@example.com"),
            User.email.like("set-password-%@example.com"),
        )))
        db.execute(delete(GoogleFlowToken))
        db.commit()


def google_claim(monkeypatch, email: str, subject: str | None = None, name: str = "Google User"):
    claim = VerifiedGoogleIdentity(subject or f"sub-{uuid.uuid4()}", email.lower(), name)
    monkeypatch.setattr(GoogleCredentialVerifier, "verify", lambda self, credential: claim)
    return claim


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_new_google_candidate_is_passwordless_and_onboarding_is_one_time(monkeypatch):
    email = f"google-{uuid.uuid4()}@example.com"
    claim = google_claim(monkeypatch, email, name="Suggested Name")
    started = client.post("/api/v1/auth/google", json={"credential": "mock"})
    assert started.status_code == 200
    assert started.json()["status"] == "ROLE_SELECTION_REQUIRED"
    assert started.json()["profile"]["suggested_full_name"] == "Suggested Name"

    payload = {"onboarding_token": started.json()["onboarding_token"], "role": "CANDIDATE", "full_name": "Final Name"}
    completed = client.post("/api/v1/auth/google/complete-registration", json=payload)
    assert completed.status_code == 200
    assert completed.json()["user"]["has_local_password"] is False
    assert decode_access_token(completed.json()["access_token"])["auth_version"] == 0

    replay = client.post("/api/v1/auth/google/complete-registration", json=payload)
    assert replay.status_code == 409
    assert replay.json()["detail"]["code"] == "GOOGLE_ONBOARDING_TOKEN_USED"
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user.password_hash is None
        assert user.email_verified is True
        assert db.scalar(select(UserIdentity).where(UserIdentity.provider_subject == claim.subject)).user_id == user.id


def test_new_google_registration_notifies_admin_with_user_target(monkeypatch):
    admin_email = f"local-{uuid.uuid4()}@example.com"
    email = f"google-{uuid.uuid4()}@example.com"
    with SessionLocal() as db:
        admin = User(email=admin_email, password_hash=hash_password("password123"), full_name="Admin", role=UserRole.ADMIN, email_verified=True)
        db.add(admin); db.commit(); admin_id = admin.id

    google_claim(monkeypatch, email)
    started = client.post("/api/v1/auth/google", json={"credential": "mock"}).json()
    completed = client.post(
        "/api/v1/auth/google/complete-registration",
        json={"onboarding_token": started["onboarding_token"], "role": "CANDIDATE", "full_name": "Google Candidate"},
    )
    assert completed.status_code == 200
    registered_id = uuid.UUID(completed.json()["user"]["id"])
    with SessionLocal() as db:
        row = db.scalar(select(Notification).where(
            Notification.user_id == admin_id,
            Notification.type == NotificationType.CANDIDATE_REGISTERED,
        ))
        assert row is not None
        assert row.target_type == NotificationTargetType.USER.value
        assert row.target_id == registered_id


def test_verified_local_google_login_auto_links_and_preserves_role(monkeypatch):
    email = f"local-{uuid.uuid4()}@example.com"
    with SessionLocal() as db:
        user = User(email=email, password_hash=hash_password("password123"), full_name="Local", role=UserRole.RECRUITER, email_verified=True)
        db.add(user); db.commit(); user_id = user.id
    claim = google_claim(monkeypatch, email)
    response = client.post("/api/v1/auth/google", json={"credential": "mock"})
    assert response.status_code == 200
    assert response.json()["status"] == "AUTHENTICATED"
    assert response.json()["user"]["id"] == str(user_id)
    assert response.json()["user"]["role"] == "RECRUITER"
    with SessionLocal() as db:
        assert db.scalar(select(UserIdentity).where(UserIdentity.provider_subject == claim.subject)).user_id == user_id


def test_unverified_local_account_is_verified_and_auto_linked(monkeypatch):
    email = f"victim-{uuid.uuid4()}@example.com"
    admin_email = f"local-{uuid.uuid4()}@example.com"
    with SessionLocal() as db:
        admin = User(email=admin_email, password_hash=hash_password("password123"), full_name="Admin", role=UserRole.ADMIN, email_verified=True)
        user = User(email=email, password_hash=hash_password("attacker-password"), full_name="Pending", role=UserRole.CANDIDATE, email_verified=False)
        db.add_all([admin, user]); db.commit(); user_id = user.id; admin_id = admin.id
    claim = google_claim(monkeypatch, email)
    response = client.post("/api/v1/auth/google", json={"credential": "mock"})
    assert response.status_code == 200
    assert response.json()["status"] == "AUTHENTICATED"
    assert response.json()["user"]["email_verified"] is True
    with SessionLocal() as db:
        user = db.get(User, user_id)
        assert user.email_verified is True
        assert user.email_verified_at is not None
        assert db.scalar(select(UserIdentity).where(UserIdentity.provider_subject == claim.subject)).user_id == user_id
        notification = db.scalar(select(Notification).where(
            Notification.user_id == admin_id,
            Notification.type == NotificationType.CANDIDATE_REGISTERED,
            Notification.target_id == user_id,
        ))
        assert notification is not None


def test_google_only_set_password_invalidates_old_session(monkeypatch):
    email = f"set-password-{uuid.uuid4()}@example.com"
    google_claim(monkeypatch, email)
    started = client.post("/api/v1/auth/google", json={"credential": "mock"}).json()
    completed = client.post("/api/v1/auth/google/complete-registration", json={"onboarding_token": started["onboarding_token"], "role": "RECRUITER", "full_name": "Recruiter"}).json()
    old_token = completed["access_token"]
    assert client.post("/api/v1/account/set-password", json={"new_password": "new-password123"}, headers=auth_header(old_token)).status_code == 200
    assert client.get("/api/v1/auth/me", headers=auth_header(old_token)).status_code == 401
    local = client.post("/api/v1/auth/login", json={"email": email, "password": "new-password123"})
    assert local.status_code == 200
    already_set = client.post(
        "/api/v1/account/set-password",
        json={"new_password": "another-password123"},
        headers=auth_header(local.json()["access_token"]),
    )
    assert already_set.status_code == 409
    assert already_set.json()["detail"]["code"] == "LOCAL_PASSWORD_ALREADY_SET"
    google = client.post("/api/v1/auth/google", json={"credential": "mock"})
    assert google.status_code == 200 and google.json()["status"] == "AUTHENTICATED"


def test_google_only_password_login_and_forgot_password_are_generic(monkeypatch):
    email = f"google-{uuid.uuid4()}@example.com"
    google_claim(monkeypatch, email)
    started = client.post("/api/v1/auth/google", json={"credential": "mock"}).json()
    completed = client.post(
        "/api/v1/auth/google/complete-registration",
        json={"onboarding_token": started["onboarding_token"], "role": "CANDIDATE", "full_name": "Google Only"},
    )
    assert completed.status_code == 200

    password_login = client.post("/api/v1/auth/login", json={"email": email, "password": "password123"})
    assert password_login.status_code == 401
    assert password_login.json()["detail"]["code"] == "INVALID_CREDENTIALS"
    forgot = client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert forgot.status_code == 202
    with SessionLocal() as db:
        user_id = db.scalar(select(User.id).where(User.email == email))
        assert db.scalar(select(PasswordResetToken).where(PasswordResetToken.user_id == user_id)) is None


def test_existing_google_subject_authenticates_its_linked_account(monkeypatch):
    target_email = f"local-{uuid.uuid4()}@example.com"
    other_email = f"local-{uuid.uuid4()}@example.com"
    subject = f"sub-{uuid.uuid4()}"
    with SessionLocal() as db:
        target = User(email=target_email, password_hash=hash_password("password123"), full_name="Target", role=UserRole.CANDIDATE, email_verified=True)
        other = User(email=other_email, password_hash=hash_password("password123"), full_name="Other", role=UserRole.CANDIDATE, email_verified=True)
        db.add_all([target, other]); db.flush()
        db.add(UserIdentity(user_id=target.id, provider=IdentityProvider.GOOGLE, provider_subject=subject, provider_email=target_email))
        db.commit(); target_id = target.id
    google_claim(monkeypatch, other_email, subject=subject)
    response = client.post("/api/v1/auth/google", json={"credential": "mock"})
    assert response.status_code == 200
    assert response.json()["status"] == "AUTHENTICATED"
    assert response.json()["user"]["id"] == str(target_id)
    with SessionLocal() as db:
        identity = db.scalar(select(UserIdentity).where(UserIdentity.provider_subject == subject))
        assert identity.user_id == target_id
        assert identity.provider_email == other_email


def test_admin_google_auth_is_rejected(monkeypatch):
    email = f"local-{uuid.uuid4()}@example.com"
    with SessionLocal() as db:
        db.add(User(email=email, password_hash=hash_password("password123"), full_name="Admin", role=UserRole.ADMIN, email_verified=True))
        db.commit()
    google_claim(monkeypatch, email)
    response = client.post("/api/v1/auth/google", json={"credential": "mock"})
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "GOOGLE_ADMIN_LINK_NOT_ALLOWED"


def test_missing_google_name_requires_valid_final_full_name(monkeypatch):
    email = f"google-{uuid.uuid4()}@example.com"
    google_claim(monkeypatch, email, name="")
    started = client.post("/api/v1/auth/google", json={"credential": "mock"})
    assert started.status_code == 200
    assert started.json()["profile"]["suggested_full_name"] == ""
    invalid = client.post(
        "/api/v1/auth/google/complete-registration",
        json={"onboarding_token": started.json()["onboarding_token"], "role": "RECRUITER", "full_name": "   "},
    )
    assert invalid.status_code == 422


def test_local_registration_enforces_normalized_email_uniqueness():
    suffix = uuid.uuid4().hex
    mixed_case = f"LOCAL-{suffix}@Example.com"
    normalized = mixed_case.lower()
    first = client.post("/api/v1/auth/register", json={
        "email": mixed_case, "password": "password123", "full_name": "First", "role": "CANDIDATE",
    })
    assert first.status_code == 201
    assert first.json()["user"]["email"] == normalized
    duplicate = client.post("/api/v1/auth/register", json={
        "email": normalized, "password": "password123", "full_name": "Second", "role": "CANDIDATE",
    })
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["code"] == "EMAIL_ALREADY_REGISTERED"


def test_google_verifier_uses_configured_audience_and_requires_verified_email(monkeypatch):
    captured = {}
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "gjob-web-client")

    def valid_claims(credential, request, audience, clock_skew_in_seconds):
        captured.update(
            credential=credential,
            audience=audience,
            clock_skew_in_seconds=clock_skew_in_seconds,
        )
        return {"sub": "google-sub", "email": "User@Example.com", "email_verified": True, "name": " User Name "}

    monkeypatch.setattr(google_verifier_module.id_token, "verify_oauth2_token", valid_claims)
    identity = GoogleCredentialVerifier().verify("signed-google-id-token")
    assert captured == {
        "credential": "signed-google-id-token",
        "audience": "gjob-web-client",
        "clock_skew_in_seconds": 10,
    }
    assert identity == VerifiedGoogleIdentity("google-sub", "user@example.com", "User Name")

    monkeypatch.setattr(
        google_verifier_module.id_token,
        "verify_oauth2_token",
        lambda credential, request, audience, clock_skew_in_seconds: {
            "sub": "google-sub",
            "email": "user@example.com",
            "email_verified": False,
        },
    )
    with pytest.raises(HTTPException) as exc:
        GoogleCredentialVerifier().verify("unverified")
    assert exc.value.detail["code"] == "GOOGLE_EMAIL_NOT_VERIFIED"


def test_google_link_preserves_paid_subscription(monkeypatch):
    email = f"local-{uuid.uuid4()}@example.com"
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == "PRO_MONTHLY"))
        assert plan is not None
        user = User(email=email, password_hash=hash_password("password123"), full_name="Paid Recruiter", role=UserRole.RECRUITER, email_verified=True)
        db.add(user); db.flush()
        subscription = RecruiterSubscription(
            recruiter_id=user.id,
            plan_id=plan.id,
            status=SubscriptionStatus.ACTIVE,
            starts_at=now,
            expires_at=now + timedelta(days=30),
            source=SubscriptionSource.ADMIN,
        )
        db.add(subscription); db.commit()
        subscription_id, expires_at = subscription.id, subscription.expires_at
    google_claim(monkeypatch, email)
    response = client.post("/api/v1/auth/google", json={"credential": "mock"})
    assert response.status_code == 200
    assert response.json()["status"] == "AUTHENTICATED"
    with SessionLocal() as db:
        preserved = db.get(RecruiterSubscription, subscription_id)
        assert preserved is not None
        assert preserved.status == SubscriptionStatus.ACTIVE
        assert preserved.expires_at == expires_at


def test_user_has_google_linked_reflects_identity_state(monkeypatch):
    email = f"local-{uuid.uuid4()}@example.com"
    with SessionLocal() as db:
        db.add(
            User(
                email=email,
                password_hash=hash_password("password123"),
                full_name="Link State User",
                role=UserRole.RECRUITER,
                email_verified=True,
            )
        )
        db.commit()

    login = client.post("/api/v1/auth/login", json={"email": email, "password": "password123"})
    assert login.status_code == 200
    assert login.json()["user"]["has_google_linked"] is False
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me_before = client.get("/api/v1/auth/me", headers=headers)
    assert me_before.status_code == 200
    assert me_before.json()["has_google_linked"] is False

    profile_before = client.get("/api/v1/users/me", headers=headers)
    assert profile_before.status_code == 200
    assert profile_before.json()["has_google_linked"] is False

    google_claim(monkeypatch, email)
    google_res = client.post("/api/v1/auth/google", json={"credential": "mock"})
    assert google_res.status_code == 200
    assert google_res.json()["status"] == "AUTHENTICATED"
    assert google_res.json()["user"]["has_google_linked"] is True

    me_after = client.get("/api/v1/auth/me", headers=headers)
    assert me_after.status_code == 200
    assert me_after.json()["has_google_linked"] is True

    profile_after = client.get("/api/v1/users/me", headers=headers)
    assert profile_after.status_code == 200
    assert profile_after.json()["has_google_linked"] is True
