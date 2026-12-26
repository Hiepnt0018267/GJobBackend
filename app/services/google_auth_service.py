import hashlib
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import status
from jose import ExpiredSignatureError, JWTError, jwt
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.auth_errors import raise_auth_error
from app.core.config import settings
from app.core.email import normalize_email
from app.core.security import create_access_token, verify_password
from app.models.auth_token import GoogleFlowToken
from app.models.notification import NotificationType
from app.models.user import User, UserRole
from app.models.user_identity import IdentityProvider, UserIdentity
from app.repositories.auth_token_repository import AuthTokenRepository
from app.schemas.auth import (
    GoogleAuthenticatedResponse, GoogleRoleSelectionProfile,
    GoogleRoleSelectionResponse, UserPublic,
)
from app.services.google_verifier import GoogleCredentialVerifier
from app.services.notification_event_service import NotificationEventService


class GoogleAuthService:
    def __init__(self, db: Session, verifier: GoogleCredentialVerifier | None = None) -> None:
        self.db = db
        self.verifier = verifier or GoogleCredentialVerifier()
        self.tokens = AuthTokenRepository(db)
        self.notification_events = NotificationEventService(db)

    def authenticate(self, credential: str):
        claim = self.verifier.verify(credential)
        identity = self.db.scalar(select(UserIdentity).where(
            UserIdentity.provider == IdentityProvider.GOOGLE,
            UserIdentity.provider_subject == claim.subject,
        ))
        if identity:
            user = self.db.get(User, identity.user_id)
            self._assert_login_allowed(user)
            if identity.provider_email != claim.email:
                identity.provider_email = claim.email
                self.db.commit()
            return self._authenticated(user)

        user = self.db.scalar(
            select(User)
            .where(User.email == normalize_email(claim.email))
            .with_for_update()
        )
        if user:
            if user.role is UserRole.ADMIN:
                raise_auth_error(403, "GOOGLE_ADMIN_LINK_NOT_ALLOWED", "Google linking is not available for administrators.")
            if not user.is_active:
                raise_auth_error(403, "ACCOUNT_DEACTIVATED", "This account has been deactivated.")
            return self._link_verified_google_identity(user, claim.subject, claim.email)

        token = self._issue_flow("google_onboarding", claim.subject, claim.email, suggested_full_name=claim.suggested_full_name)
        return GoogleRoleSelectionResponse(
            onboarding_token=token,
            expires_in=self._ttl_seconds(),
            profile=GoogleRoleSelectionProfile(email=claim.email, suggested_full_name=claim.suggested_full_name),
        )

    def _link_verified_google_identity(
        self,
        user: User,
        provider_subject: str,
        provider_email: str,
    ) -> GoogleAuthenticatedResponse:
        now = self._now()
        newly_verified = not user.email_verified
        if newly_verified:
            user.email_verified = True
            user.email_verified_at = now
            self.tokens.invalidate_verifications(user.id, now)

        self.db.add(UserIdentity(
            user_id=user.id,
            provider=IdentityProvider.GOOGLE,
            provider_subject=provider_subject,
            provider_email=provider_email,
        ))
        try:
            self.db.flush()
            if newly_verified:
                notification_type = (
                    NotificationType.CANDIDATE_REGISTERED
                    if user.role is UserRole.CANDIDATE
                    else NotificationType.RECRUITER_REGISTERED
                )
                self.notification_events.create_registration_admin_notifications(
                    notification_type,
                    user.id,
                )
            self.db.commit()
            self.db.refresh(user)
        except IntegrityError:
            self.db.rollback()
            identity = self.db.scalar(select(UserIdentity).where(
                UserIdentity.provider == IdentityProvider.GOOGLE,
                UserIdentity.provider_subject == provider_subject,
            ))
            if identity is not None and identity.user_id == user.id:
                linked_user = self.db.get(User, user.id)
                self._assert_login_allowed(linked_user)
                return self._authenticated(linked_user)
            raise_auth_error(409, "GOOGLE_LINK_CONFLICT", "Google identity is already linked.")
        return self._authenticated(user)

    def complete_registration(self, raw_token: str, role: UserRole, full_name: str):
        if role is UserRole.ADMIN:
            raise_auth_error(403, "ADMIN_REGISTRATION_FORBIDDEN", "Creating an ADMIN account is not allowed.")
        payload, record = self._read_flow(raw_token, "google_onboarding")
        email = normalize_email(str(payload["email"]))
        if self.db.scalar(select(User.id).where(User.email == email)):
            raise_auth_error(409, "GOOGLE_ONBOARDING_CONFLICT", "An account now exists for this email.")
        user = User(email=email, password_hash=None, full_name=full_name.strip(), role=role,
                    email_verified=True, email_verified_at=self._now(), auth_version=0)
        identity = UserIdentity(user=user, provider=IdentityProvider.GOOGLE,
                                provider_subject=str(payload["sub"]), provider_email=email)
        self.db.add_all([user, identity])
        try:
            self.db.flush()
            notification_type = (
                NotificationType.CANDIDATE_REGISTERED
                if role is UserRole.CANDIDATE
                else NotificationType.RECRUITER_REGISTERED
            )
            NotificationEventService(self.db).create_registration_admin_notifications(notification_type, user.id)
            record.used_at = self._now()
            self.db.commit()
            self.db.refresh(user)
        except IntegrityError:
            self.db.rollback()
            raise_auth_error(409, "GOOGLE_ONBOARDING_CONFLICT", "Google registration was already completed.")
        return self._authenticated(user)

    def link_with_password(self, raw_token: str, current_password: str):
        payload, record = self._read_flow(raw_token, "google_account_link")
        user = self.db.scalar(select(User).where(User.id == uuid.UUID(str(payload["target_user_id"]))).with_for_update())
        self._assert_link_target(user, payload)
        if user.password_hash is None or not verify_password(current_password, user.password_hash):
            raise_auth_error(401, "INVALID_CREDENTIALS", "Incorrect email or password.")
        return self._finish_link(user, payload, record)

    def link_with_session(self, raw_token: str, current_user: User):
        payload, record = self._read_flow(raw_token, "google_account_link")
        if str(current_user.id) != str(payload.get("target_user_id")):
            raise_auth_error(403, "GOOGLE_LINK_ACCOUNT_MISMATCH", "The authenticated account does not match the link target.")
        user = self.db.scalar(select(User).where(User.id == current_user.id).with_for_update())
        self._assert_link_target(user, payload)
        return self._finish_link(user, payload, record)

    def _finish_link(self, user: User, payload: dict, record: GoogleFlowToken):
        self.db.add(UserIdentity(user_id=user.id, provider=IdentityProvider.GOOGLE,
                                 provider_subject=str(payload["sub"]), provider_email=str(payload["email"])))
        record.used_at = self._now()
        try:
            self.db.commit()
            self.db.refresh(user)
        except IntegrityError:
            self.db.rollback()
            raise_auth_error(409, "GOOGLE_LINK_CONFLICT", "Google identity is already linked.")
        return self._authenticated(user)

    def _assert_link_target(self, user: User | None, payload: dict) -> None:
        if user is None or normalize_email(user.email) != payload.get("email"):
            raise_auth_error(400, "GOOGLE_LINK_TOKEN_INVALID", "Google link token is invalid.")
        if user.role is UserRole.ADMIN:
            raise_auth_error(403, "GOOGLE_ADMIN_LINK_NOT_ALLOWED", "Google linking is not available for administrators.")
        self._assert_login_allowed(user)

    def _assert_login_allowed(self, user: User | None) -> None:
        if user is None:
            raise_auth_error(401, "GOOGLE_TOKEN_INVALID", "Linked account no longer exists.")
        if user.role is UserRole.ADMIN:
            raise_auth_error(403, "GOOGLE_ADMIN_LINK_NOT_ALLOWED", "Google authentication is not available for administrators.")
        if not user.is_active:
            raise_auth_error(403, "ACCOUNT_DEACTIVATED", "This account has been deactivated.")

    def _authenticated(self, user: User) -> GoogleAuthenticatedResponse:
        from app.services.auth_service import AuthService
        access_token, refresh_token, _ = AuthService(self.db).issue_tokens(user)
        return GoogleAuthenticatedResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            user=UserPublic.model_validate(user),
        )

    def _issue_flow(self, purpose: str, subject: str, email: str, **extra) -> str:
        now = self._now()
        jti = str(uuid.uuid4())
        expires = now + timedelta(minutes=settings.GOOGLE_FLOW_TOKEN_TTL_MINUTES)
        payload = {"purpose": purpose, "provider": "GOOGLE", "sub": subject,
                   "email": normalize_email(email), "jti": jti, "iat": now, **extra}
        token = create_access_token(payload, expires_delta=expires - now)
        self.db.add(GoogleFlowToken(jti_hash=self._hash(jti), purpose=purpose, expires_at=expires))
        self.db.commit()
        return token

    def _read_flow(self, raw_token: str, purpose: str):
        try:
            payload = jwt.decode(raw_token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        except ExpiredSignatureError:
            raise_auth_error(410, self._code(purpose, "EXPIRED"), "Google flow token has expired.")
        except JWTError:
            raise_auth_error(400, self._code(purpose, "INVALID"), "Google flow token is invalid.")
        if payload.get("purpose") != purpose or payload.get("provider") != "GOOGLE" or not payload.get("jti"):
            raise_auth_error(400, self._code(purpose, "INVALID"), "Google flow token is invalid.")
        record = self.db.scalar(select(GoogleFlowToken).where(GoogleFlowToken.jti_hash == self._hash(str(payload["jti"]))).with_for_update())
        if record is None or record.purpose != purpose:
            raise_auth_error(400, self._code(purpose, "INVALID"), "Google flow token is invalid.")
        if record.used_at is not None:
            raise_auth_error(409, self._code(purpose, "USED"), "Google flow token has already been used.")
        if record.expires_at <= self._now():
            raise_auth_error(410, self._code(purpose, "EXPIRED"), "Google flow token has expired.")
        return payload, record

    @staticmethod
    def _code(purpose: str, suffix: str) -> str:
        return f"GOOGLE_{'ONBOARDING' if purpose == 'google_onboarding' else 'LINK'}_TOKEN_{suffix}"

    @staticmethod
    def _hash(value: str) -> str:
        return hashlib.sha256(value.encode()).hexdigest()

    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)

    @staticmethod
    def _ttl_seconds() -> int:
        return settings.GOOGLE_FLOW_TOKEN_TTL_MINUTES * 60
