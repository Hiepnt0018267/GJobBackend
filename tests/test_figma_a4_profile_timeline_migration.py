"""TEST-DB-only migration contract for the Figma A4 profile timeline renderer."""

from pathlib import Path
import uuid

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from app.core.config import settings


PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEST_ENGINE = create_engine(str(settings.TEST_DATABASE_URL))
PREVIOUS_REVISION = "f1a5b7c9d2e4"
NEW_REVISION = "f2b6c8d0e3a5"
EXISTING_LAYOUTS = [
    "MODERN", "CLASSIC", "MINIMAL", "SIMPLE_SINGLE_COLUMN",
    "PROFESSIONAL_SIDEBAR", "PROFESSIONAL_CLEAN_RIGHT_SIDEBAR",
    "CREATIVE_DARK_COLUMNS", "FIGMA_A4_TIMELINE", "FIGMA_CLEAN_SIDEBAR",
    "FIGMA_MINIMAL_EDITORIAL",
]
NEW_LAYOUT = "FIGMA_A4_PROFILE_TIMELINE"
ALL_LAYOUTS = EXISTING_LAYOUTS[:8] + [NEW_LAYOUT] + EXISTING_LAYOUTS[8:]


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
    with TEST_ENGINE.connect() as connection:
        assert connection.execute(text("SELECT current_database()" )).scalar_one() == "gjob_db_test"
        return list(connection.execute(text(
            "SELECT enumlabel FROM pg_enum JOIN pg_type ON pg_type.oid = pg_enum.enumtypid "
            "WHERE pg_type.typname = 'cvtemplatelayoutkey' ORDER BY enumsortorder"
        )).scalars())


def test_figma_a4_profile_timeline_enum_round_trip_and_in_use_guard():
    template_id = uuid.uuid4()
    try:
        _migrate("downgrade", PREVIOUS_REVISION)
        assert _enum_values() == EXISTING_LAYOUTS
        _migrate("upgrade", NEW_REVISION)
        assert _enum_values() == ALL_LAYOUTS

        with TEST_ENGINE.begin() as connection:
            connection.execute(text(
                "INSERT INTO cv_templates "
                "(id, code, name, layout_key, theme_config, is_active, is_deleted, "
                "is_featured, sort_order, created_at, updated_at) "
                "VALUES (:id, :code, '__figma_profile_timeline_migration__', :layout, "
                "'{}'::jsonb, true, false, false, 999, now(), now())"
            ), {"id": template_id, "code": f"FIGMA_PROFILE_{template_id.hex.upper()}", "layout": NEW_LAYOUT})

        with pytest.raises(RuntimeError, match="templates use it"):
            _migrate("downgrade", PREVIOUS_REVISION)

        with TEST_ENGINE.begin() as connection:
            connection.execute(text("DELETE FROM cv_templates WHERE id = :id"), {"id": template_id})
        _migrate("downgrade", PREVIOUS_REVISION)
        assert _enum_values() == EXISTING_LAYOUTS
        _migrate("upgrade", NEW_REVISION)
        assert _enum_values() == ALL_LAYOUTS
    finally:
        _migrate("upgrade", "head")
        with TEST_ENGINE.begin() as connection:
            connection.execute(text("DELETE FROM cv_templates WHERE id = :id"), {"id": template_id})
