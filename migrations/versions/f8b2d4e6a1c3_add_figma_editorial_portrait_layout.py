"""add Figma editorial portrait CV renderer

Revision ID: f8b2d4e6a1c3
Revises: f7a1c3e5b9d2
Create Date: 2026-10-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "f8b2d4e6a1c3"
down_revision: str | None = "f7a1c3e5b9d2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


EXISTING_LAYOUTS = (
    "SIMPLE_SINGLE_COLUMN",
    "PROFESSIONAL_SIDEBAR",
    "PROFESSIONAL_CLEAN_RIGHT_SIDEBAR",
    "CREATIVE_DARK_COLUMNS",
    "FIGMA_A4_PROFILE_TIMELINE",
    "FIGMA_PURPLE_PROFILE",
    "FIGMA_CLEAN_SIDEBAR",
    "FIGMA_MONOCHROME_PORTRAIT",
)
NEW_LAYOUT = "FIGMA_EDITORIAL_PORTRAIT"
ALL_LAYOUTS = EXISTING_LAYOUTS + (NEW_LAYOUT,)
SEED_TEMPLATE_ID = "20000000-0000-0000-0000-000000000010"
SEED_TEMPLATE_CODE = "GENERAL_FIGMA_EDITORIAL_PORTRAIT_01"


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
    _replace_layout_enum(ALL_LAYOUTS)
    bind = op.get_bind()
    bind.execute(
        sa.text(
            "INSERT INTO cv_templates "
            "(id, code, name, description, layout_key, theme_config, is_active, is_featured, "
            "sort_order, created_at, updated_at) "
            "VALUES (:id, :code, :name, :description, :layout_key, CAST(:theme_config AS jsonb), "
            "true, true, 10, now(), now()) ON CONFLICT DO NOTHING"
        ),
        {
            "id": SEED_TEMPLATE_ID,
            "code": SEED_TEMPLATE_CODE,
            "name": "Chân dung biên tập",
            "description": "Thiết kế chân dung tối giản với tên dọc, nội dung chính nền trắng và sidebar hồng nhạt.",
            "layout_key": NEW_LAYOUT,
            "theme_config": '{"primary_color":"#F0DDD4","secondary_color":"#231F20","font_family":"INTER","font_scale":"NORMAL","section_spacing":"COMPACT","line_spacing":"NORMAL","heading_style":"MINIMAL","default_section_visibility":{"summary":true,"experience":true,"education":true,"skills":true,"projects":true,"certificates":true,"languages":true}}',
        },
    )


def downgrade() -> None:
    bind = op.get_bind()
    seed_in_use = bind.execute(
        sa.text("SELECT count(1) FROM cv_presentations WHERE template_id = :template_id"),
        {"template_id": SEED_TEMPLATE_ID},
    ).scalar_one()
    if seed_in_use:
        raise RuntimeError(
            "Cannot downgrade Figma editorial portrait while the seeded template is used: "
            f"{NEW_LAYOUT}={seed_in_use}"
        )
    bind.execute(
        sa.text("DELETE FROM cv_templates WHERE id = :id AND code = :code"),
        {"id": SEED_TEMPLATE_ID, "code": SEED_TEMPLATE_CODE},
    )
    in_use = bind.execute(
        sa.text("SELECT count(1) FROM cv_templates WHERE layout_key::text = :layout_key"),
        {"layout_key": NEW_LAYOUT},
    ).scalar_one()
    if in_use:
        raise RuntimeError(
            "Cannot downgrade Figma editorial portrait while templates use it: "
            f"{NEW_LAYOUT}={in_use}"
        )
    _replace_layout_enum(EXISTING_LAYOUTS)
