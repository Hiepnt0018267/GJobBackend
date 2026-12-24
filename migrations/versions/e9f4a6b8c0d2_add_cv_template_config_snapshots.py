"""add stable CV template snapshots and candidate presentation overrides

Revision ID: e9f4a6b8c0d2
Revises: d8e3f5a7b9c1
"""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "e9f4a6b8c0d2"
down_revision = "d8e3f5a7b9c1"
branch_labels = None
depends_on = None


_DEFAULTS = json.loads(
    (Path(__file__).resolve().parents[2] / "app" / "contracts" / "cv_renderer_defaults.json").read_text(encoding="utf-8")
)
_COLOR_SCHEME_TO_HEX = {"BLUE": "#2563EB", "SLATE": "#334155", "TEAL": "#0F766E"}
_HEX_TO_COLOR_SCHEME = {value: key for key, value in _COLOR_SCHEME_TO_HEX.items()}
_LEGACY_OVERRIDE_KEYS = {"primary_color", "font_family", "section_visibility"}


_LEGACY_FALLBACK_DEFAULT = {
    "primary_color": "#334155",
    "secondary_color": "#64748B",
    "font_family": "INTER",
    "font_scale": "NORMAL",
    "section_spacing": "NORMAL",
    "line_spacing": "NORMAL",
    "heading_style": "UNDERLINE",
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


def _default_theme_for_layout(layout_key: str) -> dict:
    return _DEFAULTS.get(layout_key, _LEGACY_FALLBACK_DEFAULT)


def _normalized_theme(layout_key: str, value: dict | None) -> dict:
    result = deepcopy(_default_theme_for_layout(layout_key))
    legacy = value or {}
    for key in result:
        if key in legacy:
            result[key] = legacy[key]
    result["primary_color"] = result["primary_color"].upper()
    result["secondary_color"] = result["secondary_color"].upper()
    return result


def upgrade() -> None:
    bind = op.get_bind()
    op.add_column(
        "cv_presentations",
        sa.Column("template_config_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "cv_presentations",
        sa.Column("candidate_overrides", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )

    templates = bind.execute(
        sa.text("SELECT id, layout_key::text AS layout_key, theme_config FROM cv_templates")
    ).mappings().all()
    normalized_by_id: dict[str, dict] = {}
    for template in templates:
        normalized = _normalized_theme(template["layout_key"], template["theme_config"])
        normalized_by_id[str(template["id"])] = normalized
        bind.execute(
            sa.text("UPDATE cv_templates SET theme_config = CAST(:config AS jsonb) WHERE id = :id"),
            {"config": json.dumps(normalized), "id": template["id"]},
        )

    presentations = bind.execute(
        sa.text(
            "SELECT cv_id, template_id, color_scheme::text AS color_scheme, "
            "font_family::text AS font_family, section_visibility FROM cv_presentations"
        )
    ).mappings().all()
    for presentation in presentations:
        overrides: dict = {}
        color = _COLOR_SCHEME_TO_HEX.get(presentation["color_scheme"])
        if color:
            overrides["primary_color"] = color
        if presentation["font_family"]:
            overrides["font_family"] = presentation["font_family"]
        if presentation["section_visibility"]:
            overrides["section_visibility"] = dict(presentation["section_visibility"])
        bind.execute(
            sa.text(
                "UPDATE cv_presentations SET template_config_snapshot = CAST(:snapshot AS jsonb), "
                "candidate_overrides = CAST(:overrides AS jsonb) WHERE cv_id = :cv_id"
            ),
            {
                "snapshot": json.dumps(normalized_by_id[str(presentation["template_id"])]),
                "overrides": json.dumps(overrides),
                "cv_id": presentation["cv_id"],
            },
        )

    op.alter_column("cv_presentations", "template_config_snapshot", nullable=False, server_default=sa.text("'{}'::jsonb"))
    op.alter_column("cv_presentations", "candidate_overrides", nullable=False, server_default=sa.text("'{}'::jsonb"))
    op.drop_column("cv_presentations", "section_visibility")
    op.drop_column("cv_presentations", "font_family")
    op.drop_column("cv_presentations", "color_scheme")
    bind.execute(sa.text("DROP TYPE IF EXISTS cvpresentationfontfamily"))
    bind.execute(sa.text("DROP TYPE IF EXISTS cvcolorscheme"))


def downgrade() -> None:
    bind = op.get_bind()
    templates = bind.execute(
        sa.text("SELECT id, layout_key::text AS layout_key, theme_config FROM cv_templates")
    ).mappings().all()
    for template in templates:
        config = dict(template["theme_config"] or {})
        defaults = _default_theme_for_layout(template["layout_key"])
        for key in ("secondary_color", "line_spacing", "default_section_visibility"):
            if config.get(key) != defaults[key]:
                raise RuntimeError(
                    f"Cannot downgrade: CV template {template['id']} has non-legacy {key} configuration."
                )

    presentations = bind.execute(
        sa.text("SELECT cv_id, candidate_overrides FROM cv_presentations")
    ).mappings().all()
    legacy_rows: list[dict] = []
    for presentation in presentations:
        overrides = dict(presentation["candidate_overrides"] or {})
        unsupported = set(overrides) - _LEGACY_OVERRIDE_KEYS
        if unsupported:
            raise RuntimeError(
                f"Cannot downgrade: CV presentation {presentation['cv_id']} uses new overrides {sorted(unsupported)}."
            )
        primary = overrides.get("primary_color")
        if primary and primary not in _HEX_TO_COLOR_SCHEME:
            raise RuntimeError(
                f"Cannot downgrade: CV presentation {presentation['cv_id']} uses a custom primary color."
            )
        font = overrides.get("font_family", "INTER")
        if font not in {"INTER", "ARIAL", "TIMES_NEW_ROMAN"}:
            raise RuntimeError(
                f"Cannot downgrade: CV presentation {presentation['cv_id']} uses font {font}."
            )
        legacy_rows.append(
            {
                "cv_id": presentation["cv_id"],
                "color_scheme": _HEX_TO_COLOR_SCHEME.get(primary, "DEFAULT"),
                "font_family": font,
                "section_visibility": overrides.get("section_visibility") or {
                    "summary": True,
                    "experience": True,
                    "education": True,
                    "skills": True,
                    "projects": True,
                    "certificates": True,
                    "languages": True,
                },
            }
        )

    bind.execute(sa.text("CREATE TYPE cvcolorscheme AS ENUM ('DEFAULT', 'BLUE', 'SLATE', 'TEAL')"))
    bind.execute(sa.text("CREATE TYPE cvpresentationfontfamily AS ENUM ('INTER', 'ARIAL', 'TIMES_NEW_ROMAN')"))
    bind.execute(sa.text("ALTER TABLE cv_presentations ADD COLUMN color_scheme cvcolorscheme"))
    bind.execute(sa.text("ALTER TABLE cv_presentations ADD COLUMN font_family cvpresentationfontfamily"))
    op.add_column("cv_presentations", sa.Column("section_visibility", postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    for row in legacy_rows:
        bind.execute(
            sa.text(
                "UPDATE cv_presentations SET color_scheme = CAST(:color_scheme AS cvcolorscheme), "
                "font_family = CAST(:font_family AS cvpresentationfontfamily), "
                "section_visibility = CAST(:section_visibility AS jsonb) WHERE cv_id = :cv_id"
            ),
            {**row, "section_visibility": json.dumps(row["section_visibility"])},
        )
    bind.execute(sa.text("ALTER TABLE cv_presentations ALTER COLUMN color_scheme SET NOT NULL"))
    bind.execute(sa.text("ALTER TABLE cv_presentations ALTER COLUMN color_scheme SET DEFAULT 'DEFAULT'"))
    bind.execute(sa.text("ALTER TABLE cv_presentations ALTER COLUMN font_family SET NOT NULL"))
    bind.execute(sa.text("ALTER TABLE cv_presentations ALTER COLUMN font_family SET DEFAULT 'INTER'"))
    op.alter_column(
        "cv_presentations",
        "section_visibility",
        nullable=False,
        server_default=sa.text(
            "jsonb_build_object('summary', true, 'experience', true, 'education', true, "
            "'skills', true, 'projects', true, 'certificates', true, 'languages', true)"
        ),
    )
    op.drop_column("cv_presentations", "candidate_overrides")
    op.drop_column("cv_presentations", "template_config_snapshot")
    bind.execute(
        sa.text(
            "UPDATE cv_templates SET theme_config = theme_config "
            "- 'secondary_color' - 'line_spacing' - 'default_section_visibility'"
        )
    )
