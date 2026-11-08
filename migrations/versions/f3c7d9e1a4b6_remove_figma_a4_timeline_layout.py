"""remove unused Figma A4 timeline CV renderer layout key

Revision ID: f3c7d9e1a4b6
Revises: f2b6c8d0e3a5
Create Date: 2026-10-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "f3c7d9e1a4b6"
down_revision: str | None = "f2b6c8d0e3a5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


REMOVED_LAYOUT = "FIGMA_A4_TIMELINE"
CURRENT_LAYOUTS = (
    "MODERN",
    "CLASSIC",
    "MINIMAL",
    "SIMPLE_SINGLE_COLUMN",
    "PROFESSIONAL_SIDEBAR",
    "PROFESSIONAL_CLEAN_RIGHT_SIDEBAR",
    "CREATIVE_DARK_COLUMNS",
    REMOVED_LAYOUT,
    "FIGMA_A4_PROFILE_TIMELINE",
    "FIGMA_CLEAN_SIDEBAR",
    "FIGMA_MINIMAL_EDITORIAL",
)
TARGET_LAYOUTS = tuple(value for value in CURRENT_LAYOUTS if value != REMOVED_LAYOUT)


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
    in_use = bind.execute(
        sa.text("SELECT count(1) FROM cv_templates WHERE layout_key::text = :layout_key"),
        {"layout_key": REMOVED_LAYOUT},
    ).scalar_one()
    if in_use:
        raise RuntimeError(
            "Cannot remove Figma A4 timeline renderer while templates still use it: "
            f"{REMOVED_LAYOUT}={in_use}"
        )
    _replace_layout_enum(TARGET_LAYOUTS)


def downgrade() -> None:
    _replace_layout_enum(CURRENT_LAYOUTS)

