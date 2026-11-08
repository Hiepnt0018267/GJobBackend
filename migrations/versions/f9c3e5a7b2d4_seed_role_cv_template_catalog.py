"""seed 426 role-specific CV templates

Revision ID: f9c3e5a7b2d4
Revises: f8b2d4e6a1c3
Create Date: 2026-10-31
"""

from collections.abc import Sequence
import json
import uuid

import sqlalchemy as sa
from alembic import op


revision: str = "f9c3e5a7b2d4"
down_revision: str | None = "f8b2d4e6a1c3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# This is the user-approved product catalog. Keep the source labels verbatim;
# stable database codes are generated separately and never shown to candidates.
CATALOG_TEXT = """
1. Kinh doanh / Bán hàng
- Nhân viên kinh doanh (Sales Executive)
- Nhân viên bán hàng / Bán lẻ
- Nhân viên Telesales / Bán hàng qua điện thoại
- Nhân viên tư vấn (Sales Consultant)
- Sales Admin / Sales Support / Sales Associate
- Phát triển kinh doanh (Business Development - BDM / BDE)
- Quản lý kinh doanh (Sales Manager / Sales Leader)
- Giám đốc kinh doanh (Sales Director)
- Quản lý khách hàng trọng điểm (Account Manager / Key Account)
- Kinh doanh quốc tế (International Sales)
- Kỹ sư bán hàng (Sales Engineer)
- Sales Bất động sản / Sales Bảo hiểm
2. Marketing / Truyền thông / Quảng cáo
- Chuyên viên Marketing tổng hợp (Marketing Executive)
- Digital Marketing Executive
- Content Creator / Content Marketing / Copywriter
- Nhân viên chạy Ads (Performance Marketing / Paid Ads)
- Chuyên viên SEO (SEO Executive / SEO Leader)
- Social Media Executive / Quản trị mạng xã hội
- Quản trị thương hiệu (Brand Marketing / Brand Manager)
- Quan hệ công chúng (PR Executive)
- Tổ chức sự kiện (Event Executive / Event Marketing)
- Nghiên cứu thị trường (Market Research)
- Marketing Manager / Marketing Leader
3. Công nghệ Thông tin (IT / Phần mềm)
- Frontend Developer
- Backend Developer
- Fullstack Developer
- Mobile Developer (Android / iOS / Flutter)
- Tester / QA / QC Engineer (Kiểm thử phần mềm)
- Data Analyst / Data Scientist
- Data Engineer
- AI / Machine Learning Engineer
- DevOps Engineer / System Engineer
- Business Analyst (BA)
- Product Manager / Project Manager (PM)
- IT Helpdesk / IT Support / Quản trị hệ thống
- Chuyên viên An toàn thông tin (Cybersecurity / IT Security)
- Lập trình nhúng (Embedded Software Engineer)
4. Nhân sự / Hành chính / Pháp chế
- Chuyên viên Tuyển dụng (Recruiter / Talent Acquisition)
- Chuyên viên C&B (Lương & Phúc lợi)
- Nhân viên Hành chính nhân sự (HR Admin)
- Nhân sự tổng hợp (HR Generalist)
- Đối tác nhân sự chiến lược (HR Business Partner - HRBP)
- Chuyên viên Đào tạo & Phát triển (L&D Specialist)
- Truyền thông nội bộ (Internal Communications)
- Nhân viên Pháp chế (Legal Executive)
- Trợ lý / Thư ký ban giám đốc
- Lễ tân văn phòng / Lễ tân hành chính
- Trưởng phòng Nhân sự (HR Manager)
5. Kế toán / Kiểm toán / Thuế
- Kế toán tổng hợp
- Kế toán thuế
- Kế toán nội bộ
- Kế toán công nợ
- Kế toán kho / Kế toán vật tư
- Kế toán bán hàng / Kế toán thanh toán
- Kế toán trưởng (Chief Accountant)
- Trợ lý kiểm toán / Kiểm toán viên (Internal / External Auditor)
6. Tài chính / Ngân hàng / Bảo hiểm / Chứng khoán
- Chuyên viên Quan hệ khách hàng cá nhân (Retail RM)
- Chuyên viên Quan hệ khách hàng doanh nghiệp (Corporate RM)
- Giao dịch viên ngân hàng (Teller)
- Chuyên viên Thẩm định tín dụng / Quản lý rủi ro
- Chuyên viên Phân tích tài chính (Financial Analyst)
- Môi giới chứng khoán (Broker)
- Chuyên viên tư vấn bảo hiểm (Insurance Consultant)
7. Chăm sóc khách hàng / Vận hành (Customer Support / Operations)
- Nhân viên Chăm sóc khách hàng (Customer Service - CS)
- Nhân viên Tổng đài / Call Center
- Nhân viên Trực page / Tư vấn trực tuyến qua chat
- Chuyên viên Giám sát chất lượng dịch vụ (CS QA/QC)
- Chuyên viên Vận hành đơn hàng / Điều phối vận hành
8. Logistics / Thu mua / Kho bãi / Vận tải
- Nhân viên Chứng từ xuất nhập khẩu (Import-Export Staff)
- Nhân viên Thu mua (Purchasing / Procurement Executive)
- Nhân viên Kho / Thủ kho
- Nhân viên Điều phối giao nhận / Vận tải (Dispatcher / Logistics Ops)
- Nhân viên Logistics Sales
- Quản lý kho / Logistics Manager
9. Thiết kế / Sáng tạo nghệ thuật
- Graphic Designer (Thiết kế đồ họa)
- UI/UX Designer
- Video Editor / Motion Graphic / Dựng phim
- Photographer / Thợ chụp ảnh
- Thiết kế 3D / Diễn họa nội thất
- Thiết kế thời trang
10. Xây dựng / Kiến trúc / Bất động sản
- Kỹ sư xây dựng (Hiện trường / Giám sát thi công)
- Kỹ sư QS (Quantity Surveyor - Dự toán xây dựng)
- Kỹ sư cơ điện (MEP Engineer)
- Kiến trúc sư nội ngoại thất
- Kỹ sư kết cấu
- Chuyên viên Thẩm định dự án bất động sản
11. Sản xuất / Cơ khí / Kỹ thuật công nghiệp
- Kỹ sư cơ khí chế tạo máy
- Kỹ sư R&D cơ khí / sản phẩm
- Kỹ sư Tự động hóa / Kỹ sư Điện - Điện tử
- Nhân viên Quản lý chất lượng sản xuất (QA/QC Sản xuất)
- Kỹ sư An toàn lao động & Môi trường (HSE)
- Kế hoạch sản xuất (Production Planning)
- Quản đốc / Giám đốc xưởng sản xuất
12. Nhà hàng - Khách sạn / Du lịch / Dịch vụ F&B
- Quản lý nhà hàng / Trợ lý quản lý F&B
- Bếp trưởng / Bếp chính (Chef / Cook)
- Nhân viên Pha chế (Barista / Bartender)
- Lễ tân khách sạn / Concierge
- Quản lý buồng phòng / Nhân viên phòng khách sạn
- Hướng dẫn viên du lịch (Tour guide)
- Điều hành tour du lịch (Tour Operator)
13. Giáo dục / Đào tạo
- Giáo viên mầm non / tiểu học / THPT
- Giáo viên dạy tiếng Anh (IELTS/TOEIC/Giao tiếp)
- Giảng viên / Trợ giảng lớp học (Teaching Assistant)
- Nhân viên Tư vấn tuyển sinh khóa học
- Chuyên viên Nghiên cứu và Phát triển chương trình (Academic R&D)
14. Dược / Y tế / Sức khỏe / Công nghệ sinh học
- Trình dược viên (ETC / OTC)
- Dược sĩ lâm sàng / Dược sĩ đứng quầy bán thuốc
- Bác sĩ (Nhi khoa, Đa khoa, Răng Hàm Mặt,...)
- Điều dưỡng viên / Y tá
- Chuyên viên Nghiên cứu phát triển sản phẩm thuốc / Thực phẩm chức năng
- Kỹ thuật viên xét nghiệm y học
15. Biên phiên dịch / Ngôn ngữ
- Biên dịch viên tiếng Anh / Phiên dịch viên cabin
- Biên/Phiên dịch tiếng Trung
- Biên/Phiên dịch tiếng Nhật (N1, N2)
- Biên/Phiên dịch tiếng Hàn (Topik 5, 6)
16. Bán lẻ / Dịch vụ đời sống
- Cửa hàng trưởng (Store Manager)
- Thu ngân (Cashier)
- Nhân viên kiểm kê hàng hóa tại siêu thị
- Chuyên viên tư vấn làm đẹp / Mỹ phẩm / Spa
17. Báo chí / Truyền hình / Xuất bản
- Phóng viên / Nhà báo
- Biên tập viên bản tin / Xuất bản sách
- MC / Dẫn chương trình
- Kịch bản viên (Scriptwriter)
18. Năng lượng / Môi trường / Nông nghiệp
- Kỹ sư môi trường / Xử lý nước thải
- Kỹ sư Năng lượng tái tạo (Điện mặt trời, điện gió)
- Kỹ sư Nông nghiệp công nghệ cao / Chăn nuôi / Thú y
19. Tư vấn chuyên môn (Consultancy)
- Chuyên viên Tư vấn du học / Định cư
- Chuyên gia Tư vấn tái cấu trúc doanh nghiệp
- Tư vấn giải pháp phần mềm quản trị (ERP Consultant)
20. Điện tử / Điện lạnh / Viễn thông
- Kỹ sư Hạ tầng mạng / Kỹ thuật viễn thông
- Kỹ thuật viên điện lạnh dân dụng & công nghiệp
- Kỹ thuật viên sửa chữa phần cứng / thiết bị điện tử
21. Lao động phổ thông & Vận tải đường bộ
- Tài xế giao hàng / Shipper
- Tài xế lái xe tải / Xe nâng / Xe công trình
- Công nhân sản xuất / Lắp ráp linh kiện
- Nhân viên phục vụ bàn / Tạp vụ
22. Dành riêng cho đối tượng Học sinh / Sinh viên / Thực tập sinh
- Thực tập sinh Công nghệ thông tin (IT Intern)
- Thực tập sinh Marketing / Content / Design
- Thực tập sinh Kế toán / Kiểm toán
- Thực tập sinh Nhân sự (HR Intern)
- Thực tập sinh Xuất nhập khẩu / Logistics
- Sinh viên mới tốt nghiệp chưa có kinh nghiệm (Fresher)
"""


INDUSTRY_CODES = {
    1: "SALES_BUSINESS",
    2: "MARKETING",
    3: "IT_SOFTWARE",
    4: "HR_ADMIN",
    5: "ACCOUNTING_FINANCE",
    6: "FINANCE_BANKING_INSURANCE_SECURITIES",
    7: "CUSTOMER_SUPPORT_OPERATIONS",
    8: "LOGISTICS_SUPPLY_CHAIN",
    9: "DESIGN_CREATIVE",
    10: "CONSTRUCTION_ARCHITECTURE_REAL_ESTATE",
    11: "ENGINEERING",
    12: "HOSPITALITY_TOURISM_FNB",
    13: "EDUCATION_TRAINING",
    14: "HEALTHCARE_PHARMA_BIOTECH",
    15: "TRANSLATION_LANGUAGES",
    16: "RETAIL_LIFESTYLE_SERVICES",
    17: "MEDIA_PUBLISHING",
    18: "ENERGY_ENVIRONMENT_AGRICULTURE",
    19: "CONSULTANCY",
    20: "ELECTRONICS_TELECOM_REFRIGERATION",
    21: "GENERAL_LABOR_ROAD_TRANSPORT",
    22: "STUDENT_INTERN_FRESHER",
}


# Reuse established codes where the old taxonomy already represents the same role.
POSITION_CODE_OVERRIDES = {
    (1, 1): "SALES_EXECUTIVE",
    (1, 3): "TELESALES",
    (1, 6): "BUSINESS_DEVELOPMENT",
    (2, 2): "DIGITAL_MARKETING",
    (2, 3): "CONTENT_MARKETING",
    (2, 5): "SEO_SPECIALIST",
    (2, 6): "SOCIAL_MEDIA",
    (3, 1): "FRONTEND_DEVELOPER",
    (3, 2): "BACKEND_DEVELOPER",
    (3, 3): "FULLSTACK_DEVELOPER",
    (3, 5): "QA_ENGINEER",
    (3, 6): "DATA_ANALYST",
    (3, 10): "BUSINESS_ANALYST",
    (4, 1): "RECRUITER",
    (4, 2): "COMPENSATION_BENEFITS",
    (4, 3): "ADMIN_STAFF",
    (4, 4): "HR_GENERALIST",
    (5, 1): "ACCOUNTANT",
    (5, 8): "AUDITOR",
    (6, 5): "FINANCIAL_ANALYST",
    (7, 1): "CUSTOMER_SERVICE",
    (8, 1): "LOGISTICS_STAFF",
    (8, 2): "PURCHASING",
    (8, 4): "SUPPLY_CHAIN",
    (9, 1): "GRAPHIC_DESIGNER",
    (9, 2): "UI_UX_DESIGNER",
    (11, 1): "MECHANICAL_ENGINEER",
    (11, 3): "AUTOMATION_ENGINEER",
    (20, 1): "ELECTRICAL_ENGINEER",
}


# These reused positions gain one additional industry relationship in this
# catalog; the original relationships from the earlier taxonomy stay intact.
ADDED_OVERRIDE_LINKS = (
    ("FINANCIAL_ANALYST", 6),
    ("CUSTOMER_SERVICE", 7),
    ("ELECTRICAL_ENGINEER", 20),
)


# Cleanup compatibility for development databases that briefly ran an earlier
# draft of this migration before the three legacy codes above were reused.
SUPERSEDED_POSITION_CODES = (
    "ROLE_G08_P01",
    "ROLE_G08_P04",
    "ROLE_G20_P01",
)


EXISTING_INDUSTRY_NAMES = {
    "SALES_BUSINESS": "Kinh doanh / Bán hàng",
    "MARKETING": "Marketing",
    "IT_SOFTWARE": "Công nghệ thông tin / Phần mềm",
    "HR_ADMIN": "Nhân sự / Hành chính",
    "ACCOUNTING_FINANCE": "Kế toán / Tài chính",
    "LOGISTICS_SUPPLY_CHAIN": "Logistics / Chuỗi cung ứng",
    "DESIGN_CREATIVE": "Thiết kế / Sáng tạo",
    "ENGINEERING": "Kỹ thuật",
}


EXISTING_POSITION_NAMES = {
    "SALES_EXECUTIVE": "Nhân viên kinh doanh",
    "TELESALES": "Nhân viên Telesales",
    "BUSINESS_DEVELOPMENT": "Phát triển kinh doanh",
    "DIGITAL_MARKETING": "Digital Marketing",
    "CONTENT_MARKETING": "Content Marketing",
    "SEO_SPECIALIST": "Chuyên viên SEO",
    "SOCIAL_MEDIA": "Chuyên viên Social Media",
    "FRONTEND_DEVELOPER": "Lập trình viên Frontend",
    "BACKEND_DEVELOPER": "Lập trình viên Backend",
    "FULLSTACK_DEVELOPER": "Lập trình viên Full-stack",
    "QA_ENGINEER": "Kỹ sư kiểm thử",
    "DATA_ANALYST": "Chuyên viên phân tích dữ liệu",
    "BUSINESS_ANALYST": "Chuyên viên phân tích nghiệp vụ",
    "RECRUITER": "Chuyên viên tuyển dụng",
    "COMPENSATION_BENEFITS": "Chuyên viên C&B",
    "ADMIN_STAFF": "Nhân viên hành chính",
    "HR_GENERALIST": "Chuyên viên nhân sự tổng hợp",
    "ACCOUNTANT": "Kế toán viên",
    "AUDITOR": "Kiểm toán viên",
    "FINANCIAL_ANALYST": "Chuyên viên phân tích tài chính",
    "CUSTOMER_SERVICE": "Chăm sóc khách hàng",
    "LOGISTICS_STAFF": "Nhân viên Logistics",
    "PURCHASING": "Nhân viên thu mua",
    "SUPPLY_CHAIN": "Chuyên viên chuỗi cung ứng",
    "GRAPHIC_DESIGNER": "Thiết kế đồ họa",
    "UI_UX_DESIGNER": "Thiết kế UI/UX",
    "MECHANICAL_ENGINEER": "Kỹ sư cơ khí",
    "AUTOMATION_ENGINEER": "Kỹ sư tự động hóa",
    "ELECTRICAL_ENGINEER": "Kỹ sư điện",
}


VARIANTS = (
    ("SIMPLE", "Đơn giản", "MINIMAL", ("SIMPLE_SINGLE_COLUMN", "FIGMA_CLEAN_SIDEBAR", "FIGMA_MONOCHROME_PORTRAIT")),
    ("IMPRESSIVE", "Ấn tượng", "CREATIVE", ("CREATIVE_DARK_COLUMNS", "FIGMA_PURPLE_PROFILE", "FIGMA_EDITORIAL_PORTRAIT")),
    ("PROFESSIONAL", "Chuyên nghiệp", "PROFESSIONAL", ("PROFESSIONAL_SIDEBAR", "PROFESSIONAL_CLEAN_RIGHT_SIDEBAR", "FIGMA_A4_PROFILE_TIMELINE")),
)


INDUSTRY_PALETTES = {
    1: ("#0F766E", "#134E4A"), 2: ("#BE185D", "#831843"), 3: ("#2563EB", "#1E3A8A"),
    4: ("#7C3AED", "#4C1D95"), 5: ("#334155", "#0F172A"), 6: ("#0369A1", "#0C4A6E"),
    7: ("#0891B2", "#164E63"), 8: ("#B45309", "#78350F"), 9: ("#DB2777", "#701A75"),
    10: ("#475569", "#1E293B"), 11: ("#1D4ED8", "#172554"), 12: ("#C2410C", "#7C2D12"),
    13: ("#4F46E5", "#312E81"), 14: ("#047857", "#064E3B"), 15: ("#6D28D9", "#3B0764"),
    16: ("#C026D3", "#701A75"), 17: ("#DC2626", "#7F1D1D"), 18: ("#15803D", "#14532D"),
    19: ("#4338CA", "#312E81"), 20: ("#0284C7", "#0C4A6E"), 21: ("#57534E", "#292524"),
    22: ("#0D9488", "#134E4A"),
}


LAYOUT_LABELS = {
    "SIMPLE_SINGLE_COLUMN": "một cột rõ ràng",
    "FIGMA_CLEAN_SIDEBAR": "sidebar tối giản",
    "FIGMA_MONOCHROME_PORTRAIT": "chân dung đơn sắc",
    "CREATIVE_DARK_COLUMNS": "hai cột tương phản",
    "FIGMA_PURPLE_PROFILE": "hồ sơ sáng tạo",
    "FIGMA_EDITORIAL_PORTRAIT": "chân dung biên tập",
    "PROFESSIONAL_SIDEBAR": "sidebar chuyên nghiệp",
    "PROFESSIONAL_CLEAN_RIGHT_SIDEBAR": "sidebar phải gọn gàng",
    "FIGMA_A4_PROFILE_TIMELINE": "timeline A4 chuyên nghiệp",
}


DEFAULT_VISIBILITY = {
    "summary": True,
    "experience": True,
    "education": True,
    "skills": True,
    "projects": True,
    "certificates": True,
    "languages": True,
}


def _theme(primary: str, secondary: str, *, heading: str = "MINIMAL") -> dict:
    return {
        "primary_color": primary,
        "secondary_color": secondary,
        "font_family": "INTER",
        "font_scale": "NORMAL",
        "section_spacing": "COMPACT",
        "line_spacing": "NORMAL",
        "heading_style": heading,
        "default_section_visibility": dict(DEFAULT_VISIBILITY),
    }


LAYOUT_DEFAULT_THEMES = {
    "SIMPLE_SINGLE_COLUMN": _theme("#334155", "#64748B", heading="UNDERLINE"),
    "FIGMA_CLEAN_SIDEBAR": _theme("#27272A", "#71717A", heading="UNDERLINE"),
    "FIGMA_MONOCHROME_PORTRAIT": _theme("#F8FAFC", "#27272A", heading="SOLID"),
    "CREATIVE_DARK_COLUMNS": _theme("#F59E0B", "#0F172A"),
    "FIGMA_PURPLE_PROFILE": _theme("#E11D48", "#7C3AED", heading="SOLID"),
    "FIGMA_EDITORIAL_PORTRAIT": _theme("#F0DDD4", "#231F20"),
    "PROFESSIONAL_SIDEBAR": _theme("#0F766E", "#134E4A", heading="SOLID"),
    "PROFESSIONAL_CLEAN_RIGHT_SIDEBAR": _theme("#1E3A5F", "#475569", heading="UNDERLINE"),
    "FIGMA_A4_PROFILE_TIMELINE": _theme("#73CBE8", "#334155"),
}


def _stable_id(kind: str, code: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"gjob:cv-template:{kind}:{code}")


def _template_id(group_number: int, position_number: int, variant_code: str) -> uuid.UUID:
    return uuid.uuid5(
        uuid.NAMESPACE_URL,
        f"gjob:cv-role-template:{group_number:02d}:{position_number:02d}:{variant_code}",
    )


def _parse_catalog() -> list[tuple[int, str, list[str]]]:
    groups: list[tuple[int, str, list[str]]] = []
    current: tuple[int, str, list[str]] | None = None
    for raw_line in CATALOG_TEXT.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line[0].isdigit() and ". " in line:
            number_text, name = line.split(". ", 1)
            current = (int(number_text), name, [])
            groups.append(current)
        elif line.startswith("- ") and current is not None:
            current[2].append(line[2:].strip())
        else:
            raise RuntimeError(f"Invalid CV role catalog line: {line}")
    if len(groups) != 22 or sum(len(roles) for _, _, roles in groups) != 142:
        raise RuntimeError("CV role catalog must contain exactly 22 industries and 142 positions")
    return groups


def _position_code(group_number: int, position_number: int) -> str:
    return POSITION_CODE_OVERRIDES.get(
        (group_number, position_number),
        f"ROLE_G{group_number:02d}_P{position_number:02d}",
    )


def _experience_levels(group_number: int, role: str) -> tuple[str, ...]:
    lowered = role.casefold()
    if group_number == 22 or "thực tập" in lowered or "sinh viên" in lowered:
        return ("STUDENT", "FRESHER")
    leadership_terms = ("quản lý", "giám đốc", "trưởng", "quản đốc", "chuyên gia")
    if any(term in lowered for term in leadership_terms):
        return ("EXPERIENCED",)
    return ("FRESHER", "JUNIOR", "EXPERIENCED")


def _catalog_template_ids() -> list[uuid.UUID]:
    return [
        _template_id(group_number, position_number, variant_code)
        for group_number, _, roles in _parse_catalog()
        for position_number, _ in enumerate(roles, start=1)
        for variant_code, _, _, _ in VARIANTS
    ]


def upgrade() -> None:
    bind = op.get_bind()
    catalog = _parse_catalog()
    layout_assets: dict[str, dict] = {}
    for row in bind.execute(sa.text(
        "SELECT layout_key::text AS layout_key, theme_config, thumbnail_url "
        "FROM cv_templates WHERE is_deleted = false ORDER BY sort_order, id"
    )).mappings():
        layout_assets.setdefault(row["layout_key"], dict(row))
    required_layouts = {layout for _, _, _, layouts in VARIANTS for layout in layouts}
    for layout_key in required_layouts:
        layout_assets.setdefault(layout_key, {
            "layout_key": layout_key,
            "theme_config": LAYOUT_DEFAULT_THEMES[layout_key],
            "thumbnail_url": None,
        })

    for group_number, group_name, roles in catalog:
        industry_code = INDUSTRY_CODES[group_number]
        industry_id = _stable_id("industry", industry_code)
        bind.execute(sa.text(
            "INSERT INTO cv_industry_groups (id, code, display_name) VALUES (:id, :code, :name) "
            "ON CONFLICT (code) DO UPDATE SET display_name = EXCLUDED.display_name"
        ), {"id": industry_id, "code": industry_code, "name": group_name})

        for position_number, role in enumerate(roles, start=1):
            position_code = _position_code(group_number, position_number)
            position_id = _stable_id("position", position_code)
            bind.execute(sa.text(
                "INSERT INTO cv_job_positions (id, code, display_name) VALUES (:id, :code, :name) "
                "ON CONFLICT (code) DO UPDATE SET display_name = EXCLUDED.display_name"
            ), {"id": position_id, "code": position_code, "name": role})
            bind.execute(sa.text(
                "INSERT INTO cv_job_position_industries (job_position_id, industry_group_id) "
                "VALUES (:position_id, :industry_id) ON CONFLICT DO NOTHING"
            ), {"position_id": position_id, "industry_id": industry_id})

            for variant_index, (variant_code, variant_label, stored_style, layouts) in enumerate(VARIANTS):
                layout_key = layouts[(group_number + position_number - 2) % len(layouts)]
                base_theme = dict(layout_assets[layout_key]["theme_config"])
                primary, secondary = INDUSTRY_PALETTES[group_number]
                if layout_key == "FIGMA_EDITORIAL_PORTRAIT":
                    primary, secondary = "#F0DDD4", "#231F20"
                base_theme.update({"primary_color": primary, "secondary_color": secondary})
                template_id = _template_id(group_number, position_number, variant_code)
                template_code = f"ROLE_G{group_number:02d}_P{position_number:02d}_{variant_code}"
                bind.execute(sa.text(
                    "INSERT INTO cv_templates "
                    "(id, code, name, description, layout_key, theme_config, thumbnail_url, "
                    "is_active, is_deleted, is_featured, sort_order, created_at, updated_at) "
                    "VALUES (:id, :code, :name, :description, CAST(:layout_key AS cvtemplatelayoutkey), "
                    "CAST(:theme_config AS jsonb), :thumbnail_url, true, false, false, :sort_order, now(), now())"
                ), {
                    "id": template_id,
                    "code": template_code,
                    "name": f"CV {role} – {variant_label}",
                    "description": (
                        f"Mẫu CV {variant_label.lower()} dành cho {role}, "
                        f"sử dụng bố cục {LAYOUT_LABELS[layout_key]} và màu sắc phù hợp nhóm {group_name}."
                    ),
                    "layout_key": layout_key,
                    "theme_config": json.dumps(base_theme, ensure_ascii=False),
                    "thumbnail_url": layout_assets[layout_key]["thumbnail_url"],
                    "sort_order": 1000 + group_number * 1000 + position_number * 10 + variant_index,
                })
                bind.execute(sa.text(
                    "INSERT INTO cv_template_industries (template_id, industry_group_id) "
                    "VALUES (:template_id, :industry_id)"
                ), {"template_id": template_id, "industry_id": industry_id})
                bind.execute(sa.text(
                    "INSERT INTO cv_template_positions (template_id, job_position_id) "
                    "VALUES (:template_id, :position_id)"
                ), {"template_id": template_id, "position_id": position_id})
                bind.execute(sa.text(
                    "INSERT INTO cv_template_styles (template_id, style) "
                    "VALUES (:template_id, CAST(:style AS cvtemplatestyle))"
                ), {"template_id": template_id, "style": stored_style})
                for experience_level in _experience_levels(group_number, role):
                    bind.execute(sa.text(
                        "INSERT INTO cv_template_experience_levels (template_id, experience_level) "
                        "VALUES (:template_id, CAST(:level AS cvtemplateexperiencelevel))"
                    ), {"template_id": template_id, "level": experience_level})


def downgrade() -> None:
    bind = op.get_bind()
    template_ids = _catalog_template_ids()
    id_sql = ", ".join(f"'{value}'::uuid" for value in template_ids)
    in_use = bind.execute(sa.text(
        f"SELECT count(1) FROM cv_presentations WHERE template_id IN ({id_sql})"
    )).scalar_one()
    if in_use:
        raise RuntimeError(f"Cannot downgrade role CV catalog while {in_use} presentation(s) use it")

    bind.execute(sa.text(f"DELETE FROM cv_templates WHERE id IN ({id_sql})"))

    new_position_codes = [
        _position_code(group_number, position_number)
        for group_number, _, roles in _parse_catalog()
        for position_number, _ in enumerate(roles, start=1)
        if (group_number, position_number) not in POSITION_CODE_OVERRIDES
    ]
    new_position_codes = list(dict.fromkeys(new_position_codes + list(SUPERSEDED_POSITION_CODES)))
    position_code_sql = ", ".join(f"'{value}'" for value in new_position_codes)
    position_references = bind.execute(sa.text(
        "SELECT count(1) FROM cv_template_positions ctp "
        "JOIN cv_job_positions cjp ON cjp.id = ctp.job_position_id "
        f"WHERE cjp.code IN ({position_code_sql})"
    )).scalar_one()
    if position_references:
        raise RuntimeError("Cannot downgrade role catalog while new positions are used by other templates")
    bind.execute(sa.text(f"DELETE FROM cv_job_positions WHERE code IN ({position_code_sql})"))

    for position_code, group_number in ADDED_OVERRIDE_LINKS:
        bind.execute(sa.text(
            "DELETE FROM cv_job_position_industries "
            "WHERE job_position_id = :position_id AND industry_group_id = :industry_id"
        ), {
            "position_id": _stable_id("position", position_code),
            "industry_id": _stable_id("industry", INDUSTRY_CODES[group_number]),
        })

    new_industry_codes = [code for code in INDUSTRY_CODES.values() if code not in EXISTING_INDUSTRY_NAMES]
    industry_code_sql = ", ".join(f"'{value}'" for value in new_industry_codes)
    industry_references = bind.execute(sa.text(
        "SELECT count(1) FROM cv_template_industries cti "
        "JOIN cv_industry_groups cig ON cig.id = cti.industry_group_id "
        f"WHERE cig.code IN ({industry_code_sql})"
    )).scalar_one()
    if industry_references:
        raise RuntimeError("Cannot downgrade role catalog while new industries are used by other templates")
    bind.execute(sa.text(f"DELETE FROM cv_industry_groups WHERE code IN ({industry_code_sql})"))

    for code, display_name in EXISTING_INDUSTRY_NAMES.items():
        bind.execute(sa.text(
            "UPDATE cv_industry_groups SET display_name = :name WHERE code = :code"
        ), {"code": code, "name": display_name})
    for code, display_name in EXISTING_POSITION_NAMES.items():
        bind.execute(sa.text(
            "UPDATE cv_job_positions SET display_name = :name WHERE code = :code"
        ), {"code": code, "name": display_name})
