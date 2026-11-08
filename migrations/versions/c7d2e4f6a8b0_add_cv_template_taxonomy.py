"""add CV template taxonomy and stable catalog codes

Revision ID: c7d2e4f6a8b0
Revises: a6c1e9f4b2d8
Create Date: 2026-10-25
"""

from collections.abc import Sequence
import uuid

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "c7d2e4f6a8b0"
down_revision: str | None = "a6c1e9f4b2d8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


MODERN_TEMPLATE_ID = "10000000-0000-0000-0000-000000000001"
CLASSIC_TEMPLATE_ID = "10000000-0000-0000-0000-000000000002"
MINIMAL_TEMPLATE_ID = "10000000-0000-0000-0000-000000000003"

INDUSTRIES = [
    ("IT_SOFTWARE", "Công nghệ thông tin / Phần mềm"),
    ("SALES_BUSINESS", "Kinh doanh / Bán hàng"),
    ("MARKETING", "Marketing"),
    ("ACCOUNTING_FINANCE", "Kế toán / Tài chính"),
    ("HR_ADMIN", "Nhân sự / Hành chính"),
    ("LOGISTICS_SUPPLY_CHAIN", "Logistics / Chuỗi cung ứng"),
    ("ENGINEERING", "Kỹ thuật"),
    ("DESIGN_CREATIVE", "Thiết kế / Sáng tạo"),
]

POSITIONS = [
    ("BACKEND_DEVELOPER", "Lập trình viên Backend", "IT_SOFTWARE"),
    ("FRONTEND_DEVELOPER", "Lập trình viên Frontend", "IT_SOFTWARE"),
    ("FULLSTACK_DEVELOPER", "Lập trình viên Full-stack", "IT_SOFTWARE"),
    ("QA_ENGINEER", "Kỹ sư kiểm thử", "IT_SOFTWARE"),
    ("DATA_ANALYST", "Chuyên viên phân tích dữ liệu", "IT_SOFTWARE"),
    ("BUSINESS_ANALYST", "Chuyên viên phân tích nghiệp vụ", "IT_SOFTWARE"),
    ("SALES_EXECUTIVE", "Nhân viên kinh doanh", "SALES_BUSINESS"),
    ("BUSINESS_DEVELOPMENT", "Phát triển kinh doanh", "SALES_BUSINESS"),
    ("TELESALES", "Nhân viên Telesales", "SALES_BUSINESS"),
    ("CUSTOMER_SERVICE", "Chăm sóc khách hàng", "SALES_BUSINESS"),
    ("DIGITAL_MARKETING", "Digital Marketing", "MARKETING"),
    ("CONTENT_MARKETING", "Content Marketing", "MARKETING"),
    ("SEO_SPECIALIST", "Chuyên viên SEO", "MARKETING"),
    ("SOCIAL_MEDIA", "Chuyên viên Social Media", "MARKETING"),
    ("ACCOUNTANT", "Kế toán viên", "ACCOUNTING_FINANCE"),
    ("AUDITOR", "Kiểm toán viên", "ACCOUNTING_FINANCE"),
    ("FINANCIAL_ANALYST", "Chuyên viên phân tích tài chính", "ACCOUNTING_FINANCE"),
    ("RECRUITER", "Chuyên viên tuyển dụng", "HR_ADMIN"),
    ("HR_GENERALIST", "Chuyên viên nhân sự tổng hợp", "HR_ADMIN"),
    ("ADMIN_STAFF", "Nhân viên hành chính", "HR_ADMIN"),
    ("COMPENSATION_BENEFITS", "Chuyên viên C&B", "HR_ADMIN"),
    ("LOGISTICS_STAFF", "Nhân viên Logistics", "LOGISTICS_SUPPLY_CHAIN"),
    ("PURCHASING", "Nhân viên thu mua", "LOGISTICS_SUPPLY_CHAIN"),
    ("SUPPLY_CHAIN", "Chuyên viên chuỗi cung ứng", "LOGISTICS_SUPPLY_CHAIN"),
    ("ELECTRICAL_ENGINEER", "Kỹ sư điện", "ENGINEERING"),
    ("MECHANICAL_ENGINEER", "Kỹ sư cơ khí", "ENGINEERING"),
    ("AUTOMATION_ENGINEER", "Kỹ sư tự động hóa", "ENGINEERING"),
    ("UI_UX_DESIGNER", "Thiết kế UI/UX", "DESIGN_CREATIVE"),
    ("GRAPHIC_DESIGNER", "Thiết kế đồ họa", "DESIGN_CREATIVE"),
]


def _stable_id(kind: str, code: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"gjob:cv-template:{kind}:{code}")


def upgrade() -> None:
    experience_type = postgresql.ENUM(
        "STUDENT", "FRESHER", "JUNIOR", "EXPERIENCED",
        name="cvtemplateexperiencelevel",
    )
    style_type = postgresql.ENUM(
        "MINIMAL", "MODERN", "PROFESSIONAL", "CREATIVE",
        name="cvtemplatestyle",
    )
    experience_type.create(op.get_bind(), checkfirst=True)
    style_type.create(op.get_bind(), checkfirst=True)

    op.add_column("cv_templates", sa.Column("code", sa.String(length=64), nullable=True))
    op.create_table(
        "cv_industry_groups",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_cv_industry_groups_code"),
    )
    op.create_table(
        "cv_job_positions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=255), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_cv_job_positions_code"),
    )
    op.create_table(
        "cv_job_position_industries",
        sa.Column("job_position_id", sa.UUID(), nullable=False),
        sa.Column("industry_group_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(["industry_group_id"], ["cv_industry_groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_position_id"], ["cv_job_positions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("job_position_id", "industry_group_id"),
    )
    op.create_table(
        "cv_template_industries",
        sa.Column("template_id", sa.UUID(), nullable=False),
        sa.Column("industry_group_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(["industry_group_id"], ["cv_industry_groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["template_id"], ["cv_templates.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("template_id", "industry_group_id"),
    )
    op.create_table(
        "cv_template_positions",
        sa.Column("template_id", sa.UUID(), nullable=False),
        sa.Column("job_position_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(["job_position_id"], ["cv_job_positions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["template_id"], ["cv_templates.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("template_id", "job_position_id"),
    )
    op.create_table(
        "cv_template_experience_levels",
        sa.Column("template_id", sa.UUID(), nullable=False),
        sa.Column(
            "experience_level",
            postgresql.ENUM(
                "STUDENT", "FRESHER", "JUNIOR", "EXPERIENCED",
                name="cvtemplateexperiencelevel", create_type=False,
            ),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["template_id"], ["cv_templates.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("template_id", "experience_level"),
    )
    op.create_table(
        "cv_template_styles",
        sa.Column("template_id", sa.UUID(), nullable=False),
        sa.Column(
            "style",
            postgresql.ENUM(
                "MINIMAL", "MODERN", "PROFESSIONAL", "CREATIVE",
                name="cvtemplatestyle", create_type=False,
            ),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["template_id"], ["cv_templates.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("template_id", "style"),
    )

    bind = op.get_bind()
    industry_table = sa.table(
        "cv_industry_groups", sa.column("id", sa.UUID()), sa.column("code", sa.String()), sa.column("display_name", sa.String())
    )
    position_table = sa.table(
        "cv_job_positions", sa.column("id", sa.UUID()), sa.column("code", sa.String()), sa.column("display_name", sa.String())
    )
    op.bulk_insert(industry_table, [
        {"id": _stable_id("industry", code), "code": code, "display_name": name}
        for code, name in INDUSTRIES
    ])
    op.bulk_insert(position_table, [
        {"id": _stable_id("position", code), "code": code, "display_name": name}
        for code, name, _ in POSITIONS
    ])
    position_industry_table = sa.table(
        "cv_job_position_industries", sa.column("job_position_id", sa.UUID()), sa.column("industry_group_id", sa.UUID())
    )
    position_industry_rows = [
        {"job_position_id": _stable_id("position", code), "industry_group_id": _stable_id("industry", industry)}
        for code, _, industry in POSITIONS
    ]
    position_industry_rows.append({
        "job_position_id": _stable_id("position", "UI_UX_DESIGNER"),
        "industry_group_id": _stable_id("industry", "IT_SOFTWARE"),
    })
    op.bulk_insert(position_industry_table, position_industry_rows)

    bind.execute(sa.text(
        "UPDATE cv_templates SET code = CASE "
        "WHEN id = :modern AND layout_key = 'MODERN' THEN 'GENERAL_MODERN_01' "
        "WHEN id = :classic AND layout_key = 'CLASSIC' THEN 'GENERAL_CLASSIC_01' "
        "WHEN id = :minimal AND layout_key = 'MINIMAL' THEN 'GENERAL_MINIMAL_01' "
        "ELSE code END"
    ), {"modern": MODERN_TEMPLATE_ID, "classic": CLASSIC_TEMPLATE_ID, "minimal": MINIMAL_TEMPLATE_ID})
    bind.execute(sa.text(
        "UPDATE cv_templates SET code = 'LEGACY_' || upper(replace(id::text, '-', '')) WHERE code IS NULL"
    ))
    missing = bind.execute(sa.text("SELECT count(*) FROM cv_templates WHERE code IS NULL")).scalar_one()
    if missing:
        raise RuntimeError("CV template code backfill is incomplete")
    op.alter_column("cv_templates", "code", existing_type=sa.String(length=64), nullable=False)
    op.create_unique_constraint("uq_cv_templates_code", "cv_templates", ["code"])

    known = {
        MODERN_TEMPLATE_ID: {
            "industries": ["IT_SOFTWARE", "DESIGN_CREATIVE"],
            "positions": ["BACKEND_DEVELOPER", "FRONTEND_DEVELOPER", "FULLSTACK_DEVELOPER", "QA_ENGINEER", "DATA_ANALYST", "BUSINESS_ANALYST", "UI_UX_DESIGNER"],
            "experience": ["FRESHER", "JUNIOR", "EXPERIENCED"],
            "styles": ["MODERN", "CREATIVE"],
        },
        CLASSIC_TEMPLATE_ID: {
            "industries": ["SALES_BUSINESS", "ACCOUNTING_FINANCE", "HR_ADMIN", "LOGISTICS_SUPPLY_CHAIN", "ENGINEERING"],
            "positions": [code for code, _, industry in POSITIONS if industry in {"SALES_BUSINESS", "ACCOUNTING_FINANCE", "HR_ADMIN", "LOGISTICS_SUPPLY_CHAIN", "ENGINEERING"}],
            "experience": ["STUDENT", "FRESHER", "JUNIOR", "EXPERIENCED"],
            "styles": ["PROFESSIONAL", "MINIMAL"],
        },
        MINIMAL_TEMPLATE_ID: {
            "industries": [code for code, _ in INDUSTRIES],
            "positions": [code for code, _, _ in POSITIONS],
            "experience": ["STUDENT", "FRESHER", "JUNIOR", "EXPERIENCED"],
            "styles": ["MINIMAL", "PROFESSIONAL"],
        },
    }
    template_industry = sa.table("cv_template_industries", sa.column("template_id", sa.UUID()), sa.column("industry_group_id", sa.UUID()))
    template_position = sa.table("cv_template_positions", sa.column("template_id", sa.UUID()), sa.column("job_position_id", sa.UUID()))
    template_experience = sa.table(
        "cv_template_experience_levels",
        sa.column("template_id", sa.UUID()),
        sa.column(
            "experience_level",
            postgresql.ENUM(
                "STUDENT", "FRESHER", "JUNIOR", "EXPERIENCED",
                name="cvtemplateexperiencelevel", create_type=False,
            ),
        ),
    )
    template_style = sa.table(
        "cv_template_styles",
        sa.column("template_id", sa.UUID()),
        sa.column(
            "style",
            postgresql.ENUM(
                "MINIMAL", "MODERN", "PROFESSIONAL", "CREATIVE",
                name="cvtemplatestyle", create_type=False,
            ),
        ),
    )
    for template_id, metadata in known.items():
        if bind.execute(sa.text("SELECT 1 FROM cv_templates WHERE id = :id"), {"id": template_id}).scalar_one_or_none() is None:
            continue
        op.bulk_insert(template_industry, [{"template_id": template_id, "industry_group_id": _stable_id("industry", code)} for code in metadata["industries"]])
        op.bulk_insert(template_position, [{"template_id": template_id, "job_position_id": _stable_id("position", code)} for code in metadata["positions"]])
        op.bulk_insert(template_experience, [{"template_id": template_id, "experience_level": value} for value in metadata["experience"]])
        op.bulk_insert(template_style, [{"template_id": template_id, "style": value} for value in metadata["styles"]])


def downgrade() -> None:
    op.drop_constraint("uq_cv_templates_code", "cv_templates", type_="unique")
    op.drop_table("cv_template_styles")
    op.drop_table("cv_template_experience_levels")
    op.drop_table("cv_template_positions")
    op.drop_table("cv_template_industries")
    op.drop_table("cv_job_position_industries")
    op.drop_table("cv_job_positions")
    op.drop_table("cv_industry_groups")
    op.drop_column("cv_templates", "code")
    postgresql.ENUM(name="cvtemplatestyle").drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(name="cvtemplateexperiencelevel").drop(op.get_bind(), checkfirst=True)
