"""TEST-DB-only migration contract for CV-TEMPLATE-CONFIG-01 v2."""

from copy import deepcopy
from pathlib import Path
import json

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.core.config import settings
from app.core.database import engine


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PREVIOUS_REVISION = "d8e3f5a7b9c1"
NEW_REVISION = "e9f4a6b8c0d2"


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


def _database() -> str:
    with engine.connect() as connection:
        return connection.execute(text("SELECT current_database()" )).scalar_one()


def test_snapshot_backfill_legacy_override_mapping_and_guarded_downgrade():
    assert _database() == "gjob_db_test"
    original_legacy = None
    cv_id = None
    try:
        _migrate("downgrade", PREVIOUS_REVISION)
        with engine.begin() as connection:
            row = connection.execute(text(
                "SELECT cv_id, color_scheme::text AS color_scheme, "
                "font_family::text AS font_family, section_visibility "
                "FROM cv_presentations ORDER BY cv_id LIMIT 1"
            )).mappings().one()
            cv_id = row["cv_id"]
            original_legacy = dict(row)
            legacy_visibility = dict(row["section_visibility"])
            legacy_visibility["projects"] = False
            connection.execute(text(
                "UPDATE cv_presentations SET color_scheme = 'TEAL', font_family = 'ARIAL', "
                "section_visibility = CAST(:visibility AS jsonb) WHERE cv_id = :cv_id"
            ), {"visibility": json.dumps(legacy_visibility), "cv_id": cv_id})

        _migrate("upgrade", NEW_REVISION)
        with engine.connect() as connection:
            row = connection.execute(text(
                "SELECT p.template_config_snapshot, p.candidate_overrides, t.theme_config "
                "FROM cv_presentations p JOIN cv_templates t ON t.id = p.template_id "
                "WHERE p.cv_id = :cv_id"
            ), {"cv_id": cv_id}).mappings().one()
            assert row["template_config_snapshot"] == row["theme_config"]
            assert row["candidate_overrides"]["primary_color"] == "#0F766E"
            assert row["candidate_overrides"]["font_family"] == "ARIAL"
            assert row["candidate_overrides"]["section_visibility"]["projects"] is False

        with engine.begin() as connection:
            safe_overrides = deepcopy(row["candidate_overrides"])
            unsafe_overrides = {**safe_overrides, "secondary_color": "#123456"}
            connection.execute(text(
                "UPDATE cv_presentations SET candidate_overrides = CAST(:overrides AS jsonb) WHERE cv_id = :cv_id"
            ), {"overrides": json.dumps(unsafe_overrides), "cv_id": cv_id})
        with pytest.raises(RuntimeError, match="uses new overrides"):
            _migrate("downgrade", PREVIOUS_REVISION)
        with engine.begin() as connection:
            connection.execute(text(
                "UPDATE cv_presentations SET candidate_overrides = CAST(:overrides AS jsonb) WHERE cv_id = :cv_id"
            ), {"overrides": json.dumps(safe_overrides), "cv_id": cv_id})

        _migrate("downgrade", PREVIOUS_REVISION)
        with engine.connect() as connection:
            round_trip = connection.execute(text(
                "SELECT color_scheme::text AS color_scheme, font_family::text AS font_family, "
                "section_visibility FROM cv_presentations WHERE cv_id = :cv_id"
            ), {"cv_id": cv_id}).mappings().one()
            assert round_trip["color_scheme"] == "TEAL"
            assert round_trip["font_family"] == "ARIAL"
            assert round_trip["section_visibility"]["projects"] is False

        with engine.begin() as connection:
            connection.execute(text(
                "UPDATE cv_presentations SET color_scheme = CAST(:color AS cvcolorscheme), "
                "font_family = CAST(:font AS cvpresentationfontfamily), "
                "section_visibility = CAST(:visibility AS jsonb) WHERE cv_id = :cv_id"
            ), {
                "color": original_legacy["color_scheme"],
                "font": original_legacy["font_family"],
                "visibility": json.dumps(original_legacy["section_visibility"]),
                "cv_id": cv_id,
            })
        _migrate("upgrade", NEW_REVISION)
    finally:
        _migrate("upgrade", "head")
        assert _database() == "gjob_db_test"
