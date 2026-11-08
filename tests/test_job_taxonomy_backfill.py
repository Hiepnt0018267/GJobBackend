"""Tests for Safe Job Taxonomy Backfill Tool (JOB-TAXONOMY-BACKFILL-01)."""

import uuid
import pytest

from app.core.database import SessionLocal
from app.models.cv_template_taxonomy import (
    CVIndustryGroup,
    CVJobPosition,
    cv_job_position_industries,
)
from app.models.cv import CV
from app.models.job import ExperienceLevel, ExperienceRequirement, Industry, Job, JobLevel, JobStatus, SalaryType, WorkMode
from app.services.baseline_matching_engine import BaselineMatchingEngine
from app.services.job_taxonomy_backfill_service import (
    BackfillClassification,
    JobTaxonomyBackfillService,
    normalize_title_text,
    strip_seniority_tokens,
)
from app.services.matching_input_mapper import build_cv_matching_input, build_job_matching_input

COMPANY_NAME = "Backfill QA Employer"


@pytest.fixture
def backfill_taxonomy():
    db = SessionLocal()
    suffix = uuid.uuid4().hex.upper()
    try:
        # Industry 1: IT
        it_industry = CVIndustryGroup(
            code=f"IT_SOFTWARE",
            display_name="Công nghệ thông tin / Phần mềm",
            is_active=True,
            sort_order=10,
        )
        # Industry 2: Sales
        sales_industry = CVIndustryGroup(
            code=f"SALES_BUSINESS",
            display_name="Kinh doanh / Bán hàng",
            is_active=True,
            sort_order=20,
        )
        # Check if already exist in DB from seed
        existing_it = db.query(CVIndustryGroup).filter(CVIndustryGroup.code == "IT_SOFTWARE").first()
        existing_sales = db.query(CVIndustryGroup).filter(CVIndustryGroup.code == "SALES_BUSINESS").first()

        ind_it = existing_it or it_industry
        ind_sales = existing_sales or sales_industry
        if not existing_it:
            db.add(ind_it)
        if not existing_sales:
            db.add(ind_sales)
        db.flush()

        # Position: Backend Developer
        pos_be = db.query(CVJobPosition).filter(CVJobPosition.code == "BACKEND_DEVELOPER").first()
        if not pos_be:
            pos_be = CVJobPosition(
                code="BACKEND_DEVELOPER",
                display_name="Lập trình viên Backend",
                is_active=True,
                industry_groups=[ind_it],
            )
            db.add(pos_be)

        # Position: Frontend Developer
        pos_fe = db.query(CVJobPosition).filter(CVJobPosition.code == "FRONTEND_DEVELOPER").first()
        if not pos_fe:
            pos_fe = CVJobPosition(
                code="FRONTEND_DEVELOPER",
                display_name="Lập trình viên Frontend",
                is_active=True,
                industry_groups=[ind_it],
            )
            db.add(pos_fe)

        # Position: Sales Executive
        pos_sales = db.query(CVJobPosition).filter(CVJobPosition.code == "SALES_EXECUTIVE").first()
        if not pos_sales:
            pos_sales = CVJobPosition(
                code="SALES_EXECUTIVE",
                display_name="Nhân viên kinh doanh",
                is_active=True,
                industry_groups=[ind_sales],
            )
            db.add(pos_sales)

        db.commit()

        yield {
            "it_id": ind_it.id,
            "sales_id": ind_sales.id,
            "be_pos_id": pos_be.id,
            "fe_pos_id": pos_fe.id,
            "sales_pos_id": pos_sales.id,
        }
    finally:
        db.close()


@pytest.fixture
def clean_test_jobs():
    yield
    db = SessionLocal()
    try:
        db.query(Job).filter(Job.company_name == COMPANY_NAME).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


def _create_job(db, **kwargs) -> Job:
    defaults = {
        "title": "Backend Developer",
        "description": "Develop high-scale backend services with Python.",
        "company_name": COMPANY_NAME,
        "location": "Hà Nội",
        "employment_type": "FULL_TIME",
        "level": JobLevel.SENIOR,
        "experience_level": ExperienceLevel.MID,
        "experience_requirement": ExperienceRequirement.ONE_TO_THREE_YEARS,
        "work_mode": WorkMode.HYBRID,
        "industry": Industry.INFORMATION_TECHNOLOGY,
        "vacancies": 1,
        "salary_type": SalaryType.NEGOTIABLE,
        "skills": ["Python", "FastAPI"],
        "requirements": "Solid engineering foundation",
        "status": JobStatus.APPROVED,
    }
    defaults.update(kwargs)
    job = Job(**defaults)
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def test_title_normalization_rules():
    """Verify that title normalization removes noise but keeps exact semantics."""
    assert normalize_title_text("[Hà Nội] Lập trình viên Backend (Python)") == "lập trình viên backend"
    assert normalize_title_text("Tuyển gấp: Senior Frontend Developer") == "senior frontend developer"
    assert normalize_title_text("Tuyển dụng nhân viên kinh doanh") == "nhân viên kinh doanh"
    assert strip_seniority_tokens("senior backend developer") == "backend developer"
    assert strip_seniority_tokens("nhân viên kinh doanh junior") == "nhân viên kinh doanh"


def test_dry_run_does_not_modify_database(backfill_taxonomy, clean_test_jobs):
    """Mặc định dry-run không ghi DB dù có tin CONFIRMED."""
    db = SessionLocal()
    try:
        job = _create_job(
            db,
            title="Lập trình viên Backend (Python)",
            industry=Industry.INFORMATION_TECHNOLOGY,
            industry_group_id=None,
            job_position_id=None,
        )
        job_id = job.id

        service = JobTaxonomyBackfillService(db)
        report = service.run_backfill(apply=False)

        assert report.is_dry_run is True
        assert report.confirmed >= 1
        assert report.applied_count == 0

        # Verify job in DB is completely untouched
        db.expire_all()
        reloaded = db.get(Job, job_id)
        assert reloaded.industry_group_id is None
        assert reloaded.job_position_id is None
    finally:
        db.close()


def test_apply_only_updates_confirmed_jobs(backfill_taxonomy, clean_test_jobs):
    """Apply chỉ ghi những tin CONFIRMED, không tự ghi NEEDS_REVIEW hoặc UNMAPPED."""
    db = SessionLocal()
    try:
        # Job 1: Confirmed
        job_confirmed = _create_job(
            db,
            title="Lập trình viên Backend",
            industry=Industry.INFORMATION_TECHNOLOGY,
            industry_group_id=None,
            job_position_id=None,
        )
        # Job 2: Ambiguous / Needs Review (matches both frontend and backend)
        job_ambiguous = _create_job(
            db,
            title="Lập trình viên Frontend kiêm Lập trình viên Backend",
            industry=Industry.INFORMATION_TECHNOLOGY,
            industry_group_id=None,
            job_position_id=None,
        )
        # Job 3: Unmapped title
        job_unmapped = _create_job(
            db,
            title="Tài xế giao hàng xe máy",
            industry=Industry.OTHER,
            industry_group_id=None,
            job_position_id=None,
        )

        service = JobTaxonomyBackfillService(db)
        report = service.run_backfill(apply=True)

        assert report.is_dry_run is False
        assert report.applied_count >= 1

        db.expire_all()
        # Confirmed job must be mapped
        reloaded_confirmed = db.get(Job, job_confirmed.id)
        assert reloaded_confirmed.industry_group_id == backfill_taxonomy["it_id"]
        assert reloaded_confirmed.job_position_id == backfill_taxonomy["be_pos_id"]

        # Ambiguous and unmapped jobs must NOT be modified
        reloaded_ambiguous = db.get(Job, job_ambiguous.id)
        assert reloaded_ambiguous.industry_group_id is None
        assert reloaded_ambiguous.job_position_id is None

        reloaded_unmapped = db.get(Job, job_unmapped.id)
        assert reloaded_unmapped.industry_group_id is None
        assert reloaded_unmapped.job_position_id is None
    finally:
        db.close()


def test_does_not_overwrite_existing_taxonomy(backfill_taxonomy, clean_test_jobs):
    """Không ghi đè taxonomy đã có sẵn trên tin tuyển dụng."""
    db = SessionLocal()
    try:
        # Job has title 'Backend Developer' but was intentionally assigned to Sales taxonomy
        job = _create_job(
            db,
            title="Backend Developer",
            industry=Industry.INFORMATION_TECHNOLOGY,
            industry_group_id=backfill_taxonomy["sales_id"],
            job_position_id=backfill_taxonomy["sales_pos_id"],
        )
        job_id = job.id

        service = JobTaxonomyBackfillService(db)
        decision = service.classify_job(
            job,
            {ind.code: ind for ind in db.query(CVIndustryGroup).all()},
            {pos.code: pos for pos in db.query(CVJobPosition).all()},
        )
        assert decision.classification == BackfillClassification.ALREADY_MAPPED

        # Run with apply
        service.run_backfill(apply=True)

        db.expire_all()
        reloaded = db.get(Job, job_id)
        # Preserved!
        assert reloaded.industry_group_id == backfill_taxonomy["sales_id"]
        assert reloaded.job_position_id == backfill_taxonomy["sales_pos_id"]
    finally:
        db.close()


def test_idempotent_running_twice_yields_zero_additional_changes(backfill_taxonomy, clean_test_jobs):
    """Chạy hai lần cho kết quả idempotent: lần 2 không có thay đổi nào."""
    db = SessionLocal()
    try:
        job = _create_job(
            db,
            title="Nhân viên kinh doanh",
            industry=Industry.SALES,
            industry_group_id=None,
            job_position_id=None,
        )

        service = JobTaxonomyBackfillService(db)

        # Run 1: Apply
        report_1 = service.run_backfill(apply=True)
        assert report_1.applied_count >= 1

        db.expire_all()
        updated_job = db.get(Job, job.id)
        assert updated_job.job_position_id == backfill_taxonomy["sales_pos_id"]

        # Run 2: Apply again
        report_2 = service.run_backfill(apply=True)
        # Second run should have 0 confirmed and 0 applied
        assert report_2.applied_count == 0
        assert report_2.already_mapped >= 1

        db.expire_all()
        final_job = db.get(Job, job.id)
        assert final_job.job_position_id == backfill_taxonomy["sales_pos_id"]
    finally:
        db.close()


def test_job_content_and_metadata_remain_unmodified(backfill_taxonomy, clean_test_jobs):
    """Backfill không được sửa bất kỳ trường nội dung nào của Job."""
    db = SessionLocal()
    try:
        original = _create_job(
            db,
            title="Frontend Developer",
            description="Special frontend description with specific terms.",
            requirements="Strict React requirement.",
            skills=["React", "TypeScript", "TailwindCSS"],
            location="Đà Nẵng",
            salary_type=SalaryType.RANGE,
            salary_min=20_000_000,
            salary_max=35_000_000,
            level=JobLevel.STAFF,
            experience_level=ExperienceLevel.MID,
            experience_requirement=ExperienceRequirement.THREE_TO_FIVE_YEARS,
            work_mode=WorkMode.REMOTE,
            industry=Industry.INFORMATION_TECHNOLOGY,
            vacancies=3,
        )
        job_id = original.id

        service = JobTaxonomyBackfillService(db)
        service.run_backfill(apply=True)

        db.expire_all()
        after = db.get(Job, job_id)

        # Taxonomy fields are updated
        assert after.job_position_id == backfill_taxonomy["fe_pos_id"]
        assert after.industry_group_id == backfill_taxonomy["it_id"]

        # All other fields are STRICTLY preserved
        assert after.title == "Frontend Developer"
        assert after.description == "Special frontend description with specific terms."
        assert after.requirements == "Strict React requirement."
        assert after.skills == ["React", "TypeScript", "TailwindCSS"]
        assert after.location == "Đà Nẵng"
        assert after.salary_type == SalaryType.RANGE
        assert after.salary_min == 20_000_000
        assert after.salary_max == 35_000_000
        assert after.level == JobLevel.STAFF
        assert after.experience_level == ExperienceLevel.MID
        assert after.experience_requirement == ExperienceRequirement.THREE_TO_FIVE_YEARS
        assert after.work_mode == WorkMode.REMOTE
        assert after.industry == Industry.INFORMATION_TECHNOLOGY
        assert after.vacancies == 3
    finally:
        db.close()


def test_matching_input_and_score_completely_unchanged_before_and_after_backfill(
    backfill_taxonomy, clean_test_jobs
):
    """Trước và sau backfill: matching input không đổi, match score không đổi."""
    db = SessionLocal()
    try:
        job = _create_job(
            db,
            title="Backend Developer",
            description="Develop backend APIs with Python and FastAPI.",
            requirements="3 years experience in Python and PostgreSQL.",
            skills=["Python", "FastAPI", "PostgreSQL"],
            industry=Industry.INFORMATION_TECHNOLOGY,
            level=JobLevel.SENIOR,
            industry_group_id=None,
            job_position_id=None,
        )

        cv = CV(
            id=uuid.uuid4(),
            candidate_id=uuid.uuid4(),
            source_type="BUILDER",
            title="Senior Python Backend Developer",
            personal_info={},
            career_objective="Contribute to high scale Python systems",
            educations=[],
            experiences=[],
            skills=[{"name": "Python"}, {"name": "FastAPI"}, {"name": "PostgreSQL"}],
            projects=[],
            certificates=[],
            languages=[],
        )

        canonical_cv = build_cv_matching_input(cv)
        matching_engine = BaselineMatchingEngine()

        # 1. Before backfill
        input_before = build_job_matching_input(job)
        score_before = matching_engine.match(canonical_cv, input_before).overall_score

        # 2. Run backfill with apply=True
        service = JobTaxonomyBackfillService(db)
        service.run_backfill(apply=True)

        db.expire_all()
        job_after = db.get(Job, job.id)
        assert job_after.job_position_id == backfill_taxonomy["be_pos_id"]
        assert job_after.industry_group_id == backfill_taxonomy["it_id"]

        # 3. After backfill
        input_after = build_job_matching_input(job_after)
        score_after = matching_engine.match(canonical_cv, input_after).overall_score

        # Matching input semantic text & canonical dump must be 100% identical
        assert input_before.semantic_text == input_after.semantic_text
        assert input_before.model_dump(mode="json") == input_after.model_dump(mode="json")
        assert score_before == score_after
    finally:
        db.close()


def test_format_report_does_not_contain_pii():
    """Báo cáo backfill không chứa thông tin PII hoặc mô tả nhạy cảm."""
    from app.services.job_taxonomy_backfill_service import BackfillSummaryReport

    report = BackfillSummaryReport(
        total_jobs=10,
        already_mapped=2,
        confirmed=5,
        needs_review=2,
        unmapped=1,
        applied_count=0,
        is_dry_run=True,
        needs_review_items=[
            {
                "job_id": str(uuid.uuid4()),
                "title": "Lập trình viên kiêm Kế toán",
                "candidate_positions": ["BACKEND_DEVELOPER", "ACCOUNTANT"],
                "reason": "Tiêu đề khớp với nhiều vị trí",
            }
        ],
    )

    text = JobTaxonomyBackfillService.format_report(report)
    assert "BÁO CÁO BACKFILL TAXONOMY VIỆC LÀM" in text
    assert "Tổng số tin tuyển dụng duyệt qua : 10"
    assert "DRY-RUN" in text
    assert "Lập trình viên kiêm Kế toán" in text
    # No PII keywords
    assert "@" not in text
    assert "email" not in text.lower()
    assert "phone" not in text.lower()
    assert "description" not in text.lower()

