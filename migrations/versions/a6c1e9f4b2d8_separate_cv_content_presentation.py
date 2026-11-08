"""separate CV content from Builder presentation

Revision ID: a6c1e9f4b2d8
Revises: f0b2d5e8c3a7
Create Date: 2026-10-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "a6c1e9f4b2d8"
down_revision: str | None = "f0b2d5e8c3a7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


SECTION_VISIBILITY_DEFAULT = (
    "jsonb_build_object('summary', true, 'experience', true, "
    "'education', true, 'skills', true, 'projects', true, "
    "'certificates', true, 'languages', true)"
)


def upgrade() -> None:
    locale_type = postgresql.ENUM("VI", "EN", name="cvpresentationlocale")
    color_type = postgresql.ENUM(
        "DEFAULT", "BLUE", "SLATE", "TEAL", name="cvcolorscheme"
    )
    font_type = postgresql.ENUM(
        "INTER", "ARIAL", "TIMES_NEW_ROMAN", name="cvpresentationfontfamily"
    )
    locale_type.create(op.get_bind(), checkfirst=True)
    color_type.create(op.get_bind(), checkfirst=True)
    font_type.create(op.get_bind(), checkfirst=True)

    op.add_column(
        "cvs",
        sa.Column(
            "content_version",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
        ),
    )
    op.create_table(
        "cv_presentations",
        sa.Column("cv_id", sa.UUID(), nullable=False),
        sa.Column("template_id", sa.UUID(), nullable=False),
        sa.Column(
            "locale",
            postgresql.ENUM(
                "VI", "EN", name="cvpresentationlocale", create_type=False
            ),
            nullable=False,
            server_default=sa.text("'VI'"),
        ),
        sa.Column(
            "color_scheme",
            postgresql.ENUM(
                "DEFAULT",
                "BLUE",
                "SLATE",
                "TEAL",
                name="cvcolorscheme",
                create_type=False,
            ),
            nullable=False,
            server_default=sa.text("'DEFAULT'"),
        ),
        sa.Column(
            "font_family",
            postgresql.ENUM(
                "INTER",
                "ARIAL",
                "TIMES_NEW_ROMAN",
                name="cvpresentationfontfamily",
                create_type=False,
            ),
            nullable=False,
            server_default=sa.text("'INTER'"),
        ),
        sa.Column(
            "section_visibility",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text(SECTION_VISIBILITY_DEFAULT),
        ),
        sa.Column(
            "presentation_version",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(
            ["cv_id"], ["cvs.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["template_id"], ["cv_templates.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("cv_id"),
    )
    op.create_index(
        "ix_cv_presentations_template_id",
        "cv_presentations",
        ["template_id"],
        unique=False,
    )

    op.execute(
        sa.text(
            "INSERT INTO cv_presentations "
            "(cv_id, template_id, locale, color_scheme, font_family, "
            "section_visibility, presentation_version, created_at, updated_at) "
            "SELECT id, template_id, 'VI', 'DEFAULT', 'INTER', "
            f"{SECTION_VISIBILITY_DEFAULT}, 1, created_at, updated_at "
            "FROM cvs WHERE source_type = 'BUILDER'"
        )
    )

    bind = op.get_bind()
    missing = bind.execute(
        sa.text(
            "SELECT count(*) FROM cvs c "
            "LEFT JOIN cv_presentations p ON p.cv_id = c.id "
            "WHERE c.source_type = 'BUILDER' AND p.cv_id IS NULL"
        )
    ).scalar_one()
    uploaded_presentations = bind.execute(
        sa.text(
            "SELECT count(*) FROM cv_presentations p "
            "JOIN cvs c ON c.id = p.cv_id "
            "WHERE c.source_type = 'UPLOADED'"
        )
    ).scalar_one()
    if missing or uploaded_presentations:
        raise RuntimeError("CV presentation backfill violated source invariants")

    op.drop_constraint("ck_cvs_source_metadata", "cvs", type_="check")
    op.drop_index("ix_cvs_template_id", table_name="cvs")
    op.drop_constraint(
        "fk_cvs_template_id_cv_templates", "cvs", type_="foreignkey"
    )
    op.drop_column("cvs", "template_id")
    op.create_check_constraint(
        "ck_cvs_source_metadata",
        "cvs",
        "(source_type = 'BUILDER' AND storage_key IS NULL "
        "AND original_filename IS NULL AND mime_type IS NULL "
        "AND file_size IS NULL AND uploaded_at IS NULL) "
        "OR (source_type = 'UPLOADED' AND storage_key IS NOT NULL "
        "AND original_filename IS NOT NULL AND mime_type IS NOT NULL "
        "AND file_size IS NOT NULL AND uploaded_at IS NOT NULL)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_cvs_source_metadata", "cvs", type_="check")
    op.add_column("cvs", sa.Column("template_id", sa.UUID(), nullable=True))
    op.execute(
        sa.text(
            "UPDATE cvs c SET template_id = p.template_id "
            "FROM cv_presentations p WHERE p.cv_id = c.id "
            "AND c.source_type = 'BUILDER'"
        )
    )

    bind = op.get_bind()
    missing = bind.execute(
        sa.text(
            "SELECT count(*) FROM cvs "
            "WHERE source_type = 'BUILDER' AND template_id IS NULL"
        )
    ).scalar_one()
    invalid_uploaded = bind.execute(
        sa.text(
            "SELECT count(*) FROM cvs "
            "WHERE source_type = 'UPLOADED' AND template_id IS NOT NULL"
        )
    ).scalar_one()
    if missing or invalid_uploaded:
        raise RuntimeError("Cannot restore legacy CV template invariant")

    op.create_foreign_key(
        "fk_cvs_template_id_cv_templates",
        "cvs",
        "cv_templates",
        ["template_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_cvs_template_id", "cvs", ["template_id"], unique=False)
    op.create_check_constraint(
        "ck_cvs_source_metadata",
        "cvs",
        "(source_type = 'BUILDER' AND template_id IS NOT NULL "
        "AND storage_key IS NULL AND original_filename IS NULL "
        "AND mime_type IS NULL AND file_size IS NULL AND uploaded_at IS NULL) "
        "OR (source_type = 'UPLOADED' AND template_id IS NULL "
        "AND storage_key IS NOT NULL AND original_filename IS NOT NULL "
        "AND mime_type IS NOT NULL AND file_size IS NOT NULL "
        "AND uploaded_at IS NOT NULL)",
    )

    op.drop_index("ix_cv_presentations_template_id", table_name="cv_presentations")
    op.drop_table("cv_presentations")
    op.drop_column("cvs", "content_version")
    postgresql.ENUM(name="cvcolorscheme").drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(name="cvpresentationlocale").drop(
        op.get_bind(), checkfirst=True
    )
    postgresql.ENUM(name="cvpresentationfontfamily").drop(
        op.get_bind(), checkfirst=True
    )
