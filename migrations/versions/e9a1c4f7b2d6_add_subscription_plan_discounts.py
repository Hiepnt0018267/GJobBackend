"""add subscription plan discounts and payment price snapshots

Revision ID: e9a1c4f7b2d6
Revises: d4a6b8c0e2f3
Create Date: 2026-10-22
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e9a1c4f7b2d6"
down_revision: Union[str, Sequence[str], None] = "d4a6b8c0e2f3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("subscription_plans", sa.Column("discount_percent", sa.Integer(), nullable=True))
    op.add_column("subscription_plans", sa.Column("discount_starts_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("subscription_plans", sa.Column("discount_ends_at", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint(
        "ck_subscription_plans_discount_percent",
        "subscription_plans",
        "discount_percent IS NULL OR (discount_percent >= 1 AND discount_percent <= 99)",
    )
    op.create_check_constraint(
        "ck_subscription_plans_discount_interval",
        "subscription_plans",
        "discount_ends_at IS NULL OR discount_starts_at IS NULL OR discount_ends_at > discount_starts_at",
    )

    op.add_column("payment_orders", sa.Column("original_amount", sa.Numeric(18, 0), nullable=True))
    op.add_column(
        "payment_orders",
        sa.Column("discount_percent_snapshot", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "payment_orders",
        sa.Column("discount_amount", sa.Numeric(18, 0), nullable=False, server_default="0"),
    )
    op.execute("UPDATE payment_orders SET original_amount = amount")
    op.alter_column("payment_orders", "original_amount", nullable=False)
    op.create_check_constraint("ck_payment_orders_original_amount_positive", "payment_orders", "original_amount > 0")
    op.create_check_constraint("ck_payment_orders_discount_amount_nonnegative", "payment_orders", "discount_amount >= 0")
    op.create_check_constraint(
        "ck_payment_orders_discount_percent",
        "payment_orders",
        "discount_percent_snapshot >= 0 AND discount_percent_snapshot <= 99",
    )
    op.create_check_constraint(
        "ck_payment_orders_discount_arithmetic",
        "payment_orders",
        "amount = original_amount - discount_amount",
    )
    op.alter_column("payment_orders", "discount_percent_snapshot", server_default=None)
    op.alter_column("payment_orders", "discount_amount", server_default=None)


def downgrade() -> None:
    op.drop_constraint("ck_payment_orders_discount_arithmetic", "payment_orders", type_="check")
    op.drop_constraint("ck_payment_orders_discount_percent", "payment_orders", type_="check")
    op.drop_constraint("ck_payment_orders_discount_amount_nonnegative", "payment_orders", type_="check")
    op.drop_constraint("ck_payment_orders_original_amount_positive", "payment_orders", type_="check")
    op.drop_column("payment_orders", "discount_amount")
    op.drop_column("payment_orders", "discount_percent_snapshot")
    op.drop_column("payment_orders", "original_amount")
    op.drop_constraint("ck_subscription_plans_discount_interval", "subscription_plans", type_="check")
    op.drop_constraint("ck_subscription_plans_discount_percent", "subscription_plans", type_="check")
    op.drop_column("subscription_plans", "discount_ends_at")
    op.drop_column("subscription_plans", "discount_starts_at")
    op.drop_column("subscription_plans", "discount_percent")
