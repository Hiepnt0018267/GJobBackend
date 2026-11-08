"""TEST-DB-only round-trip coverage for CV-BUILDER-02."""

from datetime import datetime, timezone
from pathlib import Path
import uuid

from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.core.config import settings
from app.core.database import SessionLocal, engine
from app.models.user import User, UserRole


PROJECT_ROOT = Path(__file__).resolve().parents[1]
PREVIOUS_REVISION = "f0b2d5e8c3a7"
TEMPLATE_A = uuid.UUID("20000000-0000-0000-0000-000000000001")
TEMPLATE_B = uuid.UUID("10000000-0000-0000-0000-000000000002")


def _alembic_config() -> Config:
    # Avoid loading alembic.ini's logging config during pytest: fileConfig would
    # replace pytest's capture handlers and leak process-global state.
    config = Config()
    config.set_main_option("script_location", str(PROJECT_ROOT / "migrations"))
    return config


def _migrate(revision: str) -> None:
    original_url = settings.DATABASE_URL
    settings.DATABASE_URL = str(settings.TEST_DATABASE_URL)
    try:
        command.upgrade(_alembic_config(), revision)
    finally:
        settings.DATABASE_URL = original_url


def _downgrade(revision: str) -> None:
    original_url = settings.DATABASE_URL
    settings.DATABASE_URL = str(settings.TEST_DATABASE_URL)
    try:
        command.downgrade(_alembic_config(), revision)
    finally:
        settings.DATABASE_URL = original_url


def test_upgrade_downgrade_reupgrade_preserves_builder_templates() -> None:
    user_id = uuid.uuid4()
    builder_a = uuid.uuid4()
    builder_b = uuid.uuid4()
    uploaded = uuid.uuid4()
    now = datetime.now(timezone.utc)

    db = SessionLocal()
    try:
        db.add(User(
            id=user_id,
            email=f"migration_{user_id.hex}@example.com",
            password_hash="synthetic",
            full_name="Synthetic Migration Candidate",
            role=UserRole.CANDIDATE,
            email_verified=True,
            email_verified_at=now,
        ))
        db.commit()
    finally:
        db.close()

    try:
        _downgrade(PREVIOUS_REVISION)
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO cvs "
                    "(id, candidate_id, source_type, title, is_default, template_id, "
                    "storage_key, original_filename, mime_type, file_size, uploaded_at, "
                    "personal_info, educations, experiences, skills, projects, certificates, languages, "
                    "created_at, updated_at) VALUES "
                    "(:a, :user_id, 'BUILDER', 'Builder A', false, :template_a, "
                    "NULL, NULL, NULL, NULL, NULL, '{}'::jsonb, '[]'::jsonb, '[]'::jsonb, "
                    "'[]'::jsonb, '[]'::jsonb, '[]'::jsonb, '[]'::jsonb, :now, :now), "
                    "(:b, :user_id, 'BUILDER', 'Builder B', false, :template_b, "
                    "NULL, NULL, NULL, NULL, NULL, '{}'::jsonb, '[]'::jsonb, '[]'::jsonb, "
                    "'[]'::jsonb, '[]'::jsonb, '[]'::jsonb, '[]'::jsonb, :now, :now), "
                    "(:uploaded, :user_id, 'UPLOADED', 'Uploaded', false, NULL, "
                    ":storage_key, 'synthetic.pdf', 'application/pdf', 12, :now, "
                    "'{}'::jsonb, '[]'::jsonb, '[]'::jsonb, '[]'::jsonb, '[]'::jsonb, "
                    "'[]'::jsonb, '[]'::jsonb, :now, :now)"
                ),
                {
                    "a": builder_a,
                    "b": builder_b,
                    "uploaded": uploaded,
                    "user_id": user_id,
                    "template_a": TEMPLATE_A,
                    "template_b": TEMPLATE_B,
                    "storage_key": f"migration/{uploaded}.pdf",
                    "now": now,
                },
            )

        _migrate("head")
        with engine.connect() as connection:
            rows = dict(connection.execute(
                text("SELECT cv_id, template_id FROM cv_presentations WHERE cv_id IN (:a, :b)"),
                {"a": builder_a, "b": builder_b},
            ).all())
            uploaded_count = connection.execute(
                text("SELECT count(*) FROM cv_presentations WHERE cv_id = :uploaded"),
                {"uploaded": uploaded},
            ).scalar_one()
        assert rows == {builder_a: TEMPLATE_A, builder_b: TEMPLATE_B}
        assert uploaded_count == 0

        _downgrade(PREVIOUS_REVISION)
        with engine.connect() as connection:
            restored = dict(connection.execute(
                text("SELECT id, template_id FROM cvs WHERE id IN (:a, :b, :uploaded)"),
                {"a": builder_a, "b": builder_b, "uploaded": uploaded},
            ).all())
        assert restored == {builder_a: TEMPLATE_A, builder_b: TEMPLATE_B, uploaded: None}

        _migrate("head")
        with engine.connect() as connection:
            rerun = dict(connection.execute(
                text("SELECT cv_id, template_id FROM cv_presentations WHERE cv_id IN (:a, :b)"),
                {"a": builder_a, "b": builder_b},
            ).all())
            uploaded_count = connection.execute(
                text("SELECT count(*) FROM cv_presentations WHERE cv_id = :uploaded"),
                {"uploaded": uploaded},
            ).scalar_one()
        assert rerun == rows
        assert uploaded_count == 0
    finally:
        _migrate("head")
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM users WHERE id = :user_id"), {"user_id": user_id})
