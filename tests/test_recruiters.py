from io import BytesIO
from pathlib import Path
import uuid

from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import settings
from app.core.database import SessionLocal
from app.main import app
from app.models.job import Job, JobStatus
from auth_helpers import mark_email_verified

client = TestClient(app)
BASE = "/api/v1/recruiters"


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _register_and_login(role: str = "RECRUITER") -> dict[str, str]:
    email = f"recruiter_{uuid.uuid4().hex[:10]}@example.com"
    registration = client.post("/api/v1/auth/register", json={"email": email, "password": "password123", "full_name": "Recruiter Test", "role": role})
    assert registration.status_code == 201, registration.text
    mark_email_verified(email)
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "password123"})
    assert login.status_code == 200, login.text
    return {"email": email, "token": login.json()["access_token"], "id": login.json()["user"]["id"]}


def _image_bytes(image_format: str = "PNG") -> bytes:
    image = Image.new("RGB", (160, 160), color=(73, 187, 189))
    data = BytesIO()
    image.save(data, format=image_format)
    return data.getvalue()


def test_get_recruiter_profile_lazy_creates_empty_profile():
    ctx = _register_and_login()
    response = client.get(f"{BASE}/me", headers=_headers(ctx["token"]))
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["id"] == ctx["id"]
    assert data["email"] == ctx["email"]
    assert data["company_name"] is None
    assert data["profile_completed"] is False
    assert data["missing_required_fields"] == [
        "phone",
        "company_name",
        "company_description",
        "company_address",
        "industry",
        "company_size",
    ]
    assert "password_hash" not in data


def test_patch_recruiter_profile_and_get_persisted_data():
    ctx = _register_and_login()
    payload = {"full_name": "Recruiter Updated", "phone": "0901234567", "company_name": "GJob Co", "company_website": "https://gjob.example", "company_description": "Recruitment platform", "company_address": "Ha Noi", "company_logo_url": "https://gjob.example/logo.png", "industry": "Technology", "company_size": 50}
    response = client.patch(f"{BASE}/me", headers=_headers(ctx["token"]), json=payload)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["full_name"] == payload["full_name"]
    assert data["phone"] == payload["phone"]
    assert data["company_name"] == payload["company_name"]
    assert data["company_size"] == 50
    assert data["profile_completed"] is True
    assert data["missing_required_fields"] == []
    persisted = client.get(f"{BASE}/me", headers=_headers(ctx["token"]))
    assert persisted.status_code == 200
    assert persisted.json()["company_website"] == payload["company_website"]


def test_recruiter_can_upload_replace_read_and_delete_company_logo(monkeypatch, tmp_path: Path):
    root = tmp_path / "company-logo-uploads"
    monkeypatch.setattr(settings, "CV_UPLOAD_STORAGE_ROOT", str(root))
    ctx = _register_and_login()
    headers = _headers(ctx["token"])

    uploaded = client.post(
        f"{BASE}/me/logo",
        files={"file": ("company.png", _image_bytes(), "image/png")},
        headers=headers,
    )
    assert uploaded.status_code == 200, uploaded.text
    logo_url = uploaded.json()["company_logo_url"]
    assert logo_url.startswith(f"{BASE}/{ctx['id']}/logo?v=")
    assert len(list((root / "company-logos" / ctx["id"]).glob("*.webp"))) == 1

    viewed = client.get(logo_url)
    assert viewed.status_code == 200
    assert viewed.headers["content-type"].startswith("image/webp")
    assert viewed.content.startswith(b"RIFF")

    replaced = client.post(
        f"{BASE}/me/logo",
        files={"file": ("company.jpg", _image_bytes("JPEG"), "image/jpeg")},
        headers=headers,
    )
    assert replaced.status_code == 200
    assert replaced.json()["company_logo_url"] != logo_url
    assert len(list((root / "company-logos" / ctx["id"]).glob("*.webp"))) == 1

    invalid = client.post(
        f"{BASE}/me/logo",
        files={"file": ("company.png", b"not-an-image", "image/png")},
        headers=headers,
    )
    assert invalid.status_code == 422

    deleted = client.delete(f"{BASE}/me/logo", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json()["company_logo_url"] is None
    assert client.get(logo_url).status_code == 404


def test_recruiter_profile_forbids_immutable_fields():
    ctx = _register_and_login()
    response = client.patch(f"{BASE}/me", headers=_headers(ctx["token"]), json={"role": "ADMIN"})
    assert response.status_code == 422


def test_candidate_cannot_access_recruiter_endpoints():
    ctx = _register_and_login("CANDIDATE")
    assert client.get(f"{BASE}/me", headers=_headers(ctx["token"])).status_code == 403
    assert client.patch(f"{BASE}/me", headers=_headers(ctx["token"]), json={"company_name": "Nope"}).status_code == 403
    assert client.get(f"{BASE}/me/dashboard", headers=_headers(ctx["token"])).status_code == 403


def test_dashboard_counts_only_current_recruiter_jobs():
    ctx = _register_and_login()
    other = _register_and_login()
    db = SessionLocal()
    jobs = [
        Job(recruiter_id=uuid.UUID(ctx["id"]), title="Dashboard Pending", description="test", company_name="GJob", status=JobStatus.PENDING),
        Job(recruiter_id=uuid.UUID(ctx["id"]), title="Dashboard Approved", description="test", company_name="GJob", status=JobStatus.APPROVED),
        Job(recruiter_id=uuid.UUID(other["id"]), title="Other Recruiter", description="test", company_name="Other", status=JobStatus.APPROVED),
    ]
    try:
        db.add_all(jobs)
        db.commit()
        response = client.get(f"{BASE}/me/dashboard", headers=_headers(ctx["token"]))
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["total_jobs"] == 2
        assert data["pending_jobs"] == 1
        assert data["approved_jobs"] == 1
        assert data["rejected_jobs"] == 0
        assert data["closed_jobs"] == 0
    finally:
        for job in jobs:
            db.delete(job)
        db.commit()
        db.close()
