"""TEST-DB-only contract for the 142-role, three-style CV catalog."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

from app.core.config import settings


PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEST_ENGINE = create_engine(str(settings.TEST_DATABASE_URL))
PREVIOUS_REVISION = "f8b2d4e6a1c3"
NEW_REVISION = "f9c3e5a7b2d4"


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


def test_role_catalog_round_trip_has_142_positions_three_styles_and_all_renderers():
    try:
        _migrate("downgrade", PREVIOUS_REVISION)
        with TEST_ENGINE.connect() as connection:
            baseline_templates = connection.execute(text("SELECT count(*) FROM cv_templates")).scalar_one()

        _migrate("upgrade", NEW_REVISION)
        with TEST_ENGINE.connect() as connection:
            assert connection.execute(text(
                "SELECT count(*) FROM cv_templates WHERE code LIKE 'ROLE_G%_P%_%'"
            )).scalar_one() == 426
            assert connection.execute(text(
                "SELECT count(DISTINCT ctp.job_position_id) FROM cv_template_positions ctp "
                "JOIN cv_templates ct ON ct.id = ctp.template_id WHERE ct.code LIKE 'ROLE_G%_P%_%'"
            )).scalar_one() == 142
            assert connection.execute(text(
                "SELECT count(*) FROM cv_industry_groups"
            )).scalar_one() == 22
            assert connection.execute(text(
                "SELECT count(*) FROM cv_job_positions"
            )).scalar_one() == 142
            assert dict(connection.execute(text(
                "SELECT style::text, count(*) FROM cv_template_styles cts "
                "JOIN cv_templates ct ON ct.id = cts.template_id "
                "WHERE ct.code LIKE 'ROLE_G%_P%_%' GROUP BY style::text"
            )).all()) == {"MINIMAL": 142, "CREATIVE": 142, "PROFESSIONAL": 142}
            layout_counts = dict(connection.execute(text(
                "SELECT layout_key::text, count(*) FROM cv_templates "
                "WHERE code LIKE 'ROLE_G%_P%_%' GROUP BY layout_key::text"
            )).all())
            assert len(layout_counts) == 9
            assert sum(layout_counts.values()) == 426
            assert max(layout_counts.values()) - min(layout_counts.values()) <= 2
            assert connection.execute(text(
                "SELECT count(*) FROM cv_templates ct "
                "JOIN cv_template_industries cti ON cti.template_id = ct.id "
                "JOIN cv_industry_groups cig ON cig.id = cti.industry_group_id "
                "WHERE ct.code LIKE 'ROLE_G%_P%_%' AND cig.code = 'STUDENT_INTERN_FRESHER'"
            )).scalar_one() == 18

        _migrate("downgrade", PREVIOUS_REVISION)
        with TEST_ENGINE.connect() as connection:
            assert connection.execute(text(
                "SELECT count(*) FROM cv_templates WHERE code LIKE 'ROLE_G%_P%_%'"
            )).scalar_one() == 0
            assert connection.execute(text("SELECT count(*) FROM cv_templates")).scalar_one() == baseline_templates
            assert connection.execute(text("SELECT count(*) FROM cv_industry_groups")).scalar_one() == 8

        _migrate("upgrade", NEW_REVISION)
    finally:
        _migrate("upgrade", "head")
