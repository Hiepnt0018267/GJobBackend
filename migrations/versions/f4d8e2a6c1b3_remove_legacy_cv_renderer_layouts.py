"""remove legacy Modern Classic Minimal CV renderer layout keys and cleanup legacy cvs

Revision ID: f4d8e2a6c1b3
Revises: f3c7d9e1a4b6
Create Date: 2026-10-30
"""

from collections.abc import Sequence
import json

import sqlalchemy as sa
from alembic import op


revision: str = "f4d8e2a6c1b3"
down_revision: str | None = "f3c7d9e1a4b6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


REMOVED_LAYOUTS = ("MODERN", "CLASSIC", "MINIMAL")
CURRENT_LAYOUTS = (
    "MODERN",
    "CLASSIC",
    "MINIMAL",
    "SIMPLE_SINGLE_COLUMN",
    "PROFESSIONAL_SIDEBAR",
    "PROFESSIONAL_CLEAN_RIGHT_SIDEBAR",
    "CREATIVE_DARK_COLUMNS",
    "FIGMA_A4_PROFILE_TIMELINE",
    "FIGMA_CLEAN_SIDEBAR",
    "FIGMA_MINIMAL_EDITORIAL",
)
TARGET_LAYOUTS = tuple(value for value in CURRENT_LAYOUTS if value not in REMOVED_LAYOUTS)

SEED_TEMPLATES = [
    {
        "id": "20000000-0000-0000-0000-000000000001",
        "code": "GENERAL_SIMPLE_SINGLE_COLUMN_01",
        "name": "Đơn giản một cột",
        "description": "Bố cục một cột sáng sủa, dễ đọc, cấu trúc nội dung khoa học và chuẩn ATS.",
        "layout_key": "SIMPLE_SINGLE_COLUMN",
        "theme_config": {"primary_color":"#334155","secondary_color":"#64748B","font_family":"INTER","font_scale":"NORMAL","section_spacing":"NORMAL","line_spacing":"NORMAL","heading_style":"UNDERLINE","default_section_visibility":{"summary":True,"experience":True,"education":True,"skills":True,"projects":True,"certificates":True,"languages":True}},
        "is_active": True,
        "is_featured": True,
        "sort_order": 1,
    },
    {
        "id": "20000000-0000-0000-0000-000000000002",
        "code": "GENERAL_PROFESSIONAL_SIDEBAR_01",
        "name": "Chuyên nghiệp thanh bên",
        "description": "Thanh thông tin bên trái làm nổi bật kỹ năng và liên hệ, phần nội dung chính bên phải rõ ràng.",
        "layout_key": "PROFESSIONAL_SIDEBAR",
        "theme_config": {"primary_color":"#0F766E","secondary_color":"#134E4A","font_family":"INTER","font_scale":"NORMAL","section_spacing":"NORMAL","line_spacing":"NORMAL","heading_style":"SOLID","default_section_visibility":{"summary":True,"experience":True,"education":True,"skills":True,"projects":True,"certificates":True,"languages":True}},
        "is_active": True,
        "is_featured": True,
        "sort_order": 2,
    },
    {
        "id": "20000000-0000-0000-0000-000000000004",
        "code": "GENERAL_CREATIVE_DARK_COLUMNS_01",
        "name": "Sáng tạo nổi bật",
        "description": "Bố cục hai cột tương phản cao, phong cách sáng tạo và hiện đại cho ngành thiết kế, truyền thông.",
        "layout_key": "CREATIVE_DARK_COLUMNS",
        "theme_config": {"primary_color":"#F59E0B","secondary_color":"#0F172A","font_family":"INTER","font_scale":"NORMAL","section_spacing":"NORMAL","line_spacing":"NORMAL","heading_style":"MINIMAL","default_section_visibility":{"summary":True,"experience":True,"education":True,"skills":True,"projects":True,"certificates":True,"languages":True}},
        "is_active": True,
        "is_featured": True,
        "sort_order": 4,
    },
    {
        "id": "20000000-0000-0000-0000-000000000005",
        "code": "GENERAL_FIGMA_A4_PROFILE_TIMELINE_01",
        "name": "Figma A4 Hồ sơ Timeline",
        "description": "Thiết kế hiện đại với trục timeline kinh nghiệm trực quan và thẻ hồ sơ cá nhân trang nhã.",
        "layout_key": "FIGMA_A4_PROFILE_TIMELINE",
        "theme_config": {"primary_color":"#73CBE8","secondary_color":"#334155","font_family":"INTER","font_scale":"NORMAL","section_spacing":"COMPACT","line_spacing":"NORMAL","heading_style":"MINIMAL","default_section_visibility":{"summary":True,"experience":True,"education":True,"skills":True,"projects":True,"certificates":True,"languages":True}},
        "is_active": True,
        "is_featured": True,
        "sort_order": 5,
    },
    {
        "id": "20000000-0000-0000-0000-000000000006",
        "code": "GENERAL_FIGMA_CLEAN_SIDEBAR_01",
        "name": "Figma Thanh bên thanh lịch",
        "description": "Thanh bên ảnh và thông tin liên hệ gọn gàng, khu vực kinh nghiệm và kỹ năng tối ưu đọc lướt.",
        "layout_key": "FIGMA_CLEAN_SIDEBAR",
        "theme_config": {"primary_color":"#27272A","secondary_color":"#71717A","font_family":"INTER","font_scale":"NORMAL","section_spacing":"NORMAL","line_spacing":"NORMAL","heading_style":"UNDERLINE","default_section_visibility":{"summary":True,"experience":True,"education":True,"skills":True,"projects":True,"certificates":True,"languages":True}},
        "is_active": True,
        "is_featured": True,
        "sort_order": 6,
    },
    {
        "id": "20000000-0000-0000-0000-000000000007",
        "code": "GENERAL_FIGMA_MINIMAL_EDITORIAL_01",
        "name": "Figma Báo chí tối giản",
        "description": "Phong cách tòa soạn tinh tế, khoảng trắng rộng và phân cấp kiểu chữ thẩm mỹ cao.",
        "layout_key": "FIGMA_MINIMAL_EDITORIAL",
        "theme_config": {"primary_color":"#3F3F46","secondary_color":"#A1A1AA","font_family":"INTER","font_scale":"NORMAL","section_spacing":"RELAXED","line_spacing":"NORMAL","heading_style":"MINIMAL","default_section_visibility":{"summary":True,"experience":True,"education":True,"skills":True,"projects":True,"certificates":True,"languages":True}},
        "is_active": True,
        "is_featured": True,
        "sort_order": 7,
    },
]


def _replace_layout_enum(values: tuple[str, ...]) -> None:
    bind = op.get_bind()
    labels = ", ".join(f"'{value}'" for value in values)
    bind.execute(sa.text("ALTER TYPE cvtemplatelayoutkey RENAME TO cvtemplatelayoutkey_previous"))
    bind.execute(sa.text(f"CREATE TYPE cvtemplatelayoutkey AS ENUM ({labels})"))
    bind.execute(
        sa.text(
            "ALTER TABLE cv_templates ALTER COLUMN layout_key TYPE cvtemplatelayoutkey "
            "USING layout_key::text::cvtemplatelayoutkey"
        )
    )
    bind.execute(sa.text("DROP TYPE cvtemplatelayoutkey_previous"))


def upgrade() -> None:
    bind = op.get_bind()

    # 1. Find all templates using the removed layouts
    in_use_templates = bind.execute(
        sa.text("SELECT id FROM cv_templates WHERE layout_key::text = ANY(:layouts)"),
        {"layouts": list(REMOVED_LAYOUTS)},
    ).scalars().all()

    if in_use_templates:
        # 2. Find any CVs using these templates
        in_use_cvs = bind.execute(
            sa.text("SELECT cv_id FROM cv_presentations WHERE template_id = ANY(:tids)"),
            {"tids": in_use_templates},
        ).scalars().all()

        if in_use_cvs:
            # 3. Delete any job applications referencing these CVs
            bind.execute(
                sa.text("DELETE FROM job_applications WHERE cv_id = ANY(:cv_ids)"),
                {"cv_ids": in_use_cvs},
            )
            # 4. Delete the CVs (cascades to cv_presentations, extractions, matches)
            bind.execute(
                sa.text("DELETE FROM cvs WHERE id = ANY(:cv_ids)"),
                {"cv_ids": in_use_cvs},
            )

        # 5. Delete the templates (cascades to taxonomy junction tables)
        bind.execute(
            sa.text("DELETE FROM cv_templates WHERE id = ANY(:tids)"),
            {"tids": in_use_templates},
        )

    # 6. Seed active default templates for remaining layouts if not already present
    for item in SEED_TEMPLATES:
        exists = bind.execute(
            sa.text("SELECT count(1) FROM cv_templates WHERE id = :id OR code = :code"),
            {"id": item["id"], "code": item["code"]},
        ).scalar_one()
        if not exists:
            bind.execute(
                sa.text(
                    "INSERT INTO cv_templates "
                    "(id, code, name, description, layout_key, theme_config, is_active, is_featured, sort_order, created_at, updated_at) "
                    "VALUES (:id, :code, :name, :description, :layout_key, CAST(:theme_config AS jsonb), :is_active, :is_featured, :sort_order, now(), now())"
                ),
                {
                    "id": item["id"],
                    "code": item["code"],
                    "name": item["name"],
                    "description": item["description"],
                    "layout_key": item["layout_key"],
                    "theme_config": json.dumps(item["theme_config"]),
                    "is_active": item["is_active"],
                    "is_featured": item["is_featured"],
                    "sort_order": item["sort_order"],
                },
            )

    # 7. Replace PostgreSQL enum cvtemplatelayoutkey
    _replace_layout_enum(TARGET_LAYOUTS)


def downgrade() -> None:
    _replace_layout_enum(CURRENT_LAYOUTS)
