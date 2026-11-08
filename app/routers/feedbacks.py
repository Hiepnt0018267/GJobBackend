import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_optional_current_user, require_role
from app.models.feedback import FeedbackStatus, FeedbackTopic
from app.models.user import User, UserRole
from app.schemas.feedback import (
    FeedbackCreate,
    FeedbackListResponse,
    FeedbackResponse,
    FeedbackStatusUpdate,
)
from app.services.feedback_service import FeedbackService


router = APIRouter(tags=["Feedbacks"])


@router.post(
    "/feedbacks",
    status_code=status.HTTP_201_CREATED,
    response_model=FeedbackResponse,
    summary="Submit user feedback (Guest, Candidate, Recruiter)",
)
def submit_feedback(
    data: FeedbackCreate,
    request: Request,
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> FeedbackResponse:
    service = FeedbackService(db)
    client_ip = request.client.host if request.client else None
    return service.submit_feedback(data, current_user, client_ip)


@router.get(
    "/admin/feedbacks",
    response_model=FeedbackListResponse,
    summary="List and filter feedbacks (Admin only)",
)
def list_feedbacks_admin(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    topic: FeedbackTopic | None = Query(None),
    status: FeedbackStatus | None = Query(None),
    rating: int | None = Query(None, ge=1, le=5),
    search: str | None = Query(None),
    admin_user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> FeedbackListResponse:
    service = FeedbackService(db)
    return service.list_feedbacks(
        page=page,
        page_size=page_size,
        topic=topic,
        status_filter=status,
        rating=rating,
        search=search,
    )


@router.get(
    "/admin/feedbacks/{feedback_id}",
    response_model=FeedbackResponse,
    summary="Get feedback detail (Admin only)",
)
def get_feedback_detail_admin(
    feedback_id: uuid.UUID,
    admin_user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> FeedbackResponse:
    service = FeedbackService(db)
    return service.get_feedback(feedback_id, admin_user=admin_user)


@router.patch(
    "/admin/feedbacks/{feedback_id}/status",
    response_model=FeedbackResponse,
    summary="Update feedback status (Admin only)",
)
def update_feedback_status_admin(
    feedback_id: uuid.UUID,
    data: FeedbackStatusUpdate,
    admin_user: User = Depends(require_role(UserRole.ADMIN)),
    db: Session = Depends(get_db),
) -> FeedbackResponse:
    service = FeedbackService(db)
    return service.update_feedback_status(feedback_id, data)

