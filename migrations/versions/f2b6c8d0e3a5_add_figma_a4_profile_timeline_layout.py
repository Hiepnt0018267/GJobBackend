"""add Figma A4 profile timeline CV renderer layout key

Revision ID: f2b6c8d0e3a5
Revises: f1a5b7c9d2e4
Create Date: 2026-10-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "f2b6c8d0e3a5"
down_revision: str | None = "f1a5b7c9d2e4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


EXISTING_LAYOUTS = (
    "MODERN",
    "CLASSIC",
    "MINIMAL",
    "SIMPLE_SINGLE_COLUMN",
    "PROFESSIONAL_SIDEBAR",
    "PROFESSIONAL_CLEAN_RIGHT_SIDEBAR",
    "CREATIVE_DARK_COLUMNS",
    "FIGMA_A4_TIMELINE",
    "FIGMA_CLEAN_SIDEBAR",
    "FIGMA_MINIMAL_EDITORIAL",
)
NEW_LAYOUT = "FIGMA_A4_PROFILE_TIMELINE"
ALL_LAYOUTS = EXISTING_LAYOUTS[:8] + (NEW_LAYOUT,) + EXISTING_LAYOUTS[8:]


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


def downgrade() -> None:
    bind = op.get_bind()
    in_use = bind.execute(
        sa.text(
            "SELECT count(1) FROM cv_templates "
            "WHERE layout_key::text = :layout_key"
        ),
        {"layout_key": NEW_LAYOUT},
    ).scalar_one()
    if in_use:
        raise RuntimeError(
            "Cannot downgrade Figma A4 profile timeline renderer while templates use it: "
            f"{NEW_LAYOUT}={in_use}"
        )
    _replace_layout_enum(EXISTING_LAYOUTS)

