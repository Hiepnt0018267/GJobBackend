from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.rate_limit import rate_limit_by_ip
from app.models.user import User
from app.schemas.auth import (
    EmailRequest,
    LoginRequest,
    LoginResponse,
    RefreshTokenRequest,
    RefreshTokenResponse,
    MessageResponse,
    RegisterRequest,
    RegisterResponse,
    ResetPasswordRequest,
    UserPublic,
    VerifyEmailRequest,
    VerifyEmailResponse,
    GoogleAuthResponse,
    GoogleCompleteRegistrationRequest,
    GoogleCredentialRequest,
    GooglePasswordLinkRequest,
    GoogleSessionLinkRequest,
)
from app.services.auth_service import AuthService
from app.services.google_auth_service import GoogleAuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new account (CANDIDATE or RECRUITER)",
    dependencies=[
        Depends(
            rate_limit_by_ip(
                "auth_register",
                max_requests=10,
                window_seconds=60,
                message="Bạn đã gửi quá nhiều yêu cầu đăng ký. Vui lòng thử lại sau ít phút.",
            )
        )
    ],
)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    service = AuthService(db)
    user = service.register(payload)
    return RegisterResponse(
        message="Account created. Please verify your email before signing in.",
        user=UserPublic.model_validate(user),
    )


@router.post(
    "/login",
    response_model=LoginResponse,
    status_code=status.HTTP_200_OK,
    summary="Login and receive a JWT access token",
    dependencies=[
        Depends(
            rate_limit_by_ip(
                "auth_login",
                max_requests=15,
                window_seconds=60,
                message="Quá nhiều lần đăng nhập liên tiếp. Vui lòng thử lại sau ít giây.",
            )
        )
    ],
)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    service = AuthService(db)
    return service.login(payload)


@router.post(
    "/refresh",
    response_model=RefreshTokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Refresh access token and rotate refresh token",
)
def refresh_token(payload: RefreshTokenRequest, db: Session = Depends(get_db)):
    service = AuthService(db)
    return service.refresh_token(payload.refresh_token)


@router.post(
    "/resend-verification",
    response_model=MessageResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[
        Depends(
            rate_limit_by_ip(
                "auth_resend_verification",
                max_requests=6,
                window_seconds=60,
                message="Bạn vừa yêu cầu gửi lại email xác thực nhiều lần. Vui lòng thử lại sau.",
            )
        )
    ],
)
def resend_verification(payload: EmailRequest, db: Session = Depends(get_db)):
    message = AuthService(db).resend_verification(str(payload.email))
    return MessageResponse(message=message)


@router.post("/verify-email", response_model=VerifyEmailResponse)
def verify_email(payload: VerifyEmailRequest, db: Session = Depends(get_db)):
    user = AuthService(db).verify_email(payload.token)
    return VerifyEmailResponse(
        message="Email address verified successfully.",
        user=UserPublic.model_validate(user),
    )


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[
        Depends(
            rate_limit_by_ip(
                "auth_forgot_password",
                max_requests=6,
                window_seconds=60,
                message="Bạn đã gửi quá nhiều yêu cầu đặt lại mật khẩu. Vui lòng thử lại sau.",
            )
        )
    ],
)
def forgot_password(payload: EmailRequest, db: Session = Depends(get_db)):
    message = AuthService(db).forgot_password(str(payload.email))
    return MessageResponse(message=message)


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    dependencies=[
        Depends(
            rate_limit_by_ip(
                "auth_reset_password",
                max_requests=10,
                window_seconds=60,
                message="Quá nhiều yêu cầu đặt lại mật khẩu liên tiếp. Vui lòng thử lại sau.",
            )
        )
    ],
)
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    AuthService(db).reset_password(payload.token, payload.new_password)
    return MessageResponse(message="Password reset successfully. Please sign in again.")


@router.get(
    "/me",
    response_model=UserPublic,
    status_code=status.HTTP_200_OK,
    summary="Get current authenticated user",
)
def me(current_user: User = Depends(get_current_user)):
    return UserPublic.model_validate(current_user)


@router.post("/google", response_model=GoogleAuthResponse)
def google_auth(payload: GoogleCredentialRequest, db: Session = Depends(get_db)):
    return GoogleAuthService(db).authenticate(payload.credential)


@router.post("/google/complete-registration", response_model=LoginResponse)
def complete_google_registration(payload: GoogleCompleteRegistrationRequest, db: Session = Depends(get_db)):
    return GoogleAuthService(db).complete_registration(payload.onboarding_token, payload.role, payload.full_name)


@router.post("/google/link/password", response_model=LoginResponse)
def link_google_with_password(payload: GooglePasswordLinkRequest, db: Session = Depends(get_db)):
    return GoogleAuthService(db).link_with_password(payload.link_token, payload.current_password)


@router.post("/google/link/session", response_model=LoginResponse)
def link_google_with_session(payload: GoogleSessionLinkRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return GoogleAuthService(db).link_with_session(payload.link_token, current_user)
