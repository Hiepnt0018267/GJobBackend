"""TEST-DB-only migration contract for removing Figma Minimal Editorial."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from app.core.config import settings


PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEST_ENGINE = create_engine(str(settings.TEST_DATABASE_URL))
PREVIOUS_REVISION = "f4d8e0a2b5c7"
NEW_REVISION = "f6e9a1b3c5d7"
REMOVED_LAYOUT = "FIGMA_MINIMAL_EDITORIAL"
CURRENT_LAYOUTS = [
    "SIMPLE_SINGLE_COLUMN", "PROFESSIONAL_SIDEBAR",
    "PROFESSIONAL_CLEAN_RIGHT_SIDEBAR", "CREATIVE_DARK_COLUMNS",
    "FIGMA_A4_PROFILE_TIMELINE", "FIGMA_PURPLE_PROFILE",
    "FIGMA_CLEAN_SIDEBAR", REMOVED_LAYOUT,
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


def _template_count() -> int:
    with TEST_ENGINE.connect() as connection:
        return connection.execute(
            text("SELECT count(1) FROM cv_templates WHERE layout_key::text = :layout_key"),
            {"layout_key": REMOVED_LAYOUT},
        ).scalar_one()


def test_remove_figma_minimal_editorial_round_trip():
    try:
        _migrate("downgrade", PREVIOUS_REVISION)
        assert _enum_values() == CURRENT_LAYOUTS
        assert _template_count() >= 1
        _migrate("upgrade", NEW_REVISION)
        assert _enum_values() == TARGET_LAYOUTS
        assert _template_count() == 0
        _migrate("downgrade", PREVIOUS_REVISION)
        assert _enum_values() == CURRENT_LAYOUTS
        assert _template_count() >= 1
        _migrate("upgrade", NEW_REVISION)
        assert _enum_values() == TARGET_LAYOUTS
    finally:
        _migrate("upgrade", "head")
