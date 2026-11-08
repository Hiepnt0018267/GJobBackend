"""Safe, deterministic backfill tool for Job Taxonomy (JOB-TAXONOMY-BACKFILL-01).

Maps legacy jobs with missing taxonomy (industry_group_id, job_position_id) using
controlled exact/normalized rules without AI, without fuzzy matching, and without
modifying job content or matching inputs.
"""

from dataclasses import dataclass, field
import enum
import re
from typing import Any
import uuid

from sqlalchemy.orm import Session, selectinload

from app.models.cv_template_taxonomy import CVIndustryGroup, CVJobPosition
from app.models.job import Industry, Job


class BackfillClassification(str, enum.Enum):
    CONFIRMED = "CONFIRMED"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    UNMAPPED = "UNMAPPED"
    ALREADY_MAPPED = "ALREADY_MAPPED"


@dataclass
class JobBackfillDecision:
    job_id: uuid.UUID
    title: str
    classification: BackfillClassification
    target_industry_group_id: uuid.UUID | None = None
    target_job_position_id: uuid.UUID | None = None
    target_industry_code: str | None = None
    target_position_code: str | None = None
    candidate_positions: list[str] = field(default_factory=list)
    reason: str = ""


@dataclass
class BackfillSummaryReport:
    total_jobs: int = 0
    already_mapped: int = 0
    confirmed: int = 0
    needs_review: int = 0
    unmapped: int = 0
    applied_count: int = 0
    is_dry_run: bool = True
    needs_review_items: list[dict[str, Any]] = field(default_factory=list)
    confirmed_items: list[dict[str, Any]] = field(default_factory=list)


# Explicit mapping between legacy Industry enum and new CVIndustryGroup.code
LEGACY_INDUSTRY_TO_GROUP_CODE: dict[Industry, str] = {
    Industry.INFORMATION_TECHNOLOGY: "IT_SOFTWARE",
    Industry.FINANCE_BANKING: "ACCOUNTING_FINANCE",
    Industry.MARKETING_ADVERTISING: "MARKETING",
    Industry.SALES: "SALES_BUSINESS",
    Industry.HUMAN_RESOURCES: "HR_ADMIN",
    Industry.LOGISTICS: "LOGISTICS_SUPPLY_CHAIN",
    Industry.MANUFACTURING: "ENGINEERING",
}


# Controlled, curated dictionary of title aliases to stable position codes.
# Only unambiguous, standard industry aliases are included.
CONTROLLED_TITLE_ALIASES: dict[str, str] = {
    # IT / Software
    "backend developer": "BACKEND_DEVELOPER",
    "lap trinh vien backend": "BACKEND_DEVELOPER",
    "lập trình viên backend": "BACKEND_DEVELOPER",
    "backend engineer": "BACKEND_DEVELOPER",
    "ky su backend": "BACKEND_DEVELOPER",
    "kỹ sư backend": "BACKEND_DEVELOPER",
    "python developer": "BACKEND_DEVELOPER",
    "nodejs developer": "BACKEND_DEVELOPER",
    "node js developer": "BACKEND_DEVELOPER",
    "java developer": "BACKEND_DEVELOPER",
    "golang developer": "BACKEND_DEVELOPER",
    "go developer": "BACKEND_DEVELOPER",
    "php developer": "BACKEND_DEVELOPER",
    "dot net developer": "BACKEND_DEVELOPER",
    "net developer": "BACKEND_DEVELOPER",
    "c# developer": "BACKEND_DEVELOPER",
    "c++ developer": "BACKEND_DEVELOPER",
    "frontend developer": "FRONTEND_DEVELOPER",
    "lap trinh vien frontend": "FRONTEND_DEVELOPER",
    "lập trình viên frontend": "FRONTEND_DEVELOPER",
    "frontend engineer": "FRONTEND_DEVELOPER",
    "ky su frontend": "FRONTEND_DEVELOPER",
    "kỹ sư frontend": "FRONTEND_DEVELOPER",
    "reactjs developer": "FRONTEND_DEVELOPER",
    "react developer": "FRONTEND_DEVELOPER",
    "vuejs developer": "FRONTEND_DEVELOPER",
    "vue developer": "FRONTEND_DEVELOPER",
    "angular developer": "FRONTEND_DEVELOPER",
    "fullstack developer": "FULLSTACK_DEVELOPER",
    "full stack developer": "FULLSTACK_DEVELOPER",
    "lap trinh vien fullstack": "FULLSTACK_DEVELOPER",
    "lập trình viên fullstack": "FULLSTACK_DEVELOPER",
    "lap trinh vien full stack": "FULLSTACK_DEVELOPER",
    "lập trình viên full-stack": "FULLSTACK_DEVELOPER",
    "lập trình viên full stack": "FULLSTACK_DEVELOPER",
    "fullstack engineer": "FULLSTACK_DEVELOPER",
    "full stack engineer": "FULLSTACK_DEVELOPER",
    "qa engineer": "QA_ENGINEER",
    "ky su kiem thu": "QA_ENGINEER",
    "kỹ sư kiểm thử": "QA_ENGINEER",
    "chuyen vien kiem thu": "QA_ENGINEER",
    "chuyên viên kiểm thử": "QA_ENGINEER",
    "kiem thu phan mem": "QA_ENGINEER",
    "kiểm thử phần mềm": "QA_ENGINEER",
    "tester": "QA_ENGINEER",
    "manual tester": "QA_ENGINEER",
    "automation tester": "QA_ENGINEER",
    "automation test engineer": "QA_ENGINEER",
    "qc engineer": "QA_ENGINEER",
    "data analyst": "DATA_ANALYST",
    "chuyen vien phan tich du lieu": "DATA_ANALYST",
    "chuyên viên phân tích dữ liệu": "DATA_ANALYST",
    "nhan vien phan tich du lieu": "DATA_ANALYST",
    "nhân viên phân tích dữ liệu": "DATA_ANALYST",
    "business analyst": "BUSINESS_ANALYST",
    "chuyen vien phan tich nghiep vu": "BUSINESS_ANALYST",
    "chuyên viên phân tích nghiệp vụ": "BUSINESS_ANALYST",
    "it business analyst": "BUSINESS_ANALYST",
    # Sales / Business
    "sales executive": "SALES_EXECUTIVE",
    "nhan vien kinh doanh": "SALES_EXECUTIVE",
    "nhân viên kinh doanh": "SALES_EXECUTIVE",
    "chuyen vien kinh doanh": "SALES_EXECUTIVE",
    "chuyên viên kinh doanh": "SALES_EXECUTIVE",
    "nhan vien ban hang": "SALES_EXECUTIVE",
    "nhân viên bán hàng": "SALES_EXECUTIVE",
    "dai dien kinh doanh": "SALES_EXECUTIVE",
    "đại diện kinh doanh": "SALES_EXECUTIVE",
    "business development": "BUSINESS_DEVELOPMENT",
    "phat trien kinh doanh": "BUSINESS_DEVELOPMENT",
    "phát triển kinh doanh": "BUSINESS_DEVELOPMENT",
    "chuyen vien phat trien kinh doanh": "BUSINESS_DEVELOPMENT",
    "chuyên viên phát triển kinh doanh": "BUSINESS_DEVELOPMENT",
    "telesales": "TELESALES",
    "nhan vien telesales": "TELESALES",
    "nhân viên telesales": "TELESALES",
    "telesale": "TELESALES",
    "nhan vien telesale": "TELESALES",
    "nhân viên telesale": "TELESALES",
    "customer service": "CUSTOMER_SERVICE",
    "cham soc khach hang": "CUSTOMER_SERVICE",
    "chăm sóc khách hàng": "CUSTOMER_SERVICE",
    "nhan vien cham soc khach hang": "CUSTOMER_SERVICE",
    "nhân viên chăm sóc khách hàng": "CUSTOMER_SERVICE",
    "chuyen vien cham soc khach hang": "CUSTOMER_SERVICE",
    "chuyên viên chăm sóc khách hàng": "CUSTOMER_SERVICE",
    "cskh": "CUSTOMER_SERVICE",
    "customer support": "CUSTOMER_SERVICE",
    # Marketing
    "digital marketing": "DIGITAL_MARKETING",
    "chuyen vien digital marketing": "DIGITAL_MARKETING",
    "chuyên viên digital marketing": "DIGITAL_MARKETING",
    "nhan vien digital marketing": "DIGITAL_MARKETING",
    "nhân viên digital marketing": "DIGITAL_MARKETING",
    "performance marketing": "DIGITAL_MARKETING",
    "content marketing": "CONTENT_MARKETING",
    "chuyen vien content marketing": "CONTENT_MARKETING",
    "chuyên viên content marketing": "CONTENT_MARKETING",
    "nhan vien content": "CONTENT_MARKETING",
    "nhân viên content": "CONTENT_MARKETING",
    "nhan vien content marketing": "CONTENT_MARKETING",
    "nhân viên content marketing": "CONTENT_MARKETING",
    "content creator": "CONTENT_MARKETING",
    "content writer": "CONTENT_MARKETING",
    "copywriter": "CONTENT_MARKETING",
    "seo specialist": "SEO_SPECIALIST",
    "chuyen vien seo": "SEO_SPECIALIST",
    "chuyên viên seo": "SEO_SPECIALIST",
    "nhan vien seo": "SEO_SPECIALIST",
    "nhân viên seo": "SEO_SPECIALIST",
    "social media": "SOCIAL_MEDIA",
    "social media specialist": "SOCIAL_MEDIA",
    "chuyen vien social media": "SOCIAL_MEDIA",
    "chuyên viên social media": "SOCIAL_MEDIA",
    "quan tri fanpage": "SOCIAL_MEDIA",
    "quản trị fanpage": "SOCIAL_MEDIA",
    # Accounting / Finance
    "accountant": "ACCOUNTANT",
    "ke toan vien": "ACCOUNTANT",
    "kế toán viên": "ACCOUNTANT",
    "nhan vien ke toan": "ACCOUNTANT",
    "nhân viên kế toán": "ACCOUNTANT",
    "ke toan tong hop": "ACCOUNTANT",
    "kế toán tổng hợp": "ACCOUNTANT",
    "ke toan thue": "ACCOUNTANT",
    "kế toán thuế": "ACCOUNTANT",
    "ke toan noi bo": "ACCOUNTANT",
    "kế toán nội bộ": "ACCOUNTANT",
    "auditor": "AUDITOR",
    "kiem toan vien": "AUDITOR",
    "kiểm toán viên": "AUDITOR",
    "nhan vien kiem toan": "AUDITOR",
    "nhân viên kiểm toán": "AUDITOR",
    "financial analyst": "FINANCIAL_ANALYST",
    "chuyen vien phan tich tai chinh": "FINANCIAL_ANALYST",
    "chuyên viên phân tích tài chính": "FINANCIAL_ANALYST",
    # HR / Admin
    "recruiter": "RECRUITER",
    "chuyen vien tuyen dung": "RECRUITER",
    "chuyên viên tuyển dụng": "RECRUITER",
    "nhan vien tuyen dung": "RECRUITER",
    "nhân viên tuyển dụng": "RECRUITER",
    "talent acquisition": "RECRUITER",
    "headhunter": "RECRUITER",
    "hr generalist": "HR_GENERALIST",
    "nhan su tong hop": "HR_GENERALIST",
    "nhân sự tổng hợp": "HR_GENERALIST",
    "chuyen vien nhan su tong hop": "HR_GENERALIST",
    "chuyên viên nhân sự tổng hợp": "HR_GENERALIST",
    "chuyen vien nhan su": "HR_GENERALIST",
    "chuyên viên nhân sự": "HR_GENERALIST",
    "nhan vien nhan su": "HR_GENERALIST",
    "nhân viên nhân sự": "HR_GENERALIST",
    "admin staff": "ADMIN_STAFF",
    "nhan vien hanh chinh": "ADMIN_STAFF",
    "nhân viên hành chính": "ADMIN_STAFF",
    "chuyen vien hanh chinh": "ADMIN_STAFF",
    "chuyên viên hành chính": "ADMIN_STAFF",
    "hanh chinh van phong": "ADMIN_STAFF",
    "hành chính văn phòng": "ADMIN_STAFF",
    "compensation benefits": "COMPENSATION_BENEFITS",
    "chuyen vien c&b": "COMPENSATION_BENEFITS",
    "chuyên viên c&b": "COMPENSATION_BENEFITS",
    "chuyen vien c b": "COMPENSATION_BENEFITS",
    "chuyên viên c b": "COMPENSATION_BENEFITS",
    "c&b specialist": "COMPENSATION_BENEFITS",
    # Logistics / Supply Chain
    "logistics staff": "LOGISTICS_STAFF",
    "nhan vien logistics": "LOGISTICS_STAFF",
    "nhân viên logistics": "LOGISTICS_STAFF",
    "chuyen vien logistics": "LOGISTICS_STAFF",
    "chuyên viên logistics": "LOGISTICS_STAFF",
    "nhan vien kho": "LOGISTICS_STAFF",
    "nhân viên kho": "LOGISTICS_STAFF",
    "nhan vien xuat nhap khau": "LOGISTICS_STAFF",
    "nhân viên xuất nhập khẩu": "LOGISTICS_STAFF",
    "purchasing staff": "PURCHASING",
    "nhan vien thu mua": "PURCHASING",
    "nhân viên thu mua": "PURCHASING",
    "chuyen vien thu mua": "PURCHASING",
    "chuyên viên thu mua": "PURCHASING",
    "supply chain specialist": "SUPPLY_CHAIN",
    "chuyen vien chuoi cung ung": "SUPPLY_CHAIN",
    "chuyên viên chuỗi cung ứng": "SUPPLY_CHAIN",
    # Engineering
    "electrical engineer": "ELECTRICAL_ENGINEER",
    "ky su dien": "ELECTRICAL_ENGINEER",
    "kỹ sư điện": "ELECTRICAL_ENGINEER",
    "ky su co dien": "ELECTRICAL_ENGINEER",
    "kỹ sư cơ điện": "ELECTRICAL_ENGINEER",
    "mechanical engineer": "MECHANICAL_ENGINEER",
    "ky su co khi": "MECHANICAL_ENGINEER",
    "kỹ sư cơ khí": "MECHANICAL_ENGINEER",
    "automation engineer": "AUTOMATION_ENGINEER",
    "ky su tu dong hoa": "AUTOMATION_ENGINEER",
    "kỹ sư tự động hóa": "AUTOMATION_ENGINEER",
    # Design / Creative
    "ui ux designer": "UI_UX_DESIGNER",
    "ui/ux designer": "UI_UX_DESIGNER",
    "thiet ke ui ux": "UI_UX_DESIGNER",
    "thiết kế ui/ux": "UI_UX_DESIGNER",
    "thiết kế ui ux": "UI_UX_DESIGNER",
    "graphic designer": "GRAPHIC_DESIGNER",
    "thiet ke do hoa": "GRAPHIC_DESIGNER",
    "thiết kế đồ họa": "GRAPHIC_DESIGNER",
    "nhan vien thiet ke do hoa": "GRAPHIC_DESIGNER",
    "nhân viên thiết kế đồ họa": "GRAPHIC_DESIGNER",
}


# Common level / seniority prefixes and suffixes to strip during normalization
_LEVEL_SENIORITY_TERMS: list[str] = [
    "thực tập sinh", "thuc tap sinh", "internship", "intern",
    "mới tốt nghiệp", "moi tot nghiep", "fresher",
    "junior",
    "chuyên viên cao cấp", "chuyen vien cao cap", "senior",
    "trưởng nhóm", "truong nhom", "lead",
    "quản lý", "quan ly", "manager",
    "giám đốc", "giam doc", "director",
    "lãnh đạo", "lanh dao", "executive",
]

# Common recruitment lead-in prefixes
_LEAD_IN_PREFIXES: list[str] = [
    "tuyển gấp", "tuyen gap",
    "tuyển dụng", "tuyen dung",
    "cần tuyển", "can tuyen",
    "tìm việc", "tim viec",
    "tuyển", "tuyen",
]


def normalize_title_text(raw_title: str) -> str:
    """Normalize raw job title for controlled exact dictionary lookup."""
    if not raw_title:
        return ""
    text = raw_title.strip().lower()

    # 1. Remove bracketed/parenthetical annotations: [HN], (Hà Nội), (Lương 15M), etc.
    text = re.sub(r"\[.*?\]|\(.*?\)", " ", text)

    # 2. Strip punctuation symbols (except & which may be part of C&B)
    text = re.sub(r"[,;:\-_|/\\#*!+]+", " ", text)

    # 3. Normalize whitespace
    text = " ".join(text.split()).strip()

    # 4. Remove recruitment lead-in prefixes (e.g. "tuyển dụng lập trình viên...")
    for prefix in _LEAD_IN_PREFIXES:
        if text.startswith(prefix + " "):
            text = text[len(prefix) + 1 :].strip()
            break

    return text


def strip_seniority_tokens(normalized: str) -> str:
    """Optional pass to strip leading/trailing seniority tokens for core role lookup."""
    tokens = normalized.split()
    if not tokens:
        return ""

    # Check multi-word seniority terms first
    result = normalized
    for term in _LEVEL_SENIORITY_TERMS:
        # Match as whole prefix
        if result == term:
            # If the entire title is just a seniority term (e.g. "Thực tập sinh"), keep it
            return result
        if result.startswith(term + " "):
            result = result[len(term) + 1 :].strip()
        elif result.endswith(" " + term):
            result = result[: -len(term) - 1].strip()

    return result.strip()


class JobTaxonomyBackfillService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def _load_taxonomy_cache(self) -> tuple[dict[str, CVIndustryGroup], dict[str, CVJobPosition]]:
        industries = (
            self.db.query(CVIndustryGroup)
            .options(selectinload(CVIndustryGroup.positions))
            .filter(CVIndustryGroup.is_active.is_(True))
            .all()
        )
        positions = (
            self.db.query(CVJobPosition)
            .options(
                selectinload(CVJobPosition.industry_groups),
                selectinload(CVJobPosition.allowed_level_assignments),
            )
            .filter(CVJobPosition.is_active.is_(True))
            .all()
        )
        ind_map = {ind.code: ind for ind in industries}
        pos_map = {pos.code: pos for pos in positions}
        return ind_map, pos_map

    def classify_job(
        self,
        job: Job,
        ind_map: dict[str, CVIndustryGroup],
        pos_map: dict[str, CVJobPosition],
    ) -> JobBackfillDecision:
        # 1. Check if job is already fully mapped
        if job.industry_group_id is not None and job.job_position_id is not None:
            return JobBackfillDecision(
                job_id=job.id,
                title=job.title,
                classification=BackfillClassification.ALREADY_MAPPED,
                target_industry_group_id=job.industry_group_id,
                target_job_position_id=job.job_position_id,
                reason="Tin tuyển dụng đã có đầy đủ industry_group_id và job_position_id.",
            )

        # 2. Resolve target position using controlled exact/normalized dictionary
        norm_title = normalize_title_text(job.title)
        stripped_title = strip_seniority_tokens(norm_title)

        candidate_codes: set[str] = set()

        # Check full normalized title
        if norm_title in CONTROLLED_TITLE_ALIASES:
            candidate_codes.add(CONTROLLED_TITLE_ALIASES[norm_title])

        # Check stripped title
        if stripped_title and stripped_title in CONTROLLED_TITLE_ALIASES:
            candidate_codes.add(CONTROLLED_TITLE_ALIASES[stripped_title])

        # Check exact match with known position display_names or codes
        for code, pos in pos_map.items():
            pos_name_norm = normalize_title_text(pos.display_name)
            if norm_title == pos_name_norm or stripped_title == pos_name_norm:
                candidate_codes.add(code)
            if norm_title == code.lower() or stripped_title == code.lower():
                candidate_codes.add(code)

        # 3. Check for ambiguous mapping (multiple positions match)
        if len(candidate_codes) > 1:
            return JobBackfillDecision(
                job_id=job.id,
                title=job.title,
                classification=BackfillClassification.NEEDS_REVIEW,
                candidate_positions=sorted(candidate_codes),
                reason=f"Tiêu đề khớp với nhiều vị trí chuyên môn: {', '.join(sorted(candidate_codes))}.",
            )

        # 4. Check for unmapped title
        if len(candidate_codes) == 0:
            return JobBackfillDecision(
                job_id=job.id,
                title=job.title,
                classification=BackfillClassification.UNMAPPED,
                reason="Không tìm thấy vị trí chuyên môn tương ứng trong bảng alias kiểm soát.",
            )

        matched_pos_code = next(iter(candidate_codes))
        matched_pos = pos_map.get(matched_pos_code)
        if matched_pos is None:
            return JobBackfillDecision(
                job_id=job.id,
                title=job.title,
                classification=BackfillClassification.UNMAPPED,
                reason=f"Mã vị trí '{matched_pos_code}' không tồn tại hoặc đã tạm ẩn.",
            )

        # 5. Resolve industry group
        target_industry_id = job.industry_group_id
        target_industry_code: str | None = None

        if target_industry_id is not None:
            # Job already had an industry group; verify position belongs to it
            ind_ids = {g.id for g in matched_pos.industry_groups}
            if target_industry_id not in ind_ids:
                return JobBackfillDecision(
                    job_id=job.id,
                    title=job.title,
                    classification=BackfillClassification.NEEDS_REVIEW,
                    candidate_positions=[matched_pos_code],
                    reason="Vị trí tìm thấy không thuộc nhóm ngành đã có sẵn trên tin tuyển dụng.",
                )
        else:
            # Try to map from legacy job.industry enum
            mapped_group_code: str | None = None
            if job.industry is not None:
                mapped_group_code = LEGACY_INDUSTRY_TO_GROUP_CODE.get(job.industry)

            pos_industry_codes = [g.code for g in matched_pos.industry_groups if g.is_active]

            if mapped_group_code:
                if mapped_group_code in pos_industry_codes:
                    target_industry_code = mapped_group_code
                    target_industry_id = ind_map[mapped_group_code].id
                else:
                    return JobBackfillDecision(
                        job_id=job.id,
                        title=job.title,
                        classification=BackfillClassification.NEEDS_REVIEW,
                        candidate_positions=[matched_pos_code],
                        reason=(
                            f"Nhóm ngành từ industry cũ ({mapped_group_code}) không khớp với "
                            f"nhóm ngành của vị trí ({', '.join(pos_industry_codes)})."
                        ),
                    )
            elif len(pos_industry_codes) == 1:
                # Unambiguous: position belongs to exactly one industry group
                target_industry_code = pos_industry_codes[0]
                target_industry_id = ind_map[target_industry_code].id
            else:
                # Position belongs to multiple industry groups and job has no legacy industry
                return JobBackfillDecision(
                    job_id=job.id,
                    title=job.title,
                    classification=BackfillClassification.NEEDS_REVIEW,
                    candidate_positions=[matched_pos_code],
                    reason=(
                        f"Vị trí '{matched_pos_code}' thuộc nhiều nhóm ngành ({', '.join(pos_industry_codes)}) "
                        f"và tin tuyển dụng không có ngành cũ để phân định."
                    ),
                )

        # 6. Verify Position-Level Policy compliance (if position has policy and job has level)
        if matched_pos.allowed_levels and job.level is not None:
            if job.level not in matched_pos.allowed_levels:
                return JobBackfillDecision(
                    job_id=job.id,
                    title=job.title,
                    classification=BackfillClassification.NEEDS_REVIEW,
                    candidate_positions=[matched_pos_code],
                    reason=(
                        f"Cấp bậc của tin ({job.level.value}) không nằm trong danh sách cấp bậc cho phép "
                        f"của vị trí ({', '.join(l.value for l in matched_pos.allowed_levels)})."
                    ),
                )

        # 7. Successful CONFIRMED match!
        return JobBackfillDecision(
            job_id=job.id,
            title=job.title,
            classification=BackfillClassification.CONFIRMED,
            target_industry_group_id=target_industry_id,
            target_job_position_id=matched_pos.id,
            target_industry_code=target_industry_code,
            target_position_code=matched_pos_code,
            reason=f"Ánh xạ xác định chính xác vào vị trí {matched_pos_code}.",
        )

    def run_backfill(
        self,
        *,
        apply: bool = False,
        limit: int | None = None,
        batch_size: int = 100,
    ) -> BackfillSummaryReport:
        ind_map, pos_map = self._load_taxonomy_cache()

        query = self.db.query(Job).order_by(Job.created_at.asc())
        if limit:
            query = query.limit(limit)

        total_jobs = query.count() if not limit else min(query.count(), limit)
        jobs = query.all()

        report = BackfillSummaryReport(
            total_jobs=total_jobs,
            is_dry_run=not apply,
        )

        to_update: list[tuple[Job, JobBackfillDecision]] = []

        for job in jobs:
            decision = self.classify_job(job, ind_map, pos_map)
            if decision.classification == BackfillClassification.ALREADY_MAPPED:
                report.already_mapped += 1
            elif decision.classification == BackfillClassification.CONFIRMED:
                report.confirmed += 1
                to_update.append((job, decision))
                report.confirmed_items.append({
                    "job_id": str(job.id),
                    "title": job.title,
                    "target_industry_code": decision.target_industry_code,
                    "target_position_code": decision.target_position_code,
                })
            elif decision.classification == BackfillClassification.NEEDS_REVIEW:
                report.needs_review += 1
                report.needs_review_items.append({
                    "job_id": str(job.id),
                    "title": job.title,
                    "candidate_positions": decision.candidate_positions,
                    "reason": decision.reason,
                })
            elif decision.classification == BackfillClassification.UNMAPPED:
                report.unmapped += 1

        if apply and to_update:
            for job, decision in to_update:
                if job.industry_group_id is None and decision.target_industry_group_id is not None:
                    job.industry_group_id = decision.target_industry_group_id
                if job.job_position_id is None and decision.target_job_position_id is not None:
                    job.job_position_id = decision.target_job_position_id

            self.db.commit()
            report.applied_count = len(to_update)
        else:
            # Dry run: strictly no changes committed
            self.db.rollback()

        return report

    @staticmethod
    def format_report(report: BackfillSummaryReport, verbose: bool = False) -> str:
        mode_str = "APPLY (Ghi dữ liệu)" if not report.is_dry_run else "DRY-RUN (Kiểm tra, không ghi)"
        lines = [
            "=" * 60,
            f"BÁO CÁO BACKFILL TAXONOMY VIỆC LÀM - CHẾ ĐỘ: {mode_str}",
            "=" * 60,
            f"Tổng số tin tuyển dụng duyệt qua : {report.total_jobs}",
            f"  - ALREADY_MAPPED (Đã có taxonomy) : {report.already_mapped}",
            f"  - CONFIRMED (Khớp xác định)        : {report.confirmed}",
            f"  - NEEDS_REVIEW (Cần xem xét)       : {report.needs_review}",
            f"  - UNMAPPED (Chưa ánh xạ được)     : {report.unmapped}",
            "-" * 60,
        ]
        if not report.is_dry_run:
            lines.append(f"Số tin đã được cập nhật thành công : {report.applied_count}")
        else:
            lines.append("LƯU Ý: Chạy ở chế độ DRY-RUN, không có dữ liệu nào bị thay đổi trong database.")

        if report.needs_review_items:
            lines.append("-" * 60)
            lines.append(f"DANH SÁCH TIN CẦN XEM XÉT ({len(report.needs_review_items)} tin):")
            for item in report.needs_review_items[:50 if not verbose else None]:
                cands = ", ".join(item["candidate_positions"]) if item["candidate_positions"] else "None"
                lines.append(f"  [ID: {item['job_id']}] Tiêu đề: \"{item['title']}\"")
                lines.append(f"    Gợi ý: [{cands}] | Lý do: {item['reason']}")
            if len(report.needs_review_items) > 50 and not verbose:
                lines.append(f"  ... và còn {len(report.needs_review_items) - 50} tin khác (dùng --verbose để xem hết).")

        lines.append("=" * 60)
        return "\n".join(lines)
