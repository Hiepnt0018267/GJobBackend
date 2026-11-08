import uuid

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.main import app
from app.models.cv_template_taxonomy import CVIndustryGroup, CVJobPosition
from app.models.user import User, UserRole


client = TestClient(app)
BASE = "/api/v1/admin/job-taxonomy"


def _token(role: UserRole) -> str:
    db = SessionLocal()
    try:
        user = User(
            email=f"taxonomy_{uuid.uuid4().hex}@example.com",
            password_hash=hash_password("password123"),
            full_name="Taxonomy Test User",
            role=role,
            email_verified=True,
        )
        db.add(user)
        db.commit()
        email = user.email
    finally:
        db.close()
    response = client.post("/api/v1/auth/login", json={"email": email, "password": "password123"})
    assert response.status_code == 200
    return response.json()["access_token"]


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_admin_can_manage_shared_industry_and_position_without_exposing_inactive_items():
    admin = _token(UserRole.ADMIN)
    suffix = uuid.uuid4().hex.upper()
    industry_code = f"TEST_INDUSTRY_{suffix}"
    position_code = f"TEST_POSITION_{suffix}"
    industry_id = None
    position_id = None
    try:
        industry_response = client.post(
            f"{BASE}/industries",
            json={"code": industry_code, "display_name": "Ngành kiểm thử", "sort_order": 9999},
            headers=_headers(admin),
        )
        assert industry_response.status_code == 201, industry_response.text
        industry_id = industry_response.json()["id"]

        position_response = client.post(
            f"{BASE}/positions",
            json={
                "code": position_code,
                "display_name": "Vị trí kiểm thử",
                "sort_order": 9999,
                "industry_codes": [industry_code],
            },
            headers=_headers(admin),
        )
        assert position_response.status_code == 201, position_response.text
        position_id = position_response.json()["id"]

        body = client.get(BASE, headers=_headers(admin)).json()
        assert any(item["code"] == industry_code and item["position_count"] == 1 for item in body["industries"])
        assert any(item["code"] == position_code and item["industry_codes"] == [industry_code] for item in body["positions"])

        public = client.get("/api/v1/cv-template-taxonomy").json()
        created_industry = next(item for item in public["industries"] if item["code"] == industry_code)
        assert [item["code"] for item in created_industry["positions"]] == [position_code]

        hidden = client.patch(
            f"{BASE}/positions/{position_id}",
            json={"is_active": False},
            headers=_headers(admin),
        )
        assert hidden.status_code == 200
        public = client.get("/api/v1/cv-template-taxonomy").json()
        created_industry = next(item for item in public["industries"] if item["code"] == industry_code)
        assert created_industry["positions"] == []
    finally:
        db = SessionLocal()
        try:
            if position_id:
                position = db.get(CVJobPosition, uuid.UUID(position_id))
                if position:
                    db.delete(position)
                    db.commit()
            if industry_id:
                industry = db.get(CVIndustryGroup, uuid.UUID(industry_id))
                if industry:
                    db.delete(industry)
                    db.commit()
        finally:
            db.close()


def test_taxonomy_admin_contract_rejects_non_admin_unknown_groups_and_extra_fields():
    candidate = _token(UserRole.CANDIDATE)
    admin = _token(UserRole.ADMIN)
    assert client.get(BASE, headers=_headers(candidate)).status_code == 403

    unknown = client.post(
        f"{BASE}/positions",
        json={
            "code": f"UNKNOWN_GROUP_{uuid.uuid4().hex.upper()}",
            "display_name": "Không hợp lệ",
            "industry_codes": ["DOES_NOT_EXIST"],
        },
        headers=_headers(admin),
    )
    assert unknown.status_code == 422
    assert unknown.json()["detail"]["code"] == "UNKNOWN_INDUSTRY"

    extra = client.post(
        f"{BASE}/industries",
        json={"code": "EXTRA_FIELD_TEST", "display_name": "Extra", "unexpected": True},
        headers=_headers(admin),
    )
    assert extra.status_code == 422
