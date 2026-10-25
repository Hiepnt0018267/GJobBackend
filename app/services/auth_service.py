import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth_errors import raise_auth_error
from app.core.email import normalize_email
from app.core.config import settings
from app.core.security import (
    PasswordPolicyError,
    create_access_token,
    hash_password,
    validate_password_policy,
    verify_password,
)
from app.models.auth_token import EmailVerificationToken, PasswordResetToken
from app.models.notification import NotificationType
from app.models.user import User, UserRole
from app.repositories.auth_token_repository import AuthTokenRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth import LoginRequest, LoginResponse, RegisterRequest, UserPublic
from app.services.email_service import EmailService
from app.services.notification_event_service import NotificationEventService


logger = logging.getLogger(__name__)

RESEND_PUBLIC_MESSAGE = "Nếu email thuộc một tài khoản cần xác minh, email hướng dẫn sẽ được gửi."
FORGOT_PUBLIC_MESSAGE = "Nếu email thuộc một tài khoản hợp lệ, hướng dẫn đặt lại mật khẩu sẽ được gửi."


class AuthService:
    def __init__(self, db: Session, email_service: EmailService | None = None) -> None:
        self.db = db
        self.repo = UserRepository(db)
        self.tokens = AuthTokenRepository(db)
        self.notification_events = NotificationEventService(db)
        self.email_service = email_service or EmailService()

    def register(self, payload: RegisterRequest) -> User:
        if payload.role == UserRole.ADMIN:
            raise_auth_error(status.HTTP_403_FORBIDDEN, "ADMIN_REGISTRATION_FORBIDDEN", "Creating an account with ADMIN role is not allowed.")
        self._validate_password(payload.password)
        if self.repo.email_exists(payload.email):
            raise_auth_error(status.HTTP_409_CONFLICT, "EMAIL_ALREADY_REGISTERED", "An account with this email already exists.")

        user = User(
            email=normalize_email(str(payload.email)),
            password_hash=hash_password(payload.password),
            full_name=payload.full_name,
            role=payload.role,
            email_verified=False,
            email_verified_at=None,
            auth_version=0,
        )
        raw_token = self._new_raw_token()
        now = self._now()
        verification = EmailVerificationToken(
            user=user,
            token_hash=self._hash_token(raw_token),
            expires_at=now + timedelta(minutes=settings.EMAIL_VERIFICATION_TOKEN_TTL_MINUTES),
        )
        try:
            self.repo.add(user)
            self.tokens.add_verification(verification)
            self.db.commit()
            self.db.refresh(user)
        except Exception:
            self.db.rollback()
            raise

        self._deliver_verification(user.email, raw_token)
        return user

    def login(self, payload: LoginRequest) -> LoginResponse:
        user = self.repo.get_by_email(payload.email)
        if not user or user.password_hash is None or not verify_password(payload.password, user.password_hash):
            raise_auth_error(status.HTTP_401_UNAUTHORIZED, "INVALID_CREDENTIALS", "Incorrect email or password.")
        if not user.is_active:
            raise_auth_error(status.HTTP_403_FORBIDDEN, "ACCOUNT_DEACTIVATED", "This account has been deactivated.")
        if user.role is not UserRole.ADMIN and not user.email_verified:
            raise_auth_error(status.HTTP_403_FORBIDDEN, "EMAIL_NOT_VERIFIED", "Email address has not been verified.")

        token = create_access_token(data={"sub": str(user.id), "role": user.role.value, "auth_version": user.auth_version})
        return LoginResponse(access_token=token, token_type="bearer", user=UserPublic.model_validate(user))

    def resend_verification(self, email: str) -> str:
        user = self.repo.get_by_email(email)
        if not user or user.email_verified or user.role is UserRole.ADMIN:
            return RESEND_PUBLIC_MESSAGE

        now = self._now()
        latest = self.tokens.latest_verification(user.id)
        if latest and latest.created_at > now - timedelta(seconds=settings.EMAIL_VERIFICATION_RESEND_COOLDOWN_SECONDS):
            return RESEND_PUBLIC_MESSAGE

        raw_token = self._new_raw_token()
        try:
            self.tokens.invalidate_verifications(user.id, now)
            self.tokens.add_verification(EmailVerificationToken(
                user_id=user.id,
                token_hash=self._hash_token(raw_token),
                expires_at=now + timedelta(minutes=settings.EMAIL_VERIFICATION_TOKEN_TTL_MINUTES),
            ))
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        self._deliver_verification(user.email, raw_token)
        return RESEND_PUBLIC_MESSAGE

    def verify_email(self, raw_token: str) -> User:
        now = self._now()
        token = self.tokens.get_verification_for_update(self._hash_token(raw_token))
        if token is None:
            raise_auth_error(status.HTTP_400_BAD_REQUEST, "VERIFICATION_TOKEN_INVALID", "Verification token is invalid.")
        if token.used_at is not None:
            raise_auth_error(status.HTTP_409_CONFLICT, "VERIFICATION_TOKEN_USED", "Verification token has already been used.")
        if token.expires_at <= now:
            raise_auth_error(status.HTTP_410_GONE, "VERIFICATION_TOKEN_EXPIRED", "Verification token has expired.")

        user = self.db.scalar(select(User).where(User.id == token.user_id).with_for_update())
        if user is None:
            raise_auth_error(status.HTTP_400_BAD_REQUEST, "VERIFICATION_TOKEN_INVALID", "Verification token is invalid.")
        user.email_verified = True
        user.email_verified_at = now
        self.tokens.invalidate_verifications(user.id, now)
        notification_type = (
            NotificationType.CANDIDATE_REGISTERED
            if user.role is UserRole.CANDIDATE
            else NotificationType.RECRUITER_REGISTERED
        )
        try:
            self.notification_events.create_registration_admin_notifications(
                notification_type, user.id
            )
            self.db.commit()
            self.db.refresh(user)
            return user
        except Exception:
            self.db.rollback()
            raise

    def forgot_password(self, email: str) -> str:
        user = self.repo.get_by_email(email)
        if not user or user.role is UserRole.ADMIN or not user.is_active or user.password_hash is None:
            return FORGOT_PUBLIC_MESSAGE

        now = self._now()
        raw_token = self._new_raw_token()
        try:
            self.tokens.invalidate_resets(user.id, now)
            self.tokens.add_reset(PasswordResetToken(
                user_id=user.id,
                token_hash=self._hash_token(raw_token),
                expires_at=now + timedelta(minutes=settings.PASSWORD_RESET_TOKEN_TTL_MINUTES),
            ))
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        self._deliver_password_reset(user.email, raw_token)
        return FORGOT_PUBLIC_MESSAGE

    def reset_password(self, raw_token: str, new_password: str) -> None:
        now = self._now()
        token = self.tokens.get_reset_for_update(self._hash_token(raw_token))
        if token is None:
            raise_auth_error(status.HTTP_400_BAD_REQUEST, "RESET_TOKEN_INVALID", "Password reset token is invalid.")
        if token.used_at is not None:
            raise_auth_error(status.HTTP_409_CONFLICT, "RESET_TOKEN_USED", "Password reset token has already been used.")
        if token.expires_at <= now:
            raise_auth_error(status.HTTP_410_GONE, "RESET_TOKEN_EXPIRED", "Password reset token has expired.")
        self._validate_password(new_password)

        user = self.db.scalar(select(User).where(User.id == token.user_id).with_for_update())
        if user is None:
            raise_auth_error(status.HTTP_400_BAD_REQUEST, "RESET_TOKEN_INVALID", "Password reset token is invalid.")
        if user.password_hash is None:
            raise_auth_error(status.HTTP_400_BAD_REQUEST, "RESET_TOKEN_INVALID", "Password reset token is invalid.")
        if verify_password(new_password, user.password_hash):
            raise_auth_error(status.HTTP_409_CONFLICT, "PASSWORD_SAME_AS_CURRENT", "New password must differ from the current password.")

        user.password_hash = hash_password(new_password)
        user.auth_version += 1
        self.tokens.invalidate_resets(user.id, now)
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def change_password(self, user: User, current_password: str, new_password: str) -> None:
        locked_user = self.db.scalar(select(User).where(User.id == user.id).with_for_update())
        if locked_user is None or locked_user.password_hash is None or not verify_password(current_password, locked_user.password_hash):
            raise_auth_error(status.HTTP_400_BAD_REQUEST, "CURRENT_PASSWORD_INCORRECT", "Current password is incorrect.")
        self._validate_password(new_password)
        if verify_password(new_password, locked_user.password_hash):
            raise_auth_error(status.HTTP_409_CONFLICT, "PASSWORD_SAME_AS_CURRENT", "New password must differ from the current password.")
        locked_user.password_hash = hash_password(new_password)
        locked_user.auth_version += 1
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def set_password(self, user: User, new_password: str) -> None:
        locked_user = self.db.scalar(select(User).where(User.id == user.id).with_for_update())
        if locked_user is None:
            raise_auth_error(status.HTTP_401_UNAUTHORIZED, "AUTH_SESSION_INVALIDATED", "Authentication session is invalid.")
        if locked_user.password_hash is not None:
            raise_auth_error(status.HTTP_409_CONFLICT, "LOCAL_PASSWORD_ALREADY_SET", "A local password already exists.")
        self._validate_password(new_password)
        locked_user.password_hash = hash_password(new_password)
        locked_user.auth_version += 1
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    @staticmethod
    def _validate_password(password: str) -> None:
        try:
            validate_password_policy(password)
        except PasswordPolicyError as exc:
            raise_auth_error(status.HTTP_422_UNPROCESSABLE_ENTITY, "PASSWORD_POLICY_VIOLATION", str(exc))

    @staticmethod
    def _new_raw_token() -> str:
        return secrets.token_urlsafe(32)

    @staticmethod
    def _hash_token(raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

    @staticmethod
    def _now() -> datetime:
        return datetime.now(timezone.utc)

    def _deliver_verification(self, email: str, raw_token: str) -> None:
        try:
            self.email_service.send_verification_email(email, raw_token)
        except Exception:
            logger.exception("Verification email delivery failed after commit.")

    def _deliver_password_reset(self, email: str, raw_token: str) -> None:
        try:
            self.email_service.send_password_reset_email(email, raw_token)
        except Exception:
            logger.exception("Password reset email delivery failed after commit.")
