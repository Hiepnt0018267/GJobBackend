"""TEST-DB-only migration contract for removing legacy Modern, Classic, Minimal renderers."""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from app.core.config import settings


PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEST_ENGINE = create_engine(str(settings.TEST_DATABASE_URL))
PREVIOUS_REVISION = "f3c7d9e1a4b6"
NEW_REVISION = "f4d8e2a6c1b3"
PREVIOUS_LAYOUTS = [
    "MODERN", "CLASSIC", "MINIMAL", "SIMPLE_SINGLE_COLUMN",
    "PROFESSIONAL_SIDEBAR", "PROFESSIONAL_CLEAN_RIGHT_SIDEBAR",
    "CREATIVE_DARK_COLUMNS", "FIGMA_A4_PROFILE_TIMELINE",
    "FIGMA_CLEAN_SIDEBAR", "FIGMA_MINIMAL_EDITORIAL",
]
TARGET_LAYOUTS = [
    "SIMPLE_SINGLE_COLUMN", "PROFESSIONAL_SIDEBAR",
    "PROFESSIONAL_CLEAN_RIGHT_SIDEBAR", "CREATIVE_DARK_COLUMNS",
    "FIGMA_A4_PROFILE_TIMELINE", "FIGMA_CLEAN_SIDEBAR",
    "FIGMA_MINIMAL_EDITORIAL",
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
    with TEST_ENGINE.connect() as connection:
        assert connection.execute(text("SELECT current_database()" )).scalar_one() == "gjob_db_test"
        return list(connection.execute(text(
            "SELECT enumlabel FROM pg_enum JOIN pg_type ON pg_type.oid = pg_enum.enumtypid "
            "WHERE pg_type.typname = 'cvtemplatelayoutkey' ORDER BY enumsortorder"
        )).scalars())


def test_remove_legacy_layouts_migration_round_trip():
    try:
        _migrate("downgrade", PREVIOUS_REVISION)
        assert _enum_values() == PREVIOUS_LAYOUTS
        _migrate("upgrade", NEW_REVISION)
        assert _enum_values() == TARGET_LAYOUTS
        _migrate("downgrade", PREVIOUS_REVISION)
        assert _enum_values() == PREVIOUS_LAYOUTS
        _migrate("upgrade", NEW_REVISION)
        assert _enum_values() == TARGET_LAYOUTS
    finally:
        _migrate("upgrade", "head")

