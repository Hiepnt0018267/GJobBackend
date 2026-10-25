"""add Google identity and nullable local password

Revision ID: d4a6b8c0e2f3
Revises: c3f5a7d9e1b4
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "d4a6b8c0e2f3"
down_revision = "c3f5a7d9e1b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    collision = bind.execute(sa.text("""
        SELECT lower(trim(email)) FROM users
        GROUP BY lower(trim(email)) HAVING count(*) > 1 LIMIT 1
    """)).first()
    if collision:
        raise RuntimeError("EMAIL_NORMALIZATION_COLLISION")

    op.execute(sa.text("UPDATE users SET email = lower(trim(email))"))
    op.alter_column("users", "password_hash", existing_type=sa.String(255), nullable=True)
    op.create_index("uq_users_normalized_email", "users", [sa.text("lower(email)")], unique=True)

    provider = postgresql.ENUM("GOOGLE", name="identityprovider", create_type=False)
    provider.create(bind, checkfirst=True)
    op.create_table(
        "user_identities",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", provider, nullable=False),
        sa.Column("provider_subject", sa.String(255), nullable=False),
        sa.Column("provider_email", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("provider", "provider_subject", name="uq_user_identity_provider_subject"),
        sa.UniqueConstraint("user_id", "provider", name="uq_user_identity_user_provider"),
    )
    op.create_index("ix_user_identities_user_id", "user_identities", ["user_id"])
    op.create_table(
        "google_flow_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("jti_hash", sa.String(64), nullable=False),
        sa.Column("purpose", sa.String(32), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_google_flow_tokens_jti_hash", "google_flow_tokens", ["jti_hash"], unique=True)


def downgrade() -> None:
    if op.get_bind().execute(sa.text("SELECT 1 FROM users WHERE password_hash IS NULL LIMIT 1")).first():
        raise RuntimeError("Cannot downgrade while Google-only users exist")
    op.drop_table("google_flow_tokens")
    op.drop_index("ix_user_identities_user_id", table_name="user_identities")
    op.drop_table("user_identities")
    postgresql.ENUM(name="identityprovider").drop(op.get_bind(), checkfirst=True)
    op.drop_index("uq_users_normalized_email", table_name="users")
    op.alter_column("users", "password_hash", existing_type=sa.String(255), nullable=False)
