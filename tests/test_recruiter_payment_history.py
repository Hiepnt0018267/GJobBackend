import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.main import app
from app.models.payment import PaymentOrder, PaymentOrderStatus
from app.models.subscription import BillingPeriod, SubscriptionPlan
from app.models.user import User, UserRole


client = TestClient(app)
PAYMENT_ORDERS = "/api/v1/recruiter/payment-orders"
EMAIL_PREFIX = "recruiter_pay_hist_"


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _create_user(role: UserRole = UserRole.RECRUITER) -> tuple[uuid.UUID, str]:
    db = SessionLocal()
    try:
        user = User(
            email=f"{EMAIL_PREFIX}{uuid.uuid4().hex}@example.com",
            password_hash=hash_password("StrongPass123!"),
            full_name="Recruiter History Tester",
            role=role,
            is_active=True,
            email_verified=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        email = user.email
        user_id = user.id
    finally:
        db.close()
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPass123!"},
    )
    assert login_res.status_code == 200, login_res.text
    return user_id, login_res.json()["access_token"]


def _create_plan(code_prefix: str = "PROHIST") -> uuid.UUID:
    db = SessionLocal()
    try:
        code = f"{code_prefix}_{uuid.uuid4().hex[:6].upper()}"
        plan = SubscriptionPlan(
            code=code,
            name="Gói Pro Test",
            description="Test plan",
            price=Decimal("499000"),
            currency="VND",
            billing_period=BillingPeriod.MONTHLY,
            duration_days=30,
            is_active=True,
        )
        db.add(plan)
        db.commit()
        db.refresh(plan)
        return plan.id
    finally:
        db.close()


def _insert_order(
    recruiter_id: uuid.UUID,
    plan_id: uuid.UUID,
    *,
    code: str,
    plan_name: str = "Gói Pro",
    status: PaymentOrderStatus,
    amount: Decimal,
    original_amount: Decimal | None = None,
    discount_percent: int = 0,
    expires_at: datetime,
    paid_at: datetime | None = None,
    created_at: datetime,
) -> uuid.UUID:
    orig = original_amount if original_amount is not None else amount
    discount_amount = orig - amount
    db = SessionLocal()
    try:
        order = PaymentOrder(
            recruiter_id=recruiter_id,
            plan_id=plan_id,
            plan_code_snapshot="PRO",
            plan_name_snapshot=plan_name,
            amount=amount,
            original_amount=orig,
            discount_percent_snapshot=discount_percent,
            discount_amount=discount_amount,
            currency="VND",
            billing_period_snapshot="MONTHLY",
            duration_days_snapshot=30,
            payment_code=code,
            status=status,
            expires_at=expires_at,
            paid_at=paid_at,
            created_at=created_at,
            updated_at=created_at,
        )
        db.add(order)
        db.commit()
        db.refresh(order)
        return order.id
    finally:
        db.close()


@pytest.fixture(autouse=True)
def cleanup_test_records():
    yield
    db = SessionLocal()
    try:
        users = db.query(User).filter(User.email.like(f"{EMAIL_PREFIX}%")).all()
        user_ids = [u.id for u in users]
        if user_ids:
            db.query(PaymentOrder).filter(PaymentOrder.recruiter_id.in_(user_ids)).delete(
                synchronize_session=False
            )
            db.query(User).filter(User.id.in_(user_ids)).delete(synchronize_session=False)
        db.query(SubscriptionPlan).filter(SubscriptionPlan.code.like("PROHIST_%")).delete(
            synchronize_session=False
        )
        db.commit()
    finally:
        db.close()


def test_recruiter_payment_history_isolation_status_search_and_summary():
    recruiter_a_id, token_a = _create_user(UserRole.RECRUITER)
    recruiter_b_id, token_b = _create_user(UserRole.RECRUITER)
    _, candidate_token = _create_user(UserRole.CANDIDATE)
    plan_id = _create_plan()

    now = datetime.now(timezone.utc)
    paid_code = f"GJOB{uuid.uuid4().hex[:8].upper()}"
    pending_code = f"GJOB{uuid.uuid4().hex[:8].upper()}"
    stale_code = f"GJOB{uuid.uuid4().hex[:8].upper()}"
    other_code = f"GJOB{uuid.uuid4().hex[:8].upper()}"

    _insert_order(
        recruiter_a_id,
        plan_id,
        code=paid_code,
        plan_name="Gói Pro Tháng",
        status=PaymentOrderStatus.PAID,
        amount=Decimal("400000"),
        original_amount=Decimal("500000"),
        discount_percent=20,
        expires_at=now - timedelta(hours=1),
        paid_at=now - timedelta(hours=2),
        created_at=now - timedelta(hours=3),
    )
    _insert_order(
        recruiter_a_id,
        plan_id,
        code=stale_code,
        plan_name="Gói Pro Cũ",
        status=PaymentOrderStatus.PENDING,
        amount=Decimal("500000"),
        expires_at=now - timedelta(minutes=10),
        created_at=now - timedelta(hours=1),
    )
    _insert_order(
        recruiter_a_id,
        plan_id,
        code=pending_code,
        plan_name="Gói Pro Mới",
        status=PaymentOrderStatus.PENDING,
        amount=Decimal("500000"),
        expires_at=now + timedelta(minutes=25),
        created_at=now - timedelta(minutes=5),
    )
    _insert_order(
        recruiter_b_id,
        plan_id,
        code=other_code,
        plan_name="Gói Pro Của B",
        status=PaymentOrderStatus.PAID,
        amount=Decimal("999000"),
        expires_at=now - timedelta(minutes=5),
        paid_at=now - timedelta(minutes=2),
        created_at=now - timedelta(minutes=1),
    )

    # Candidate must be forbidden
    forbidden = client.get(PAYMENT_ORDERS, headers=_headers(candidate_token))
    assert forbidden.status_code == 403

    # Recruiter A sees only their own 3 orders, newest first, with stale PENDING normalized to EXPIRED
    res = client.get(PAYMENT_ORDERS, headers=_headers(token_a))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total"] == 3
    assert [item["payment_code"] for item in body["items"]] == [pending_code, stale_code, paid_code]
    assert [item["status"] for item in body["items"]] == ["PENDING", "EXPIRED", "PAID"]
    assert body["summary"] == {
        "total_orders": 3,
        "paid_orders": 1,
        "pending_orders": 1,
        "total_spent": "400000",
    }

    # Filter by EXPIRED includes stale PENDING order
    expired_res = client.get(f"{PAYMENT_ORDERS}?order_status=EXPIRED", headers=_headers(token_a))
    assert expired_res.status_code == 200
    assert [item["payment_code"] for item in expired_res.json()["items"]] == [stale_code]

    # Filter by PENDING excludes expired order
    pending_res = client.get(f"{PAYMENT_ORDERS}?order_status=PENDING", headers=_headers(token_a))
    assert pending_res.status_code == 200
    assert [item["payment_code"] for item in pending_res.json()["items"]] == [pending_code]

    # Search by payment code works and respects owner boundary
    search_res = client.get(f"{PAYMENT_ORDERS}?search={paid_code}", headers=_headers(token_a))
    assert search_res.status_code == 200
    assert [item["payment_code"] for item in search_res.json()["items"]] == [paid_code]

    # Date range filter returns only orders within [date_from, date_to)
    date_from = (now - timedelta(hours=2)).isoformat().replace("+00:00", "Z")
    date_to = (now - timedelta(minutes=30)).isoformat().replace("+00:00", "Z")
    date_res = client.get(
        f"{PAYMENT_ORDERS}?date_from={date_from}&date_to={date_to}",
        headers=_headers(token_a),
    )
    assert date_res.status_code == 200
    assert [item["payment_code"] for item in date_res.json()["items"]] == [stale_code]

    # Recruiter B only sees their own order, never A's
    res_b = client.get(PAYMENT_ORDERS, headers=_headers(token_b))
    assert res_b.status_code == 200
    assert [item["payment_code"] for item in res_b.json()["items"]] == [other_code]
    assert res_b.json()["summary"]["total_spent"] == "999000"
