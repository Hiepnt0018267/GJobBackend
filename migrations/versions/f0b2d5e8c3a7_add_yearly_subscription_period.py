"""add yearly subscription billing period

Revision ID: f0b2d5e8c3a7
Revises: e9a1c4f7b2d6
Create Date: 2026-10-22
"""

from collections.abc import Sequence

from alembic import op


revision: str = "f0b2d5e8c3a7"
down_revision: str | None = "e9a1c4f7b2d6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        "ck_subscription_plans_semantics",
        "subscription_plans",
        type_="check",
    )
    op.drop_constraint(
        "ck_subscription_plans_billing_period",
        "subscription_plans",
        type_="check",
    )
    op.create_check_constraint(
        "ck_subscription_plans_billing_period",
        "subscription_plans",
        "billing_period IN ('NONE', 'MONTHLY', 'YEARLY')",
    )
    op.create_check_constraint(
        "ck_subscription_plans_semantics",
        "subscription_plans",
        "(code = 'FREE' AND price = 0 AND billing_period = 'NONE' AND duration_days IS NULL) "
        "OR (code <> 'FREE' AND price > 0 AND billing_period IN ('MONTHLY', 'YEARLY') AND duration_days > 0)",
    )

    op.drop_constraint(
        "ck_payment_orders_billing_period_monthly",
        "payment_orders",
        type_="check",
    )
    op.create_check_constraint(
        "ck_payment_orders_billing_period_paid",
        "payment_orders",
        "billing_period_snapshot IN ('MONTHLY', 'YEARLY')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_payment_orders_billing_period_paid",
        "payment_orders",
        type_="check",
    )
    op.create_check_constraint(
        "ck_payment_orders_billing_period_monthly",
        "payment_orders",
        "billing_period_snapshot = 'MONTHLY'",
    )

    op.drop_constraint(
        "ck_subscription_plans_semantics",
        "subscription_plans",
        type_="check",
    )
    op.drop_constraint(
        "ck_subscription_plans_billing_period",
        "subscription_plans",
        type_="check",
    )
    op.create_check_constraint(
        "ck_subscription_plans_billing_period",
        "subscription_plans",
        "billing_period IN ('NONE', 'MONTHLY')",
    )
    op.create_check_constraint(
        "ck_subscription_plans_semantics",
        "subscription_plans",
        "(code = 'FREE' AND price = 0 AND billing_period = 'NONE' AND duration_days IS NULL) "
        "OR (code <> 'FREE' AND price > 0 AND billing_period = 'MONTHLY' AND duration_days > 0)",
    )
