"""TEST-DB-only migration contract for CV-TEMPLATE-01 v2."""

from pathlib import Path
import uuid

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.core.config import settings
from app.core.database import engine


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PREVIOUS_REVISION = "a6c1e9f4b2d8"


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


def test_code_and_taxonomy_round_trip_is_deterministic_without_cv_data_loss():
    legacy_id = uuid.uuid4()
    expected_code = f"LEGACY_{legacy_id.hex.upper()}"
    try:
        _migrate("downgrade", PREVIOUS_REVISION)
        with engine.begin() as connection:
            connection.execute(text(
                "INSERT INTO cv_templates "
                "(id, name, description, layout_key, theme_config, is_active, is_deleted, is_featured, sort_order, created_at, updated_at) "
                "VALUES (:id, '__migration_taxonomy__', NULL, 'MODERN', "
                "'{\"primary_color\":\"#2563EB\",\"font_family\":\"INTER\",\"font_scale\":\"NORMAL\",\"section_spacing\":\"NORMAL\",\"heading_style\":\"SOLID\"}'::jsonb, "
                "true, false, false, 999, now(), now())"
            ), {"id": legacy_id})

        _migrate("upgrade", "head")
        with engine.connect() as connection:
            assert connection.execute(text("SELECT code FROM cv_templates WHERE id = :id"), {"id": legacy_id}).scalar_one() == expected_code
            assert connection.execute(text("SELECT count(*) FROM cv_industry_groups")).scalar_one() == 22
            assert connection.execute(text("SELECT count(*) FROM cv_job_positions")).scalar_one() == 142
            defaults = dict(connection.execute(text(
                "SELECT id::text, code FROM cv_templates WHERE id IN "
                "('20000000-0000-0000-0000-000000000001', '10000000-0000-0000-0000-000000000002', '10000000-0000-0000-0000-000000000003')"
            )).all())
            assert set(defaults.values()) == {"GENERAL_MODERN_01", "GENERAL_CLASSIC_01", "GENERAL_MINIMAL_01"}

        _migrate("downgrade", PREVIOUS_REVISION)
        with engine.connect() as connection:
            assert connection.execute(text("SELECT count(*) FROM cv_templates WHERE id = :id"), {"id": legacy_id}).scalar_one() == 1
            assert connection.execute(text("SELECT count(*) FROM information_schema.tables WHERE table_name = 'cv_template_styles'")).scalar_one() == 0

        _migrate("upgrade", "head")
        with engine.connect() as connection:
            assert connection.execute(text("SELECT code FROM cv_templates WHERE id = :id"), {"id": legacy_id}).scalar_one() == expected_code
            assert connection.execute(text("SELECT count(*) FROM cv_industry_groups")).scalar_one() == 22
    finally:
        _migrate("upgrade", "head")
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM cv_templates WHERE id = :id"), {"id": legacy_id})
