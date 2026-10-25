from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.user import User
from app.schemas.auth import ChangePasswordRequest, MessageResponse, SetPasswordRequest
from app.services.auth_service import AuthService


router = APIRouter(prefix="/account", tags=["Account Security"])


@router.post("/change-password", response_model=MessageResponse)
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    AuthService(db).change_password(
        current_user,
        payload.current_password,
        payload.new_password,
    )
    return MessageResponse(message="Password changed successfully. Please sign in again.")


@router.post("/set-password", response_model=MessageResponse)
def set_password(payload: SetPasswordRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    AuthService(db).set_password(current_user, payload.new_password)
    return MessageResponse(message="Password set successfully. Please sign in again.")
