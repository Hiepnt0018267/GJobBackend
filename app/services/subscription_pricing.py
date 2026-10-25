from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from app.models.subscription import SubscriptionPlan


@dataclass(frozen=True)
class PlanPricing:
    original_price: Decimal
    discount_percent: int
    discount_amount: Decimal
    final_price: Decimal
    discount_is_active: bool


def _aware_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def calculate_plan_pricing(plan: SubscriptionPlan, *, at: datetime | None = None) -> PlanPricing:
    now = _aware_utc(at) or datetime.now(timezone.utc)
    starts_at = _aware_utc(plan.discount_starts_at)
    ends_at = _aware_utc(plan.discount_ends_at)
    percent = int(plan.discount_percent or 0)
    active = (
        plan.code != "FREE"
        and 1 <= percent <= 99
        and (starts_at is None or starts_at <= now)
        and (ends_at is None or now < ends_at)
    )
    original = Decimal(plan.price)
    if not active:
        return PlanPricing(original, 0, Decimal("0"), original, False)

    final = (original * Decimal(100 - percent) / Decimal(100)).quantize(
        Decimal("1"), rounding=ROUND_HALF_UP
    )
    final = max(Decimal("1"), final)
    return PlanPricing(original, percent, original - final, final, True)
