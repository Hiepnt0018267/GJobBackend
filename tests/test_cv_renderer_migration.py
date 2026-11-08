"""TEST-DB-only migration contract for CV-TEMPLATE-RENDERER-01 v2."""

from pathlib import Path
import uuid

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.core.config import settings
from app.core.database import engine


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PREVIOUS_REVISION = "c7d2e4f6a8b0"
NEW_REVISION = "d8e3f5a7b9c1"
ALL_LAYOUTS = [
    "MODERN", "CLASSIC", "MINIMAL", "SIMPLE_SINGLE_COLUMN",
    "PROFESSIONAL_SIDEBAR", "PROFESSIONAL_CLEAN_RIGHT_SIDEBAR", "CREATIVE_DARK_COLUMNS",
]


def _config() -> Config:
    config = Config()
    config.set_main_option("script_location", str(PROJECT_ROOT / "migrations"))
    return config


def _migrate(direction: str, revision: str) -> None:
    original_url = settings.DATABASE_URL
    settings.DATABASE_URL = str(settings.TEST_DATABASE_URL)
    try:
        getattr(command, direction)(_config(), revision)
    finally:
        settings.DATABASE_URL = original_url


def _enum_values() -> list[str]:
    with engine.connect() as connection:
        assert connection.execute(text("SELECT current_database()" )).scalar_one() == "gjob_db_test"
        return list(connection.execute(text(
            "SELECT enumlabel FROM pg_enum JOIN pg_type ON pg_type.oid = pg_enum.enumtypid "
            "WHERE pg_type.typname = 'cvtemplatelayoutkey' ORDER BY enumsortorder"
        )).scalars())


def test_renderer_enum_round_trip_and_in_use_downgrade_guard():
    template_id = uuid.uuid4()
    try:
        _migrate("downgrade", PREVIOUS_REVISION)
        assert _enum_values() == ["MODERN", "CLASSIC", "MINIMAL"]
        _migrate("upgrade", NEW_REVISION)
        assert _enum_values() == ALL_LAYOUTS

        with engine.begin() as connection:
            connection.execute(text(
                "INSERT INTO cv_templates "
                "(id, code, name, layout_key, theme_config, is_active, is_deleted, is_featured, sort_order, created_at, updated_at) "
                "VALUES (:id, :code, '__renderer_migration__', 'SIMPLE_SINGLE_COLUMN', "
                "'{\"primary_color\":\"#334155\",\"font_family\":\"INTER\",\"font_scale\":\"NORMAL\",\"section_spacing\":\"NORMAL\",\"heading_style\":\"UNDERLINE\"}'::jsonb, "
                "true, false, false, 999, now(), now())"
            ), {"id": template_id, "code": f"RENDERER_{template_id.hex.upper()}"})

        with pytest.raises(RuntimeError, match="templates use new renderer keys"):
            _migrate("downgrade", PREVIOUS_REVISION)

        with engine.begin() as connection:
            connection.execute(text("DELETE FROM cv_templates WHERE id = :id"), {"id": template_id})
        _migrate("downgrade", PREVIOUS_REVISION)
        assert _enum_values() == ["MODERN", "CLASSIC", "MINIMAL"]
        _migrate("upgrade", NEW_REVISION)
        assert _enum_values() == ALL_LAYOUTS
    finally:
        _migrate("upgrade", "head")
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM cv_templates WHERE id = :id"), {"id": template_id})
