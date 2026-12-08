import logging
import re
import smtplib
from email.message import EmailMessage
from urllib.parse import urlencode

from app.core.config import settings


logger = logging.getLogger(__name__)

_HEADER_BREAKS_RE = re.compile(r"[\r\n]+")


def _clean_header(value: str) -> str:
    cleaned = _HEADER_BREAKS_RE.sub(" ", value or "")
    return " ".join(cleaned.split())


class EmailService:
    """SMTP boundary for account-security and transactional application mail.

    Missing local SMTP configuration is treated as a safe no-op (returns False),
    never raising or rolling back committed database transactions.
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

    def send_email(
        self,
        *,
        to_email: str,
        subject: str,
        text: str,
        html: str | None = None,
    ) -> bool:
        mail_host = (settings.MAIL_HOST or "").strip()
        mail_from = (settings.MAIL_FROM or "").strip()
        clean_recipient = _clean_header(to_email)

        if not mail_host or not mail_from or not clean_recipient:
            logger.warning("Transactional email skipped because SMTP is not configured.")
            return False

        from_name = _clean_header(settings.MAIL_FROM_NAME or "GJob")
        clean_From = f"{from_name} <{_clean_header(mail_from)}>"
        clean_subject = _clean_header(subject)

        message = EmailMessage()
        message["Subject"] = clean_subject
        message["From"] = clean_From
        message["To"] = clean_recipient
        message.set_content(text)
        if html:
            message.add_alternative(html, subtype="html")

        try:
            with smtplib.SMTP(
                mail_host,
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
            logger.exception("Transactional email delivery failed for recipient domain.")
            return False

    @staticmethod
    def _frontend_link(path: str, raw_token: str) -> str:
        base = settings.FRONTEND_BASE_URL.rstrip("/")
        return f"{base}{path}?{urlencode({'token': raw_token})}"
