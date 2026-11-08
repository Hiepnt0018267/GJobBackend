from pathlib import Path
import uuid

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.core.config import settings
from app.core.database import engine


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PREVIOUS_REVISION = "d1f4a7c9b2e6"
CURRENT_REVISION = "e5f7a9c1b3d5"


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


def test_experience_level_backfill_migration_upgrade_and_downgrade():
    job_senior_id = uuid.uuid4()
    job_lead_id = uuid.uuid4()
    job_manager_id = uuid.uuid4()
    job_entry_id = uuid.uuid4()
    job_mid_id = uuid.uuid4()
    job_existing_level_id = uuid.uuid4()
    job_both_null_id = uuid.uuid4()

    try:
        # 1. Downgrade to previous revision
        _migrate("downgrade", PREVIOUS_REVISION)

        # 2. Insert test rows representing all permutations before backfill
        with engine.begin() as conn:
            # Row 1: SENIOR with level=NULL -> Should backfill to SENIOR
            conn.execute(
                text(
                    "INSERT INTO jobs (id, title, description, company_name, salary_currency, vacancies, "
                    "experience_level, level, status, created_at, updated_at) "
                    "VALUES (:id, 'Senior Dev', 'Desc', 'Acme', 'VND', 1, 'SENIOR', NULL, 'APPROVED', now(), now())"
                ),
                {"id": job_senior_id},
            )
            # Row 2: LEAD with level=NULL -> Should backfill to LEAD
            conn.execute(
                text(
                    "INSERT INTO jobs (id, title, description, company_name, salary_currency, vacancies, "
                    "experience_level, level, status, created_at, updated_at) "
                    "VALUES (:id, 'Tech Lead', 'Desc', 'Acme', 'VND', 1, 'LEAD', NULL, 'APPROVED', now(), now())"
                ),
                {"id": job_lead_id},
            )
            # Row 3: MANAGER with level=NULL -> Should backfill to MANAGER
            conn.execute(
                text(
                    "INSERT INTO jobs (id, title, description, company_name, salary_currency, vacancies, "
                    "experience_level, level, status, created_at, updated_at) "
                    "VALUES (:id, 'Engineering Manager', 'Desc', 'Acme', 'VND', 1, 'MANAGER', NULL, 'APPROVED', now(), now())"
                ),
                {"id": job_manager_id},
            )
            # Row 4: ENTRY with level=NULL -> Should NOT backfill (must remain NULL)
            conn.execute(
                text(
                    "INSERT INTO jobs (id, title, description, company_name, salary_currency, vacancies, "
                    "experience_level, level, status, created_at, updated_at) "
                    "VALUES (:id, 'Entry Dev', 'Desc', 'Acme', 'VND', 1, 'ENTRY', NULL, 'APPROVED', now(), now())"
                ),
                {"id": job_entry_id},
            )
            # Row 5: MID with level=NULL -> Should NOT backfill (must remain NULL)
            conn.execute(
                text(
                    "INSERT INTO jobs (id, title, description, company_name, salary_currency, vacancies, "
                    "experience_level, level, status, created_at, updated_at) "
                    "VALUES (:id, 'Mid Dev', 'Desc', 'Acme', 'VND', 1, 'MID', NULL, 'APPROVED', now(), now())"
                ),
                {"id": job_mid_id},
            )
            # Row 6: Existing level=JUNIOR, experience_level=SENIOR -> Must NOT overwrite existing level
            conn.execute(
                text(
                    "INSERT INTO jobs (id, title, description, company_name, salary_currency, vacancies, "
                    "experience_level, level, status, created_at, updated_at) "
                    "VALUES (:id, 'Junior with Senior tag', 'Desc', 'Acme', 'VND', 1, 'SENIOR', 'JUNIOR', 'APPROVED', now(), now())"
                ),
                {"id": job_existing_level_id},
            )
            # Row 7: Both NULL -> Must remain NULL
            conn.execute(
                text(
                    "INSERT INTO jobs (id, title, description, company_name, salary_currency, vacancies, "
                    "experience_level, level, status, created_at, updated_at) "
                    "VALUES (:id, 'No Level Info', 'Desc', 'Acme', 'VND', 1, NULL, NULL, 'APPROVED', now(), now())"
                ),
                {"id": job_both_null_id},
            )

        # 3. Upgrade to head (e5f7a9c1b3d5)
        _migrate("upgrade", "head")

        # 4. Verify post-upgrade state
        with engine.connect() as conn:
            # Check SENIOR backfill
            senior_level = conn.execute(
                text("SELECT level::text FROM jobs WHERE id = :id"), {"id": job_senior_id}
            ).scalar_one()
            assert senior_level == "SENIOR"

            # Check LEAD backfill
            lead_level = conn.execute(
                text("SELECT level::text FROM jobs WHERE id = :id"), {"id": job_lead_id}
            ).scalar_one()
            assert lead_level == "LEAD"

            # Check MANAGER backfill
            manager_level = conn.execute(
                text("SELECT level::text FROM jobs WHERE id = :id"), {"id": job_manager_id}
            ).scalar_one()
            assert manager_level == "MANAGER"

            # Check ENTRY not backfilled
            entry_level = conn.execute(
                text("SELECT level::text FROM jobs WHERE id = :id"), {"id": job_entry_id}
            ).scalar_one()
            assert entry_level is None

            # Check MID not backfilled
            mid_level = conn.execute(
                text("SELECT level::text FROM jobs WHERE id = :id"), {"id": job_mid_id}
            ).scalar_one()
            assert mid_level is None

            # Check existing level was not overwritten
            existing_level = conn.execute(
                text("SELECT level::text FROM jobs WHERE id = :id"), {"id": job_existing_level_id}
            ).scalar_one()
            assert existing_level == "JUNIOR"

            # Check both NULL remains NULL
            both_null_level = conn.execute(
                text("SELECT level::text FROM jobs WHERE id = :id"), {"id": job_both_null_id}
            ).scalar_one()
            assert both_null_level is None

        # 5. Test idempotency: Running upgrade again produces no error and preserves data
        _migrate("upgrade", "head")
        with engine.connect() as conn:
            assert conn.execute(
                text("SELECT level::text FROM jobs WHERE id = :id"), {"id": job_senior_id}
            ).scalar_one() == "SENIOR"

        # 6. Test downgrade
        _migrate("downgrade", PREVIOUS_REVISION)

    finally:
        # Revert to head and cleanup test rows
        _migrate("upgrade", "head")
        with engine.begin() as conn:
            conn.execute(
                text(
                    "DELETE FROM jobs WHERE id IN (:id1, :id2, :id3, :id4, :id5, :id6, :id7)"
                ),
                {
                    "id1": job_senior_id,
                    "id2": job_lead_id,
                    "id3": job_manager_id,
                    "id4": job_entry_id,
                    "id5": job_mid_id,
                    "id6": job_existing_level_id,
                    "id7": job_both_null_id,
                },
            )

