import hashlib
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.core.config import settings
from app.core.security import decode_access_token, verify_password
from app.main import app
from app.models.auth_token import EmailVerificationToken, PasswordResetToken
from app.models.notification import Notification, NotificationType
from app.models.user import User
from app.services.email_service import EmailService


client = TestClient(app)
BASE = "/api/v1/auth"
PREFIX = "auth_email_"


@pytest.fixture(autouse=True)
def clean_security_users():
    with SessionLocal() as db:
        notification_ids_before = set(db.query(Notification.id).all())
    yield
    with SessionLocal() as db:
        users = db.query(User).filter(User.email.like(f"{PREFIX}%")).all()
        for user in users:
            db.delete(user)
        new_registration_notification_ids = [
            notification.id
            for notification in db.query(Notification).filter(
                Notification.type.in_([
                    NotificationType.CANDIDATE_REGISTERED,
                    NotificationType.RECRUITER_REGISTERED,
                ])
            ).all()
            if (notification.id,) not in notification_ids_before
        ]
        if new_registration_notification_ids:
            db.query(Notification).filter(
                Notification.id.in_(new_registration_notification_ids)
            ).delete(synchronize_session=False)
        db.commit()


@pytest.fixture
def email_spy(monkeypatch):
    sent = {"verification": [], "reset": []}

    def verification(_self, email, token):
        sent["verification"].append((email, token))
        return True

    def reset(_self, email, token):
        sent["reset"].append((email, token))
        return True

    monkeypatch.setattr(EmailService, "send_verification_email", verification)
    monkeypatch.setattr(EmailService, "send_password_reset_email", reset)
    return sent


def register(email_spy, role="CANDIDATE", password="password123"):
    email = f"{PREFIX}{uuid.uuid4().hex}@example.com"
    response = client.post(f"{BASE}/register", json={
        "email": email,
        "password": password,
        "full_name": "Email Security Test",
        "role": role,
    })
    return email, response


def verify_latest(email_spy):
    raw = email_spy["verification"][-1][1]
    response = client.post(f"{BASE}/verify-email", json={"token": raw})
    assert response.status_code == 200, response.text
    return raw


def login(email, password="password123"):
    return client.post(f"{BASE}/login", json={"email": email, "password": password})


def test_candidate_and_recruiter_register_unverified_with_hashed_token(email_spy):
    for role in ("CANDIDATE", "RECRUITER"):
        email, response = register(email_spy, role=role)
        assert response.status_code == 201, response.text
        assert response.json()["user"]["email_verified"] is False
        assert response.json()["user"]["email_verified_at"] is None
        assert email_spy["verification"][-1][0] == email
        raw = email_spy["verification"][-1][1]
        with SessionLocal() as db:
            user = db.query(User).filter(User.email == email).one()
            token = db.query(EmailVerificationToken).filter_by(user_id=user.id).one()
            assert token.token_hash == hashlib.sha256(raw.encode()).hexdigest()
            assert token.token_hash != raw
            assert user.auth_version == 0


def test_login_is_blocked_until_email_is_verified(email_spy):
    email, response = register(email_spy)
    assert response.status_code == 201
    blocked = login(email)
    assert blocked.status_code == 403
    assert blocked.json()["detail"]["code"] == "EMAIL_NOT_VERIFIED"
    assert "access_token" not in blocked.json()
    verify_latest(email_spy)
    authenticated = login(email)
    assert authenticated.status_code == 200, authenticated.text
    assert decode_access_token(authenticated.json()["access_token"])["auth_version"] == 0


def test_verification_token_is_single_use_and_sets_timestamp(email_spy):
    email, _ = register(email_spy)
    raw = verify_latest(email_spy)
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == email).one()
        assert user.email_verified is True
        assert user.email_verified_at is not None
        token = db.query(EmailVerificationToken).filter_by(user_id=user.id).one()
        assert token.used_at is not None
    reused = client.post(f"{BASE}/verify-email", json={"token": raw})
    assert reused.status_code == 409
    assert reused.json()["detail"]["code"] == "VERIFICATION_TOKEN_USED"


def test_invalid_and_expired_verification_tokens_use_stable_codes(email_spy):
    invalid = client.post(f"{BASE}/verify-email", json={"token": "not-a-token"})
    assert invalid.status_code == 400
    assert invalid.json()["detail"]["code"] == "VERIFICATION_TOKEN_INVALID"

    email, _ = register(email_spy)
    raw = email_spy["verification"][-1][1]
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == email).one()
        token = db.query(EmailVerificationToken).filter_by(user_id=user.id).one()
        token.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
    expired = client.post(f"{BASE}/verify-email", json={"token": raw})
    assert expired.status_code == 410
    assert expired.json()["detail"]["code"] == "VERIFICATION_TOKEN_EXPIRED"


def test_resend_is_private_replaces_token_and_enforces_cooldown(email_spy):
    unknown = client.post(f"{BASE}/resend-verification", json={"email": f"{PREFIX}missing@example.com"})
    email, _ = register(email_spy)
    public_shape = unknown.json()

    immediate = client.post(f"{BASE}/resend-verification", json={"email": email})
    assert immediate.status_code == unknown.status_code == 202
    assert immediate.json() == public_shape
    assert len(email_spy["verification"]) == 1

    with SessionLocal() as db:
        user = db.query(User).filter(User.email == email).one()
        first = db.query(EmailVerificationToken).filter_by(user_id=user.id).one()
        first.created_at = datetime.now(timezone.utc) - timedelta(minutes=2)
        db.commit()

    allowed = client.post(f"{BASE}/resend-verification", json={"email": email})
    assert allowed.status_code == 202
    assert allowed.json() == public_shape
    assert len(email_spy["verification"]) == 2
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == email).one()
        tokens = db.query(EmailVerificationToken).filter_by(user_id=user.id).order_by(EmailVerificationToken.created_at).all()
        assert len(tokens) == 2
        assert tokens[0].used_at is not None
        assert tokens[1].used_at is None
    second = client.post(f"{BASE}/resend-verification", json={"email": email})
    assert second.status_code == 202
    assert second.json() == public_shape
    assert len(email_spy["verification"]) == 2

    verify_latest(email_spy)
    verified = client.post(f"{BASE}/resend-verification", json={"email": email})
    assert verified.status_code == 202
    assert verified.json() == public_shape
    assert len(email_spy["verification"]) == 2


def test_forgot_password_is_private_and_reset_invalidates_jwt(email_spy):
    email, _ = register(email_spy)
    verify_latest(email_spy)
    signed_in = login(email)
    old_jwt = signed_in.json()["access_token"]

    unknown = client.post(f"{BASE}/forgot-password", json={"email": f"{PREFIX}missing@example.com"})
    known = client.post(f"{BASE}/forgot-password", json={"email": email})
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()
    assert email_spy["reset"][-1][0] == email
    raw = email_spy["reset"][-1][1]

    reset = client.post(f"{BASE}/reset-password", json={"token": raw, "new_password": "newpassword123"})
    assert reset.status_code == 200, reset.text
    assert login(email).status_code == 401
    new_login = login(email, "newpassword123")
    assert new_login.status_code == 200
    assert client.get(
        f"{BASE}/me",
        headers={"Authorization": f"Bearer {new_login.json()['access_token']}"},
    ).status_code == 200
    stale = client.get(f"{BASE}/me", headers={"Authorization": f"Bearer {old_jwt}"})
    assert stale.status_code == 401
    assert stale.json()["detail"]["code"] == "AUTH_SESSION_INVALIDATED"
    reused = client.post(f"{BASE}/reset-password", json={"token": raw, "new_password": "anotherpass123"})
    assert reused.status_code == 409
    assert reused.json()["detail"]["code"] == "RESET_TOKEN_USED"


def test_reset_rejects_invalid_expired_and_same_password(email_spy):
    invalid = client.post(f"{BASE}/reset-password", json={"token": "invalid", "new_password": "newpassword123"})
    assert invalid.json()["detail"]["code"] == "RESET_TOKEN_INVALID"
    email, _ = register(email_spy)
    client.post(f"{BASE}/forgot-password", json={"email": email})
    raw = email_spy["reset"][-1][1]
    same = client.post(f"{BASE}/reset-password", json={"token": raw, "new_password": "password123"})
    assert same.status_code == 409
    assert same.json()["detail"]["code"] == "PASSWORD_SAME_AS_CURRENT"
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == email).one()
        token = db.query(PasswordResetToken).filter_by(user_id=user.id).one()
        token.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
    expired = client.post(f"{BASE}/reset-password", json={"token": raw, "new_password": "newpassword123"})
    assert expired.status_code == 410
    assert expired.json()["detail"]["code"] == "RESET_TOKEN_EXPIRED"


def test_change_password_requires_current_password_and_invalidates_session(email_spy):
    email, _ = register(email_spy)
    verify_latest(email_spy)
    signed_in = login(email)
    jwt = signed_in.json()["access_token"]
    headers = {"Authorization": f"Bearer {jwt}"}

    wrong = client.post("/api/v1/account/change-password", headers=headers, json={
        "current_password": "wrongpassword",
        "new_password": "newpassword123",
    })
    assert wrong.json()["detail"]["code"] == "CURRENT_PASSWORD_INCORRECT"
    same = client.post("/api/v1/account/change-password", headers=headers, json={
        "current_password": "password123",
        "new_password": "password123",
    })
    assert same.json()["detail"]["code"] == "PASSWORD_SAME_AS_CURRENT"
    changed = client.post("/api/v1/account/change-password", headers=headers, json={
        "current_password": "password123",
        "new_password": "newpassword123",
    })
    assert changed.status_code == 200, changed.text
    stale = client.get(f"{BASE}/me", headers=headers)
    assert stale.status_code == 401
    assert stale.json()["detail"]["code"] == "AUTH_SESSION_INVALIDATED"
    assert login(email).status_code == 401
    new_login = login(email, "newpassword123")
    assert new_login.status_code == 200
    assert client.get(
        f"{BASE}/me",
        headers={"Authorization": f"Bearer {new_login.json()['access_token']}"},
    ).status_code == 200


@pytest.mark.parametrize("password", ["        ", "é" * 37])
def test_password_policy_rejects_blank_or_more_than_72_utf8_bytes(email_spy, password):
    _, response = register(email_spy, password=password)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "PASSWORD_POLICY_VIOLATION"


def test_password_policy_accepts_exactly_eight_ascii_characters(email_spy):
    _, response = register(email_spy, password="12345678")
    assert response.status_code == 201, response.text


def test_email_service_builds_localhost_links_without_contacting_smtp(monkeypatch):
    captured = []

    def capture(_self, **message):
        captured.append(message)
        return True

    monkeypatch.setattr(EmailService, "send_email", capture)
    service = EmailService()
    verification_token = "verification-raw-token"
    reset_token = "reset-raw-token"
    assert service.send_verification_email("candidate@example.com", verification_token)
    assert service.send_password_reset_email("candidate@example.com", reset_token)
    assert captured[0]["to_email"] == captured[1]["to_email"] == "candidate@example.com"
    assert f"{settings.FRONTEND_BASE_URL.rstrip('/')}/verify-email?token={verification_token}" in captured[0]["text"]
    assert f"{settings.FRONTEND_BASE_URL.rstrip('/')}/reset-password?token={reset_token}" in captured[1]["text"]


def test_email_delivery_failure_does_not_rollback_registration(monkeypatch):
    def fail(*_args, **_kwargs):
        raise RuntimeError("simulated provider outage")

    monkeypatch.setattr(EmailService, "send_verification_email", fail)
    email = f"{PREFIX}{uuid.uuid4().hex}@example.com"
    response = client.post(f"{BASE}/register", json={
        "email": email,
        "password": "password123",
        "full_name": "Provider Failure",
        "role": "CANDIDATE",
    })
    assert response.status_code == 201
    with SessionLocal() as db:
        user = db.query(User).filter(User.email == email).one()
        assert db.query(EmailVerificationToken).filter_by(user_id=user.id).count() == 1
