import uuid
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, field_validator

from app.models.user import UserRole


# ──────────────────────────────────────────────
# Request schemas
# ──────────────────────────────────────────────

class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    full_name: str
    role: Optional[UserRole] = UserRole.CANDIDATE

    @field_validator("full_name")
    @classmethod
    def full_name_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("full_name must not be blank")
        return v.strip()


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class EmailRequest(BaseModel):
    email: EmailStr


class VerifyEmailRequest(BaseModel):
    token: str


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class SetPasswordRequest(BaseModel):
    new_password: str


class GoogleCredentialRequest(BaseModel):
    credential: str


class GoogleCompleteRegistrationRequest(BaseModel):
    onboarding_token: str
    role: Literal[UserRole.CANDIDATE, UserRole.RECRUITER]
    full_name: str

    @field_validator("full_name")
    @classmethod
    def valid_full_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("full_name must not be blank")
        return value.strip()


class GooglePasswordLinkRequest(BaseModel):
    link_token: str
    current_password: str


class GoogleSessionLinkRequest(BaseModel):
    link_token: str


# ──────────────────────────────────────────────
# Response schemas  (never include password_hash)
# ──────────────────────────────────────────────

class UserPublic(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    role: UserRole
    avatar_url: str | None = None
    is_active: bool
    email_verified: bool
    email_verified_at: datetime | None
    created_at: datetime
    has_local_password: bool
    has_google_linked: bool = False

    model_config = {"from_attributes": True}


class RegisterResponse(BaseModel):
    message: str
    user: UserPublic


class LoginResponse(BaseModel):
    access_token: str
    refresh_token: str | None = None
    token_type: str = "bearer"
    user: UserPublic


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class RefreshTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class GoogleAuthenticatedResponse(LoginResponse):
    status: Literal["AUTHENTICATED"] = "AUTHENTICATED"


class GoogleRoleSelectionProfile(BaseModel):
    email: str
    suggested_full_name: str


class GoogleRoleSelectionResponse(BaseModel):
    status: Literal["ROLE_SELECTION_REQUIRED"] = "ROLE_SELECTION_REQUIRED"
    onboarding_token: str
    expires_in: int
    profile: GoogleRoleSelectionProfile


class GoogleLinkRequiredResponse(BaseModel):
    status: Literal["GOOGLE_ACCOUNT_LINK_REQUIRED"] = "GOOGLE_ACCOUNT_LINK_REQUIRED"
    link_token: str
    expires_in: int
    email: str


class GoogleVerificationRequiredResponse(BaseModel):
    status: Literal["LOCAL_ACCOUNT_VERIFICATION_REQUIRED"] = "LOCAL_ACCOUNT_VERIFICATION_REQUIRED"
    email: str


GoogleAuthResponse = GoogleAuthenticatedResponse | GoogleRoleSelectionResponse | GoogleLinkRequiredResponse | GoogleVerificationRequiredResponse


class MessageResponse(BaseModel):
    message: str


class VerifyEmailResponse(MessageResponse):
    user: UserPublic
