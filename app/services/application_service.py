import uuid

from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.application import JobApplication, JobApplicationStatus
from app.models.job import JobStatus
from app.models.notification import NotificationType
from app.models.user import User
from app.repositories.application_repository import ApplicationRepository
from app.repositories.cv_repository import CVRepository
from app.repositories.job_repository import JobRepository
from app.repositories.user_repository import UserRepository
from app.schemas.application import JobApplicationCreate
from app.services.application_email_service import ApplicationEmailService
from app.services.notification_event_service import NotificationEventService


class ApplicationService:
    def __init__(
        self,
        db: Session,
        application_email_service: ApplicationEmailService | None = None,
    ) -> None:
        self.application_repository = ApplicationRepository(db)
        self.cv_repository = CVRepository(db)
        self.job_repository = JobRepository(db)
        self.user_repository = UserRepository(db)
        self.notification_events = NotificationEventService(db)
        self.application_email_service = application_email_service or ApplicationEmailService()

    def submit_application(
        self,
        user: User,
        job_id: uuid.UUID,
        payload: JobApplicationCreate,
        background_tasks: BackgroundTasks | None = None,
    ) -> JobApplication:
        job = self.job_repository.get_by_id(job_id)
        if job is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
        if job.status != JobStatus.APPROVED:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This job is not accepting applications.")

        cv = self.cv_repository.get_for_candidate(payload.cv_id, user.id)
        if cv is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="CV not found.")
        if self.application_repository.get_by_candidate_and_job(user.id, job_id) is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="You have already applied for this job.")

        recruiter_email: str | None = None
        if job.recruiter_id is not None:
            recruiter = self.user_repository.get_by_id(job.recruiter_id)
            if recruiter is not None and recruiter.is_active and recruiter.email:
                recruiter_email = str(recruiter.email)

        application = JobApplication(
            job_id=job.id,
            candidate_id=user.id,
            cv_id=cv.id,
            status=JobApplicationStatus.SUBMITTED,
        )
        self.application_repository.add(application)
        try:
            self.application_repository.flush()
            self.application_repository.add_status_history(application, user.id)
            self.notification_events.create_application_notification(
                job.recruiter_id,
                NotificationType.APPLICATION_SUBMITTED,
                application.id,
                job.title,
            )
            application_id_str = str(application.id)
            candidate_email_str = str(user.email)
            candidate_name_str = str(user.full_name) if user.full_name else None
            job_title_str = str(job.title)
            company_name_str = str(job.company_name)
            self.application_repository.commit()
        except IntegrityError as exc:
            self.application_repository.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="You have already applied for this job.") from exc
        except Exception:
            self.application_repository.rollback()
            raise

        email_kwargs = {
            "application_id": application_id_str,
            "candidate_email": candidate_email_str,
            "candidate_name": candidate_name_str,
            "job_title": job_title_str,
            "company_name": company_name_str,
            "recruiter_email": recruiter_email,
        }
        if background_tasks is not None:
            background_tasks.add_task(
                self.application_email_service.send_application_submitted_emails,
                **email_kwargs,
            )
        else:
            self.application_email_service.send_application_submitted_emails(**email_kwargs)

        return self.application_repository.refresh(application)
