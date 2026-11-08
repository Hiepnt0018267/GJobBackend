from pathlib import Path
import uuid

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.core.config import settings
from app.core.database import engine


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PREVIOUS_REVISION = "a1d4f6b8c0e2"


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


def test_nullable_taxonomy_links_round_trip_without_backfilling_legacy_jobs():
    legacy_job_id = uuid.uuid4()
    try:
        _migrate("downgrade", PREVIOUS_REVISION)
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO jobs "
                    "(id, title, description, company_name, salary_currency, vacancies, "
                    "status, created_at, updated_at) "
                    "VALUES (:id, 'Legacy Job', 'Legacy description', 'Synthetic Employer', "
                    "'VND', 1, 'PENDING', now(), now())"
                ),
                {"id": legacy_job_id},
            )

        _migrate("upgrade", "head")
        with engine.connect() as connection:
            row = connection.execute(
                text(
                    "SELECT industry_group_id, job_position_id "
                    "FROM jobs WHERE id = :id"
                ),
                {"id": legacy_job_id},
            ).one()
            assert row.industry_group_id is None
            assert row.job_position_id is None

            indexes = {
                value
                for value in connection.execute(
                    text(
                        "SELECT indexname FROM pg_indexes "
                        "WHERE schemaname = current_schema() AND tablename = 'jobs'"
                    )
                ).scalars()
            }
            assert {
                "ix_jobs_industry_group_id",
                "ix_jobs_job_position_id",
            }.issubset(indexes)

            foreign_keys = {
                value
                for value in connection.execute(
                    text(
                        "SELECT conname FROM pg_constraint "
                        "WHERE conrelid = 'jobs'::regclass AND contype = 'f'"
                    )
                ).scalars()
            }
            assert {
                "fk_jobs_industry_group_id_cv_industry_groups",
                "fk_jobs_job_position_id_cv_job_positions",
            }.issubset(foreign_keys)

        _migrate("downgrade", PREVIOUS_REVISION)
        with engine.connect() as connection:
            assert connection.execute(
                text("SELECT count(*) FROM jobs WHERE id = :id"),
                {"id": legacy_job_id},
            ).scalar_one() == 1
            columns = {
                value
                for value in connection.execute(
                    text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_schema = current_schema() AND table_name = 'jobs'"
                    )
                ).scalars()
            }
            assert "industry_group_id" not in columns
            assert "job_position_id" not in columns
    finally:
        _migrate("upgrade", "head")
        with engine.begin() as connection:
            connection.execute(
                text("DELETE FROM jobs WHERE id = :id"),
                {"id": legacy_job_id},
            )
