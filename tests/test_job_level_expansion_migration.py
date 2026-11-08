from pathlib import Path
import uuid

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.core.config import settings
from app.core.database import engine


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PREVIOUS_REVISION = "b2e5a7c9d1f3"
OLD_LEVELS = ["INTERN", "JUNIOR", "STAFF", "SENIOR", "LEAD", "MANAGER"]
NEW_LEVELS = [*OLD_LEVELS, "DIRECTOR", "EXECUTIVE"]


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


def _enum_values(connection) -> list[str]:
    return list(
        connection.execute(
            text("SELECT unnest(enum_range(NULL::joblevel))::text")
        ).scalars()
    )


def test_joblevel_enum_round_trip_preserves_old_values_and_does_not_backfill():
    legacy_id = uuid.uuid4()
    director_id = uuid.uuid4()
    executive_id = uuid.uuid4()
    try:
        _migrate("downgrade", PREVIOUS_REVISION)
        with engine.begin() as connection:
            assert _enum_values(connection) == OLD_LEVELS
            connection.execute(
                text(
                    "INSERT INTO jobs "
                    "(id, title, description, company_name, salary_currency, vacancies, "
                    "level, status, created_at, updated_at) "
                    "VALUES (:id, 'Legacy Manager', 'Legacy data', 'Synthetic Employer', "
                    "'VND', 1, 'MANAGER', 'PENDING', now(), now())"
                ),
                {"id": legacy_id},
            )

        _migrate("upgrade", "head")
        with engine.begin() as connection:
            assert _enum_values(connection) == NEW_LEVELS
            assert connection.execute(
                text("SELECT level::text FROM jobs WHERE id = :id"),
                {"id": legacy_id},
            ).scalar_one() == "MANAGER"
            for item_id, level in (
                (director_id, "DIRECTOR"),
                (executive_id, "EXECUTIVE"),
            ):
                connection.execute(
                    text(
                        "INSERT INTO jobs "
                        "(id, title, description, company_name, salary_currency, vacancies, "
                        "level, status, created_at, updated_at) "
                        "VALUES (:id, :title, 'Leadership data', 'Synthetic Employer', "
                        "'VND', 1, CAST(:level AS joblevel), 'PENDING', now(), now())"
                    ),
                    {"id": item_id, "title": f"Synthetic {level}", "level": level},
                )
            connection.execute(
                text("DELETE FROM jobs WHERE id IN (:director, :executive)"),
                {"director": director_id, "executive": executive_id},
            )

        _migrate("downgrade", PREVIOUS_REVISION)
        with engine.connect() as connection:
            assert _enum_values(connection) == OLD_LEVELS
            assert connection.execute(
                text("SELECT level::text FROM jobs WHERE id = :id"),
                {"id": legacy_id},
            ).scalar_one() == "MANAGER"
    finally:
        _migrate("upgrade", "head")
        with engine.begin() as connection:
            connection.execute(
                text("DELETE FROM jobs WHERE id IN (:legacy, :director, :executive)"),
                {
                    "legacy": legacy_id,
                    "director": director_id,
                    "executive": executive_id,
                },
            )
