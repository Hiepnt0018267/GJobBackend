from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from app.core.config import settings
from app.core.database import engine


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PREVIOUS_REVISION = "e5f7a9c1b3d5"
FOLLOW_REVISION = "f6c8e0a2b4d1"
TABLE = "candidate_company_follows"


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


def test_candidate_company_follow_migration_round_trip():
    try:
        _migrate("downgrade", PREVIOUS_REVISION)
        assert TABLE not in inspect(engine).get_table_names()

        _migrate("upgrade", FOLLOW_REVISION)
        inspector = inspect(engine)
        assert TABLE in inspector.get_table_names()
        columns = {column["name"]: column for column in inspector.get_columns(TABLE)}
        assert set(columns) == {
            "id",
            "candidate_id",
            "recruiter_profile_id",
            "created_at",
        }
        assert columns["created_at"]["nullable"] is False

        unique_constraints = {
            item["name"]: set(item["column_names"])
            for item in inspector.get_unique_constraints(TABLE)
        }
        assert unique_constraints["uq_candidate_company_follows_candidate_profile"] == {
            "candidate_id",
            "recruiter_profile_id",
        }

        foreign_keys = {item["name"]: item for item in inspector.get_foreign_keys(TABLE)}
        assert foreign_keys["fk_candidate_company_follows_candidate"]["referred_table"] == "users"
        assert foreign_keys["fk_candidate_company_follows_candidate"]["options"]["ondelete"] == "CASCADE"
        assert foreign_keys["fk_candidate_company_follows_profile"]["referred_table"] == "recruiter_profiles"
        assert foreign_keys["fk_candidate_company_follows_profile"]["options"]["ondelete"] == "CASCADE"

        indexes = {item["name"]: item["column_names"] for item in inspector.get_indexes(TABLE)}
        assert indexes["ix_candidate_company_follows_candidate_created_at"] == [
            "candidate_id",
            "created_at",
        ]
        assert indexes["ix_candidate_company_follows_recruiter_profile_id"] == [
            "recruiter_profile_id",
        ]

        _migrate("downgrade", PREVIOUS_REVISION)
        assert TABLE not in inspect(engine).get_table_names()
    finally:
        _migrate("upgrade", "head")
