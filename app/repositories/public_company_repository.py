import uuid

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.candidate_company_follow import CandidateCompanyFollow
from app.models.job import Job, JobStatus
from app.models.recruiter_profile import RecruiterProfile
from app.models.user import User, UserRole
from app.schemas.public_company import CompanyJobSort


class PublicCompanyRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, company_id: uuid.UUID) -> RecruiterProfile | None:
        return (
            self.db.query(RecruiterProfile)
            .join(User, User.id == RecruiterProfile.user_id)
            .filter(
                RecruiterProfile.id == company_id,
                User.role == UserRole.RECRUITER,
            )
            .first()
        )

    def follower_count(self, company_id: uuid.UUID) -> int:
        return int(
            self.db.query(func.count(CandidateCompanyFollow.id))
            .filter(CandidateCompanyFollow.recruiter_profile_id == company_id)
            .scalar()
            or 0
        )

    def active_job_count(self, recruiter_id: uuid.UUID) -> int:
        return int(
            self.db.query(func.count(Job.id))
            .filter(
                Job.recruiter_id == recruiter_id,
                Job.status == JobStatus.APPROVED,
            )
            .scalar()
            or 0
        )

    def list_active_jobs(
        self,
        recruiter_id: uuid.UUID,
        page: int,
        page_size: int,
        sort: CompanyJobSort,
    ) -> tuple[list[Job], int]:
        query = self.db.query(Job).filter(
            Job.recruiter_id == recruiter_id,
            Job.status == JobStatus.APPROVED,
        )
        total = query.order_by(None).count()
        if sort is CompanyJobSort.oldest:
            query = query.order_by(Job.created_at.asc(), Job.id.asc())
        else:
            query = query.order_by(Job.created_at.desc(), Job.id.desc())
        items = (
            query.offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return items, total
