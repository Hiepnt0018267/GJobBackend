"""TEST-DB-only migration contract for removing the unused Figma A4 timeline renderer."""

from pathlib import Path
import uuid

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from app.core.config import settings


PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEST_ENGINE = create_engine(str(settings.TEST_DATABASE_URL))
PREVIOUS_REVISION = "f2b6c8d0e3a5"
NEW_REVISION = "f3c7d9e1a4b6"
REMOVED_LAYOUT = "FIGMA_A4_TIMELINE"
CURRENT_LAYOUTS = [
    "MODERN", "CLASSIC", "MINIMAL", "SIMPLE_SINGLE_COLUMN",
    "PROFESSIONAL_SIDEBAR", "PROFESSIONAL_CLEAN_RIGHT_SIDEBAR",
    "CREATIVE_DARK_COLUMNS", REMOVED_LAYOUT, "FIGMA_A4_PROFILE_TIMELINE",
    "FIGMA_CLEAN_SIDEBAR", "FIGMA_MINIMAL_EDITORIAL",
]
TARGET_LAYOUTS = [value for value in CURRENT_LAYOUTS if value != REMOVED_LAYOUT]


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


def test_remove_figma_a4_timeline_round_trip_and_in_use_guard():
    template_id = uuid.uuid4()
    try:
        _migrate("downgrade", PREVIOUS_REVISION)
        assert _enum_values() == CURRENT_LAYOUTS

        with TEST_ENGINE.begin() as connection:
            connection.execute(text(
                "INSERT INTO cv_templates "
                "(id, code, name, layout_key, theme_config, is_active, is_deleted, "
                "is_featured, sort_order, created_at, updated_at) "
                "VALUES (:id, :code, '__removed_figma_timeline__', :layout, '{}'::jsonb, "
                "true, false, false, 999, now(), now())"
            ), {"id": template_id, "code": f"REMOVED_FIGMA_{template_id.hex.upper()}", "layout": REMOVED_LAYOUT})

        with pytest.raises(RuntimeError, match="templates still use it"):
            _migrate("upgrade", NEW_REVISION)

        with TEST_ENGINE.begin() as connection:
            connection.execute(text("DELETE FROM cv_templates WHERE id = :id"), {"id": template_id})
        _migrate("upgrade", NEW_REVISION)
        assert _enum_values() == TARGET_LAYOUTS
        _migrate("downgrade", PREVIOUS_REVISION)
        assert _enum_values() == CURRENT_LAYOUTS
        _migrate("upgrade", NEW_REVISION)
        assert _enum_values() == TARGET_LAYOUTS
    finally:
        _migrate("upgrade", "head")
        with TEST_ENGINE.begin() as connection:
            connection.execute(text("DELETE FROM cv_templates WHERE id = :id"), {"id": template_id})
