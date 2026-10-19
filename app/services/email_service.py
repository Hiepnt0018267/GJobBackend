import logging
import smtplib
from email.message import EmailMessage
from urllib.parse import urlencode

from app.core.config import settings


logger = logging.getLogger(__name__)


class EmailService:
    """SMTP boundary for account-security mail.

    Missing local SMTP configuration is treated as a delivery failure, not as a
    reason to roll back the already committed account/token transaction.
    """

    def send_verification_email(self, to_email: str, raw_token: str) -> bool:
        link = self._frontend_link("/verify-email", raw_token)
        return self.send_email(
            to_email=to_email,
            subject="GJob - Xác minh địa chỉ email",
            text=(
                "Bạn vừa đăng ký tài khoản GJob.\n\n"
                f"Xác minh email trong {settings.EMAIL_VERIFICATION_TOKEN_TTL_MINUTES} phút:\n{link}\n\n"
                "Nếu bạn không thực hiện yêu cầu này, hãy bỏ qua email."
            ),
        )

    def send_password_reset_email(self, to_email: str, raw_token: str) -> bool:
        link = self._frontend_link("/reset-password", raw_token)
        return self.send_email(
            to_email=to_email,
            subject="GJob - Đặt lại mật khẩu",
            text=(
                "GJob nhận được yêu cầu đặt lại mật khẩu.\n\n"
                f"Liên kết có hiệu lực trong {settings.PASSWORD_RESET_TOKEN_TTL_MINUTES} phút:\n{link}\n\n"
                "Nếu bạn không thực hiện yêu cầu này, hãy bỏ qua email."
            ),
        )

    def send_email(self, *, to_email: str, subject: str, text: str) -> bool:
        if not settings.MAIL_HOST or not settings.MAIL_FROM:
            logger.warning("Account-security email skipped because SMTP is not configured.")
            return False

        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = f"{settings.MAIL_FROM_NAME} <{settings.MAIL_FROM}>"
        message["To"] = to_email
        message.set_content(text)

        try:
            with smtplib.SMTP(
                settings.MAIL_HOST,
                settings.MAIL_PORT,
                timeout=settings.MAIL_TIMEOUT_SECONDS,
            ) as smtp:
                if settings.MAIL_STARTTLS:
                    smtp.starttls()
                if settings.MAIL_USERNAME and settings.MAIL_PASSWORD:
                    smtp.login(settings.MAIL_USERNAME, settings.MAIL_PASSWORD)
                smtp.send_message(message)
            return True
        except Exception:
            logger.exception("Account-security email delivery failed for recipient domain.")
            return False

    @staticmethod
    def _frontend_link(path: str, raw_token: str) -> str:
        base = settings.FRONTEND_BASE_URL.rstrip("/")
        return f"{base}{path}?{urlencode({'token': raw_token})}"
