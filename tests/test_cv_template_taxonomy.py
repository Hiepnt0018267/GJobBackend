import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.main import app
from app.models.cv_template import CVTemplate
from app.models.user import User, UserRole


client = TestClient(app)
ADMIN_BASE = "/api/v1/admin/cv-templates"
PUBLIC_BASE = "/api/v1/cv-templates"
MARKER = "__template_taxonomy__"


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _admin_token() -> str:
    db = SessionLocal()
    try:
        user = User(
            email=f"template_taxonomy_{uuid.uuid4().hex}@example.com",
            password_hash=hash_password("password123"),
            full_name="Template Taxonomy Admin",
            role=UserRole.ADMIN,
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


def _payload(code: str) -> dict:
    return {
        "code": code,
        "name": f"{MARKER} {code}",
        "description": "Taxonomy integration template",
        "layout_key": "SIMPLE_SINGLE_COLUMN",
        "is_active": True,
        "is_featured": False,
        "sort_order": 80,
        "industry_groups": ["IT_SOFTWARE", "DESIGN_CREATIVE"],
        "job_positions": ["BACKEND_DEVELOPER", "UI_UX_DESIGNER"],
        "experience_levels": ["JUNIOR", "EXPERIENCED"],
        "styles": ["IMPRESSIVE"],
    }


@pytest.fixture(autouse=True)
def clean_records():
    yield
    db = SessionLocal()
    try:
        db.query(CVTemplate).filter(CVTemplate.name.like(f"{MARKER}%")).delete(synchronize_session=False)
        db.query(User).filter(User.email.like("template_taxonomy_%@example.com")).delete(synchronize_session=False)
        db.commit()
    finally:
        db.close()


def test_taxonomy_discovery_is_seeded_bounded_and_read_only():
    response = client.get("/api/v1/cv-template-taxonomy")
    assert response.status_code == 200
    body = response.json()
    assert len(body["industries"]) == 22
    assert {item["code"] for item in body["industries"]}.issuperset({
        "IT_SOFTWARE", "SALES_BUSINESS", "MARKETING", "ACCOUNTING_FINANCE",
        "HR_ADMIN", "LOGISTICS_SUPPLY_CHAIN", "ENGINEERING", "DESIGN_CREATIVE",
        "HEALTHCARE_PHARMA_BIOTECH", "STUDENT_INTERN_FRESHER",
    })
    it_positions = next(item["positions"] for item in body["industries"] if item["code"] == "IT_SOFTWARE")
    assert {item["code"] for item in it_positions}.issuperset({"BACKEND_DEVELOPER", "UI_UX_DESIGNER"})
    assert body["experience_levels"] == ["STUDENT", "FRESHER", "JUNIOR", "EXPERIENCED"]
    assert body["styles"] == ["SIMPLE", "PROFESSIONAL", "IMPRESSIVE"]
    assert "ATS" not in body["styles"]
    assert client.post("/api/v1/cv-template-taxonomy", json={}).status_code == 405


def test_admin_assignment_public_filters_are_and_combined_duplicate_free_and_code_is_immutable():
    token = _admin_token()
    code = f"TAXONOMY_{uuid.uuid4().hex[:12].upper()}"
    created = client.post(ADMIN_BASE, json=_payload(code), headers=_headers(token))
    assert created.status_code == 201, created.text
    item = created.json()
    assert item["code"] == code
    assert set(item["industry_groups"]) == {"IT_SOFTWARE", "DESIGN_CREATIVE"}
    assert item["styles"] == ["IMPRESSIVE"]

    for params in (
        {"industry_group": "IT_SOFTWARE"},
        {"job_position": "BACKEND_DEVELOPER"},
        {"experience_level": "JUNIOR"},
        {"style": "IMPRESSIVE"},
        {"ats_status": "ATS_FRIENDLY"},
        {
            "industry_group": "IT_SOFTWARE",
            "job_position": "UI_UX_DESIGNER",
            "experience_level": "EXPERIENCED",
            "style": "IMPRESSIVE",
        },
    ):
        response = client.get(PUBLIC_BASE, params=params)
        assert response.status_code == 200, response.text
        ids = [candidate["id"] for candidate in response.json()["items"]]
        assert item["id"] in ids
        assert len(ids) == len(set(ids))

    immutable = client.patch(f"{ADMIN_BASE}/{item['id']}", json={"code": "CHANGED_CODE"}, headers=_headers(token))
    assert immutable.status_code == 422
    assert client.get(f"{ADMIN_BASE}/{item['id']}", headers=_headers(token)).json()["code"] == code


def test_invalid_filters_and_taxonomy_are_rejected_and_assignment_update_is_atomic():
    assert client.get(PUBLIC_BASE, params={"industry_group": "IT_SOFTWRAE"}).status_code == 422
    assert client.get(PUBLIC_BASE, params={"job_position": "NOT_REAL"}).status_code == 422
    assert client.get(PUBLIC_BASE, params={"style": "ATS"}).status_code == 422

    token = _admin_token()
    code = f"ATOMIC_{uuid.uuid4().hex[:12].upper()}"
    created = client.post(ADMIN_BASE, json=_payload(code), headers=_headers(token)).json()
    invalid = client.patch(
        f"{ADMIN_BASE}/{created['id']}",
        json={"industry_groups": ["ACCOUNTING_FINANCE"]},
        headers=_headers(token),
    )
    assert invalid.status_code == 422
    assert invalid.json()["detail"]["code"] == "POSITION_INDUSTRY_MISMATCH"
    after = client.get(f"{ADMIN_BASE}/{created['id']}", headers=_headers(token)).json()
    assert after["industry_groups"] == created["industry_groups"]
    assert after["job_positions"] == created["job_positions"]

    duplicate = client.patch(
        f"{ADMIN_BASE}/{created['id']}",
        json={"styles": ["IMPRESSIVE", "IMPRESSIVE"]},
        headers=_headers(token),
    )
    assert duplicate.status_code == 422
    assert client.get(f"{ADMIN_BASE}/{created['id']}", headers=_headers(token)).json()["styles"] == created["styles"]


def test_legacy_unclassified_template_is_unfiltered_only_and_soft_archive_preserves_assignments():
    token = _admin_token()
    legacy_code = f"LEGACY_TEST_{uuid.uuid4().hex[:10].upper()}"
    legacy_payload = _payload(legacy_code) | {
        "industry_groups": [], "job_positions": [], "experience_levels": [], "styles": []
    }
    legacy = client.post(ADMIN_BASE, json=legacy_payload, headers=_headers(token)).json()
    assert legacy["id"] in [item["id"] for item in client.get(PUBLIC_BASE).json()["items"]]
    assert legacy["id"] not in [item["id"] for item in client.get(PUBLIC_BASE, params={"industry_group": "IT_SOFTWARE"}).json()["items"]]

    classified_code = f"ARCHIVE_{uuid.uuid4().hex[:10].upper()}"
    classified = client.post(ADMIN_BASE, json=_payload(classified_code), headers=_headers(token)).json()
    assert client.patch(f"{ADMIN_BASE}/{classified['id']}/deactivate", headers=_headers(token)).status_code == 200
    assert client.delete(f"{ADMIN_BASE}/{classified['id']}", headers=_headers(token)).status_code == 204
    assert classified["id"] not in [item["id"] for item in client.get(PUBLIC_BASE).json()["items"]]
    db = SessionLocal()
    try:
        archived = db.scalar(select(CVTemplate).where(CVTemplate.id == uuid.UUID(classified["id"])))
        assert archived is not None and archived.is_deleted is True
        assert {item.code for item in archived.industry_groups} == {"IT_SOFTWARE", "DESIGN_CREATIVE"}
        assert {item.style.value for item in archived.style_assignments} == {"CREATIVE"}
    finally:
        db.close()
