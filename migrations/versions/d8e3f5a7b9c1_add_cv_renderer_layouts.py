"""add developer-owned CV renderer layout keys

Revision ID: d8e3f5a7b9c1
Revises: c7d2e4f6a8b0
Create Date: 2026-10-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "d8e3f5a7b9c1"
down_revision: str | None = "c7d2e4f6a8b0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


LEGACY_LAYOUTS = ("MODERN", "CLASSIC", "MINIMAL")
NEW_LAYOUTS = (
    "SIMPLE_SINGLE_COLUMN",
    "PROFESSIONAL_SIDEBAR",
    "PROFESSIONAL_CLEAN_RIGHT_SIDEBAR",
    "CREATIVE_DARK_COLUMNS",
)
ALL_LAYOUTS = LEGACY_LAYOUTS + NEW_LAYOUTS


def _replace_layout_enum(values: tuple[str, ...]) -> None:
    bind = op.get_bind()
    labels = ", ".join(f"'{value}'" for value in values)
    bind.execute(sa.text("ALTER TYPE cvtemplatelayoutkey RENAME TO cvtemplatelayoutkey_previous"))
    bind.execute(sa.text(f"CREATE TYPE cvtemplatelayoutkey AS ENUM ({labels})"))
    bind.execute(sa.text(
        "ALTER TABLE cv_templates ALTER COLUMN layout_key TYPE cvtemplatelayoutkey "
        "USING layout_key::text::cvtemplatelayoutkey"
    ))
    bind.execute(sa.text("DROP TYPE cvtemplatelayoutkey_previous"))


def upgrade() -> None:
    _replace_layout_enum(ALL_LAYOUTS)


def downgrade() -> None:
    bind = op.get_bind()
    in_use = bind.execute(
        sa.text(
            "SELECT layout_key::text, count(1) FROM cv_templates "
            "WHERE layout_key::text = ANY(:new_layouts) GROUP BY layout_key::text"
        ),
        {"new_layouts": list(NEW_LAYOUTS)},
    ).all()
    if in_use:
        summary = ", ".join(f"{layout}={count}" for layout, count in in_use)
        raise RuntimeError(
            "Cannot downgrade CV renderer enum while templates use new renderer keys: " + summary
        )
    _replace_layout_enum(LEGACY_LAYOUTS)
