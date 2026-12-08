import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_role
from app.models.application import JobApplicationStatus
from app.models.user import User, UserRole
from app.schemas.recruiter_application import (
    RecruiterApplicationDetail,
    RecruiterApplicationListResponse,
    RecruiterApplicationSort,
    ApplicantRankingMode,
)
from app.services.recruiter_application_service import RecruiterApplicationService


router = APIRouter(prefix="/recruiters", tags=["Recruiter Applications"])


@router.get("/applications", response_model=RecruiterApplicationListResponse, summary="List applications for recruiter-owned jobs")
def list_recruiter_applications(
    search: str | None = Query(default=None, max_length=200),
    application_status: JobApplicationStatus | None = Query(default=None, alias="status"),
    job_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    sort: RecruiterApplicationSort = Query(default=RecruiterApplicationSort.newest),
    ai_top_n: int | None = Query(default=None, ge=1),
    ranking_mode: ApplicantRankingMode | None = Query(default=None),
    top_n: int | None = Query(default=None, ge=1),
    ranking_snapshot: str | None = Query(default=None, pattern="^[0-9a-f]{32}$"),
    current_user: User = Depends(require_role(UserRole.RECRUITER)),
    db: Session = Depends(get_db),
):
    return RecruiterApplicationService(db).list_applications(
        current_user, application_status, search, job_id, page, page_size, sort, ai_top_n, ranking_snapshot, ranking_mode, top_n
    )


@router.get("/jobs/{job_id}/applications", response_model=RecruiterApplicationListResponse, summary="List applications for one recruiter-owned job")
def list_recruiter_job_applications(
    job_id: uuid.UUID,
    search: str | None = Query(default=None, max_length=200),
    application_status: JobApplicationStatus | None = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    sort: RecruiterApplicationSort = Query(default=RecruiterApplicationSort.newest),
    ai_top_n: int | None = Query(default=None, ge=1),
    ranking_mode: ApplicantRankingMode | None = Query(default=None),
    top_n: int | None = Query(default=None, ge=1),
    ranking_snapshot: str | None = Query(default=None, pattern="^[0-9a-f]{32}$"),
    current_user: User = Depends(require_role(UserRole.RECRUITER)),
    db: Session = Depends(get_db),
):
    return RecruiterApplicationService(db).list_job_applications(
        current_user, job_id, application_status, search, page, page_size, sort, ai_top_n, ranking_snapshot, ranking_mode, top_n
    )


@router.get("/applications/{application_id}", response_model=RecruiterApplicationDetail, summary="Get an application for a recruiter-owned job")
def get_recruiter_application(
    application_id: uuid.UUID,
    current_user: User = Depends(require_role(UserRole.RECRUITER)),
    db: Session = Depends(get_db),
):
    return RecruiterApplicationService(db).get_application(current_user, application_id)


@router.get("/applications/{application_id}/cv-file", summary="Download an uploaded CV for a recruiter-owned application")
def download_recruiter_application_cv_file(
    application_id: uuid.UUID,
    current_user: User = Depends(require_role(UserRole.RECRUITER)),
    db: Session = Depends(get_db),
):
    cv, path = RecruiterApplicationService(db).get_uploaded_cv_file(current_user, application_id)
    return FileResponse(
        path,
        media_type=cv.mime_type,
        filename=cv.original_filename,
        content_disposition_type="attachment",
    )


@router.get("/applications/{application_id}/cv-photo", summary="Read a Builder CV photo for a recruiter-owned application")
def get_recruiter_application_cv_photo(
    application_id: uuid.UUID,
    current_user: User = Depends(require_role(UserRole.RECRUITER)),
    db: Session = Depends(get_db),
):
    return FileResponse(
        RecruiterApplicationService(db).get_cv_photo(current_user, application_id),
        media_type="image/webp",
        headers={"Cache-Control": "private, no-store"},
    )


def _transition(
    application_id: uuid.UUID,
    action: str,
    current_user: User,
    db: Session,
    background_tasks: BackgroundTasks,
):
    return RecruiterApplicationService(db).transition_application(
        current_user,
        application_id,
        action,
        background_tasks=background_tasks,
    )


@router.patch("/applications/{application_id}/review", response_model=RecruiterApplicationDetail, summary="Move a submitted application to reviewing")
def review_recruiter_application(
    application_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_role(UserRole.RECRUITER)),
    db: Session = Depends(get_db),
):
    return _transition(application_id, "review", current_user, db, background_tasks)


@router.patch("/applications/{application_id}/shortlist", response_model=RecruiterApplicationDetail, summary="Move a reviewing application to shortlisted")
def shortlist_recruiter_application(
    application_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_role(UserRole.RECRUITER)),
    db: Session = Depends(get_db),
):
    return _transition(application_id, "shortlist", current_user, db, background_tasks)


@router.patch("/applications/{application_id}/reject", response_model=RecruiterApplicationDetail, summary="Reject an active application")
def reject_recruiter_application(
    application_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_role(UserRole.RECRUITER)),
    db: Session = Depends(get_db),
):
    return _transition(application_id, "reject", current_user, db, background_tasks)


@router.patch("/applications/{application_id}/hire", response_model=RecruiterApplicationDetail, summary="Hire a shortlisted application")
def hire_recruiter_application(
    application_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_role(UserRole.RECRUITER)),
    db: Session = Depends(get_db),
):
    return _transition(application_id, "hire", current_user, db, background_tasks)
