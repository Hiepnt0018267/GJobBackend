import uuid
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.auth_token import EmailVerificationToken, PasswordResetToken


class AuthTokenRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add_verification(self, token: EmailVerificationToken) -> None:
        self.db.add(token)
        self.db.flush()

    def add_reset(self, token: PasswordResetToken) -> None:
        self.db.add(token)
        self.db.flush()

    def get_verification_for_update(self, token_hash: str) -> EmailVerificationToken | None:
        return self.db.scalar(
            select(EmailVerificationToken)
            .where(EmailVerificationToken.token_hash == token_hash)
            .with_for_update()
        )

    def get_reset_for_update(self, token_hash: str) -> PasswordResetToken | None:
        return self.db.scalar(
            select(PasswordResetToken)
            .where(PasswordResetToken.token_hash == token_hash)
            .with_for_update()
        )

    def latest_verification(self, user_id: uuid.UUID) -> EmailVerificationToken | None:
        return self.db.scalar(
            select(EmailVerificationToken)
            .where(EmailVerificationToken.user_id == user_id)
            .order_by(EmailVerificationToken.created_at.desc(), EmailVerificationToken.id.desc())
            .limit(1)
        )

    def invalidate_verifications(self, user_id: uuid.UUID, used_at: datetime) -> None:
        self.db.execute(
            update(EmailVerificationToken)
            .where(
                EmailVerificationToken.user_id == user_id,
                EmailVerificationToken.used_at.is_(None),
            )
            .values(used_at=used_at)
        )

    def invalidate_resets(self, user_id: uuid.UUID, used_at: datetime) -> None:
        self.db.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user_id,
                PasswordResetToken.used_at.is_(None),
            )
            .values(used_at=used_at)
        )
