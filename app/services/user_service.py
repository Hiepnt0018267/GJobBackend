import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.user import UpdateProfileRequest, UserProfile
from app.services.cv_storage_service import CVFileValidationError, CVStorageService

# Fields that are NEVER allowed to be changed through the profile update API
_IMMUTABLE_FIELDS = {
    "role", "is_active", "email", "email_verified", "email_verified_at",
    "auth_version", "password_hash", "id", "created_at",
}


class UserService:
    def __init__(self, db: Session) -> None:
        self.repo = UserRepository(db)
        self.storage = CVStorageService()

    def get_profile(self, user: User) -> UserProfile:
        """Return the full profile for the given user."""
        return UserProfile.model_validate(user)

    def update_profile(self, user: User, payload: UpdateProfileRequest) -> UserProfile:
        """
        Apply only the fields explicitly provided in the request body.
        Immutable fields (role, is_active, email, password_hash…) are stripped
        before the update — the repo never receives them even if somehow injected.
        """
        # Build update dict: only non-None values sent by the client
        raw = payload.model_dump(exclude_unset=True)

        # Enforce: strip any immutable field that might be in the dict
        safe_fields = {k: v for k, v in raw.items() if k not in _IMMUTABLE_FIELDS}

        if not safe_fields:
            # Nothing to update — return current state
            return UserProfile.model_validate(user)

        # Stamp updated_at explicitly (SQLAlchemy onupdate fires on flush,
        # but we set it here to be explicit and consistent)
        safe_fields["updated_at"] = datetime.now(timezone.utc)

        updated_user = self.repo.update(user, safe_fields)
        return UserProfile.model_validate(updated_user)

    async def upload_avatar(self, user: User, upload: UploadFile) -> UserProfile:
        try:
            await self.storage.store_user_avatar(user.id, upload)
        except CVFileValidationError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        avatar_url = f"/api/v1/users/me/avatar?v={uuid.uuid4().hex}"
        updated_user = self.repo.update(
            user,
            {"avatar_url": avatar_url, "updated_at": datetime.now(timezone.utc)},
        )
        return UserProfile.model_validate(updated_user)

    def delete_avatar(self, user: User) -> UserProfile:
        self.storage.delete_user_avatar(user.id)
        updated_user = self.repo.update(
            user,
            {"avatar_url": None, "updated_at": datetime.now(timezone.utc)},
        )
        return UserProfile.model_validate(updated_user)

    def get_avatar_path(self, user: User) -> Path:
        if not user.avatar_url:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Avatar not found.")
        try:
            return self.storage.get_user_avatar_path(user.id)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Avatar not found.") from exc
