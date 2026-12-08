import math
import uuid

from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy.orm import Session

from app.models.admin_audit_log import AdminAuditLog
from app.models.job import Job, JobStatus
from app.models.notification import Notification, NotificationTargetType, NotificationType
from app.models.recruiter_profile import RecruiterProfile
from app.models.user import User, UserRole
from app.repositories.admin_job_repository import AdminJobRepository
from app.repositories.admin_audit_log_repository import AdminAuditLogRepository
from app.repositories.company_follow_repository import CompanyFollowRepository
from app.repositories.job_repository import JobRepository
from app.repositories.user_repository import UserRepository
from app.schemas.admin_job import AdminJobListResponse, AdminJobResponse
from app.schemas.job import JobResponse, JobTaxonomyReferenceResponse
from app.services.application_email_service import ApplicationEmailService
from app.services.notification_event_service import NotificationEventService


class AdminJobService:
    def __init__(
        self,
        db: Session,
        application_email_service: ApplicationEmailService | None = None,
    ) -> None:
        self.repository = AdminJobRepository(db)
        self.audit_repository = AdminAuditLogRepository(db)
        self.company_follow_repository = CompanyFollowRepository(db)
        self.user_repository = UserRepository(db)
        self.notification_events = NotificationEventService(db)
        self.application_email_service = application_email_service or ApplicationEmailService()

    def list_jobs(
        self,
        job_status: JobStatus | None,
        search: str | None,
        recruiter_id: uuid.UUID | None,
        page: int,
        page_size: int,
    ) -> AdminJobListResponse:
        normalized_search = search.strip() if search else None
        items, total = self.repository.list_jobs(
            job_status, normalized_search, recruiter_id, page, page_size
        )
        return AdminJobListResponse(
            items=self._to_responses(items),
            page=page,
            page_size=page_size,
            total=total,
            total_pages=math.ceil(total / page_size) if total else 0,
        )

    def get_job(self, job_id: uuid.UUID) -> AdminJobResponse:
        return self._to_response(self._get_job_or_404(job_id))

    def approve_job(
        self,
        job_id: uuid.UUID,
        current_user: User,
        background_tasks: BackgroundTasks | None = None,
    ) -> AdminJobResponse:
        return self._to_response(
            self._transition_pending_job(
                job_id,
                JobStatus.APPROVED,
                "Only pending jobs can be approved.",
                current_user,
                background_tasks=background_tasks,
            )
        )

    def reject_job(
        self,
        job_id: uuid.UUID,
        current_user: User,
        background_tasks: BackgroundTasks | None = None,
    ) -> AdminJobResponse:
        return self._to_response(
            self._transition_pending_job(
                job_id,
                JobStatus.REJECTED,
                "Only pending jobs can be rejected.",
                current_user,
                background_tasks=background_tasks,
            )
        )

    def _get_job_or_404(self, job_id: uuid.UUID) -> Job:
        job = self.repository.get_by_id(job_id)
        if job is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
        return job

    def _to_responses(self, jobs: list[Job]) -> list[AdminJobResponse]:
        recruiter_ids = {job.recruiter_id for job in jobs if job.recruiter_id is not None}
        contexts = self.repository.get_recruiter_contexts(recruiter_ids)
        industry_ids = {job.industry_group_id for job in jobs if job.industry_group_id is not None}
        position_ids = {job.job_position_id for job in jobs if job.job_position_id is not None}
        job_repo = JobRepository(self.repository.db)
        industries = job_repo.get_industry_groups_by_ids(industry_ids)
        positions = job_repo.get_job_positions_by_ids(position_ids)
        return [
            self._to_response(
                job,
                contexts.get(job.recruiter_id),
                industry=industries.get(job.industry_group_id),
                position=positions.get(job.job_position_id),
            )
            for job in jobs
        ]

    def _to_response(
        self,
        job: Job,
        context: tuple[User, RecruiterProfile | None] | None = None,
        industry=None,
        position=None,
    ) -> AdminJobResponse:
        if context is None and job.recruiter_id is not None:
            context = self.repository.get_recruiter_contexts({job.recruiter_id}).get(job.recruiter_id)
        if industry is None and job.industry_group_id is not None:
            industry = JobRepository(self.repository.db).get_industry_groups_by_ids({job.industry_group_id}).get(job.industry_group_id)
        if position is None and job.job_position_id is not None:
            position = JobRepository(self.repository.db).get_job_positions_by_ids({job.job_position_id}).get(job.job_position_id)
        recruiter, company_profile = context if context is not None else (None, None)
        payload = JobResponse.model_validate(job).model_dump()
        if industry is not None:
            payload["industry_group_taxonomy"] = JobTaxonomyReferenceResponse.model_validate(industry)
        if position is not None:
            payload["job_position_taxonomy"] = JobTaxonomyReferenceResponse.model_validate(position)
        return AdminJobResponse(
            **payload,
            recruiter_id=job.recruiter_id,
            recruiter_account=recruiter,
            company_profile=company_profile,
        )

    def _is_first_time_approval(self, job_id: uuid.UUID) -> bool:
        """Check whether this job has ever been approved before."""
        has_approval_audit = (
            self.repository.db.query(AdminAuditLog.id)
            .filter(
                AdminAuditLog.entity_type == "JOB",
                AdminAuditLog.entity_id == job_id,
                AdminAuditLog.action == "JOB_APPROVED",
            )
            .first()
            is not None
        )
        if has_approval_audit:
            return False

        has_company_new_job_notification = (
            self.repository.db.query(Notification.id)
            .filter(
                Notification.type == NotificationType.COMPANY_NEW_JOB,
                Notification.target_type == NotificationTargetType.JOB,
                Notification.target_id == job_id,
            )
            .first()
            is not None
        )
        if has_company_new_job_notification:
            return False

        return True

    def _notify_company_followers_new_job(self, job: Job, batch_size: int = 500) -> int:
        if job.recruiter_id is None:
            return 0

        profile = (
            self.repository.db.query(RecruiterProfile)
            .filter(RecruiterProfile.user_id == job.recruiter_id)
            .first()
        )
        if profile is None:
            return 0

        company_name = (profile.company_name or job.company_name or "").strip()
        total_created = 0
        for candidate_batch in self.company_follow_repository.stream_candidate_follower_ids(
            profile.id, batch_size=batch_size
        ):
            if candidate_batch:
                total_created += self.notification_events.create_company_new_job_notifications(
                    candidate_batch,
                    company_name,
                    job.id,
                    job.title,
                )
        return total_created

    def _transition_pending_job(
        self,
        job_id: uuid.UUID,
        target_status: JobStatus,
        conflict_detail: str,
        current_user: User,
        background_tasks: BackgroundTasks | None = None,
    ) -> Job:
        try:
            job = self.repository.transition_pending_job(job_id, target_status)
            if job is not None:
                is_first_approval = (
                    target_status is JobStatus.APPROVED
                    and self._is_first_time_approval(job.id)
                )

                recruiter_email: str | None = None
                if job.recruiter_id is not None:
                    recruiter = self.user_repository.get_by_id(job.recruiter_id)
                    if recruiter is not None and recruiter.is_active and recruiter.email:
                        recruiter_email = str(recruiter.email)

                job_id_str = str(job.id)
                job_title_str = str(job.title)
                company_name_str = str(job.company_name) if job.company_name else None

                self.audit_repository.add(
                    admin_user_id=current_user.id,
                    action=f"JOB_{target_status.value}",
                    entity_type="JOB",
                    entity_id=job.id,
                    metadata={"from_status": JobStatus.PENDING.value, "to_status": target_status.value},
                )
                notification_type = (
                    NotificationType.JOB_APPROVED
                    if target_status is JobStatus.APPROVED
                    else NotificationType.JOB_REJECTED
                )
                self.notification_events.create_job_notification(
                    job.recruiter_id,
                    notification_type,
                    job.id,
                    job.title,
                )

                if is_first_approval:
                    self._notify_company_followers_new_job(job)

                self.repository.commit()

                if recruiter_email:
                    email_kwargs = {
                        "job_id": job_id_str,
                        "recruiter_email": recruiter_email,
                        "company_name": company_name_str,
                        "job_title": job_title_str,
                        "status": target_status.value,
                    }
                    if background_tasks is not None:
                        background_tasks.add_task(
                            self.application_email_service.send_recruiter_job_moderation_email,
                            **email_kwargs,
                        )
                    else:
                        self.application_email_service.send_recruiter_job_moderation_email(
                            **email_kwargs
                        )

                return job
        except Exception:
            self.repository.rollback()
            raise

        self._get_job_or_404(job_id)
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=conflict_detail)
