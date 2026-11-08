"""TEST-DB-only migration contract for the editorial portrait renderer."""

from pathlib import Path
import uuid

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from app.core.config import settings


PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEST_ENGINE = create_engine(str(settings.TEST_DATABASE_URL))
PREVIOUS_REVISION = "f7a1c3e5b9d2"
NEW_REVISION = "f8b2d4e6a1c3"
EXISTING_LAYOUTS = [
    "SIMPLE_SINGLE_COLUMN", "PROFESSIONAL_SIDEBAR",
    "PROFESSIONAL_CLEAN_RIGHT_SIDEBAR", "CREATIVE_DARK_COLUMNS",
    "FIGMA_A4_PROFILE_TIMELINE", "FIGMA_PURPLE_PROFILE", "FIGMA_CLEAN_SIDEBAR",
    "FIGMA_MONOCHROME_PORTRAIT",
]
NEW_LAYOUT = "FIGMA_EDITORIAL_PORTRAIT"
ALL_LAYOUTS = EXISTING_LAYOUTS + [NEW_LAYOUT]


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
        assert connection.execute(text("SELECT current_database()")).scalar_one() == "gjob_db_test"
        return list(connection.execute(text(
            "SELECT enumlabel FROM pg_enum JOIN pg_type ON pg_type.oid = pg_enum.enumtypid "
            "WHERE pg_type.typname = 'cvtemplatelayoutkey' ORDER BY enumsortorder"
        )).scalars())


def test_figma_editorial_portrait_round_trip_and_in_use_guard():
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
                "VALUES (:id, :code, '__figma_editorial_portrait_migration__', :layout, "
                "'{}'::jsonb, true, false, false, 999, now(), now())"
            ), {"id": template_id, "code": f"FIGMA_EDITORIAL_{template_id.hex.upper()}", "layout": NEW_LAYOUT})

        with pytest.raises(RuntimeError, match="templates use it"):
            _migrate("downgrade", PREVIOUS_REVISION)

        with TEST_ENGINE.begin() as connection:
            connection.execute(text("DELETE FROM cv_templates WHERE id = :id"), {"id": template_id})
        _migrate("downgrade", PREVIOUS_REVISION)
        assert _enum_values() == EXISTING_LAYOUTS
        _migrate("upgrade", NEW_REVISION)
        assert _enum_values() == ALL_LAYOUTS
    finally:
        with TEST_ENGINE.begin() as connection:
            connection.execute(text("DELETE FROM cv_templates WHERE id = :id"), {"id": template_id})
        _migrate("upgrade", "head")
