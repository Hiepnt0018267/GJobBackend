import logging
from dataclasses import dataclass

from google.auth.transport import requests
from google.oauth2 import id_token

from app.core.auth_errors import raise_auth_error
from app.core.config import settings
from app.core.email import normalize_email


logger = logging.getLogger(__name__)
GOOGLE_TOKEN_CLOCK_SKEW_SECONDS = 10


@dataclass(frozen=True)
class VerifiedGoogleIdentity:
    subject: str
    email: str
    suggested_full_name: str


class GoogleCredentialVerifier:
    def verify(self, credential: str) -> VerifiedGoogleIdentity:
        if not settings.GOOGLE_CLIENT_ID:
            raise_auth_error(503, "GOOGLE_AUTH_NOT_CONFIGURED", "Google authentication is not configured.")
        try:
            claims = id_token.verify_oauth2_token(
                credential,
                requests.Request(),
                settings.GOOGLE_CLIENT_ID,
                clock_skew_in_seconds=GOOGLE_TOKEN_CLOCK_SKEW_SECONDS,
            )
        except ValueError as exc:
            # Log only the verifier's diagnostic message. Never log the raw
            # Google credential because it is a signed authentication token.
            logger.warning("Google credential verification failed: %s", exc)
            raise_auth_error(401, "GOOGLE_TOKEN_INVALID", "Google credential is invalid or expired.")
        subject = claims.get("sub")
        email = claims.get("email")
        if not subject or not email:
            raise_auth_error(401, "GOOGLE_TOKEN_INVALID", "Google credential is missing required claims.")
        if claims.get("email_verified") is not True:
            raise_auth_error(403, "GOOGLE_EMAIL_NOT_VERIFIED", "Google email is not verified.")
        return VerifiedGoogleIdentity(str(subject), normalize_email(str(email)), str(claims.get("name") or "").strip())
