from fastapi import APIRouter, Depends, File, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.user import User
from app.schemas.user import UpdateProfileRequest, UserProfile
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["User Profile"])


@router.get(
    "/me",
    response_model=UserProfile,
    status_code=status.HTTP_200_OK,
    summary="Get current user full profile",
)
def get_my_profile(current_user: User = Depends(get_current_user)):
    """
    Returns the full profile of the authenticated user.
    Identity is determined solely from the JWT — not from request body.
    """
    return UserProfile.model_validate(current_user)


@router.patch(
    "/me",
    response_model=UserProfile,
    status_code=status.HTTP_200_OK,
    summary="Update current user profile (partial update)",
)
def update_my_profile(
    payload: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Partially updates the authenticated user's profile.
    - Identity comes from JWT (get_current_user) — never from request body.
    - role, is_active, email, password_hash are immutable via this endpoint.
    - Only fields present in the request body are updated (PATCH semantics).
    """
    service = UserService(db)
    return service.update_profile(current_user, payload)


@router.post(
    "/me/avatar",
    response_model=UserProfile,
    status_code=status.HTTP_200_OK,
    summary="Upload or update current user personal avatar",
)
async def upload_my_avatar(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Upload or replace the authenticated user's personal avatar.
    Self-only access: only the current authenticated user can change their own avatar.
    """
    service = UserService(db)
    return await service.upload_avatar(current_user, file)


@router.delete(
    "/me/avatar",
    response_model=UserProfile,
    status_code=status.HTTP_200_OK,
    summary="Delete current user personal avatar",
)
def delete_my_avatar(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Remove the authenticated user's personal avatar, reverting to default initials.
    """
    service = UserService(db)
    return service.delete_avatar(current_user)


@router.get(
    "/me/avatar",
    summary="Get current user personal avatar image",
)
def get_my_avatar(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Read the authenticated user's personal avatar image.
    Self-only privacy: requires authentication so unauthenticated parties cannot scrape portraits.
    """
    service = UserService(db)
    path = service.get_avatar_path(current_user)
    return FileResponse(
        path,
        media_type="image/webp",
        headers={"Cache-Control": "private, max-age=300"},
    )
