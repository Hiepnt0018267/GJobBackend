import uuid

from sqlalchemy import and_, func
from sqlalchemy.orm import Session

from app.models.candidate_company_follow import CandidateCompanyFollow
from app.models.job import Job, JobStatus
from app.models.recruiter_profile import RecruiterProfile
from app.models.user import User, UserRole


class CompanyFollowRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_public_company(self, company_id: uuid.UUID) -> RecruiterProfile | None:
        return (
            self.db.query(RecruiterProfile)
            .join(User, User.id == RecruiterProfile.user_id)
            .filter(
                RecruiterProfile.id == company_id,
                User.role == UserRole.RECRUITER,
            )
            .first()
        )

    def get_follow(
        self,
        candidate_id: uuid.UUID,
        company_id: uuid.UUID,
    ) -> CandidateCompanyFollow | None:
        return (
            self.db.query(CandidateCompanyFollow)
            .filter(
                CandidateCompanyFollow.candidate_id == candidate_id,
                CandidateCompanyFollow.recruiter_profile_id == company_id,
            )
            .first()
        )

    def create(self, follow: CandidateCompanyFollow) -> CandidateCompanyFollow:
        self.db.add(follow)
        self.db.commit()
        self.db.refresh(follow)
        return follow

    def delete(self, candidate_id: uuid.UUID, company_id: uuid.UUID) -> None:
        self.db.query(CandidateCompanyFollow).filter(
            CandidateCompanyFollow.candidate_id == candidate_id,
            CandidateCompanyFollow.recruiter_profile_id == company_id,
        ).delete(synchronize_session=False)
        self.db.commit()

    def follower_count(self, company_id: uuid.UUID) -> int:
        return int(
            self.db.query(func.count(CandidateCompanyFollow.id))
            .filter(CandidateCompanyFollow.recruiter_profile_id == company_id)
            .scalar()
            or 0
        )

    def get_candidate_follower_ids(self, recruiter_profile_id: uuid.UUID) -> list[uuid.UUID]:
        """Return distinct user IDs of active candidates following a public company profile."""
        rows = (
            self.db.query(CandidateCompanyFollow.candidate_id)
            .join(User, User.id == CandidateCompanyFollow.candidate_id)
            .filter(
                CandidateCompanyFollow.recruiter_profile_id == recruiter_profile_id,
                User.role == UserRole.CANDIDATE,
                User.is_active.is_(True),
            )
            .distinct()
            .all()
        )
        return [row[0] for row in rows]

    def stream_candidate_follower_ids(
        self,
        recruiter_profile_id: uuid.UUID,
        batch_size: int = 500,
    ):
        """Stream distinct candidate user IDs in batches using keyset pagination."""
        last_id = None
        while True:
            query = (
                self.db.query(CandidateCompanyFollow.id, CandidateCompanyFollow.candidate_id)
                .join(User, User.id == CandidateCompanyFollow.candidate_id)
                .filter(
                    CandidateCompanyFollow.recruiter_profile_id == recruiter_profile_id,
                    User.role == UserRole.CANDIDATE,
                    User.is_active.is_(True),
                )
            )
            if last_id is not None:
                query = query.filter(CandidateCompanyFollow.id > last_id)

            rows = query.order_by(CandidateCompanyFollow.id.asc()).limit(batch_size).all()
            if not rows:
                break

            last_id = rows[-1][0]
            yield [row[1] for row in rows]

    def follower_counts(self, company_ids: set[uuid.UUID]) -> dict[uuid.UUID, int]:
        if not company_ids:
            return {}
        rows = (
            self.db.query(
                CandidateCompanyFollow.recruiter_profile_id,
                func.count(CandidateCompanyFollow.id),
            )
            .filter(CandidateCompanyFollow.recruiter_profile_id.in_(company_ids))
            .group_by(CandidateCompanyFollow.recruiter_profile_id)
            .all()
        )
        return {company_id: int(count) for company_id, count in rows}

    def active_job_counts(self, company_ids: set[uuid.UUID]) -> dict[uuid.UUID, int]:
        """Return approved-job totals for many public companies in one query."""
        if not company_ids:
            return {}
        rows = (
            self.db.query(
                RecruiterProfile.id,
                func.count(Job.id),
            )
            .outerjoin(
                Job,
                and_(
                    Job.recruiter_id == RecruiterProfile.user_id,
                    Job.status == JobStatus.APPROVED,
                ),
            )
            .filter(RecruiterProfile.id.in_(company_ids))
            .group_by(RecruiterProfile.id)
            .all()
        )
        return {company_id: int(count) for company_id, count in rows}

    def list_for_candidate(
        self,
        candidate_id: uuid.UUID,
        page: int,
        page_size: int,
    ) -> tuple[list[tuple[CandidateCompanyFollow, RecruiterProfile]], int]:
        query = (
            self.db.query(CandidateCompanyFollow, RecruiterProfile)
            .join(
                RecruiterProfile,
                RecruiterProfile.id == CandidateCompanyFollow.recruiter_profile_id,
            )
            .join(User, User.id == RecruiterProfile.user_id)
            .filter(
                CandidateCompanyFollow.candidate_id == candidate_id,
                User.role == UserRole.RECRUITER,
            )
        )
        total = query.order_by(None).count()
        rows = (
            query.order_by(
                CandidateCompanyFollow.created_at.desc(),
                CandidateCompanyFollow.id.desc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return rows, total

    def rollback(self) -> None:
        self.db.rollback()
