"""remove unused Figma minimal editorial CV renderer

Revision ID: f6e9a1b3c5d7
Revises: f4d8e0a2b5c7
Create Date: 2026-10-31
"""

from collections.abc import Sequence
import json

import sqlalchemy as sa
from alembic import op


revision: str = "f6e9a1b3c5d7"
down_revision: str | None = "f4d8e0a2b5c7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


REMOVED_LAYOUT = "FIGMA_MINIMAL_EDITORIAL"
SEED_TEMPLATE_ID = "20000000-0000-0000-0000-000000000007"
SEED_TEMPLATE_CODE = "GENERAL_FIGMA_MINIMAL_EDITORIAL_01"
CURRENT_LAYOUTS = (
    "SIMPLE_SINGLE_COLUMN",
    "PROFESSIONAL_SIDEBAR",
    "PROFESSIONAL_CLEAN_RIGHT_SIDEBAR",
    "CREATIVE_DARK_COLUMNS",
    "FIGMA_A4_PROFILE_TIMELINE",
    "FIGMA_PURPLE_PROFILE",
    "FIGMA_CLEAN_SIDEBAR",
    REMOVED_LAYOUT,
)
TARGET_LAYOUTS = tuple(value for value in CURRENT_LAYOUTS if value != REMOVED_LAYOUT)
SEED_THEME = {
    "primary_color": "#3F3F46",
    "secondary_color": "#A1A1AA",
    "font_family": "INTER",
    "font_scale": "NORMAL",
    "section_spacing": "RELAXED",
    "line_spacing": "NORMAL",
    "heading_style": "MINIMAL",
    "default_section_visibility": {
        "summary": True,
        "experience": True,
        "education": True,
        "skills": True,
        "projects": True,
        "certificates": True,
        "languages": True,
    },
}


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
    cv_count = bind.execute(
        sa.text(
            "SELECT count(1) FROM cv_presentations p "
            "JOIN cv_templates t ON t.id = p.template_id "
            "WHERE t.layout_key::text = :layout_key"
        ),
        {"layout_key": REMOVED_LAYOUT},
    ).scalar_one()
    if cv_count:
        raise RuntimeError(
            "Cannot remove Figma Minimal Editorial while CVs still use it: "
            f"{REMOVED_LAYOUT}={cv_count}"
        )
    bind.execute(
        sa.text("DELETE FROM cv_templates WHERE layout_key::text = :layout_key"),
        {"layout_key": REMOVED_LAYOUT},
    )
    _replace_layout_enum(TARGET_LAYOUTS)


def downgrade() -> None:
    _replace_layout_enum(CURRENT_LAYOUTS)
    bind = op.get_bind()
    bind.execute(
        sa.text(
            "INSERT INTO cv_templates "
            "(id, code, name, description, layout_key, theme_config, is_active, is_featured, "
            "sort_order, created_at, updated_at) "
            "VALUES (:id, :code, :name, :description, :layout_key, CAST(:theme_config AS jsonb), "
            "true, true, 7, now(), now()) ON CONFLICT DO NOTHING"
        ),
        {
            "id": SEED_TEMPLATE_ID,
            "code": SEED_TEMPLATE_CODE,
            "name": "Figma Báo chí tối giản",
            "description": "Phong cách tòa soạn tinh tế, khoảng trắng rộng và phân cấp kiểu chữ thẩm mỹ cao.",
            "layout_key": REMOVED_LAYOUT,
            "theme_config": json.dumps(SEED_THEME),
        },
    )
