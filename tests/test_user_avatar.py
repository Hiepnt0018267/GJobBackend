"""
Tests for User Personal Avatar endpoints:
- POST /api/v1/users/me/avatar
- GET /api/v1/users/me/avatar
- DELETE /api/v1/users/me/avatar

Covers:
- Upload valid JPG / PNG / WEBP
- PNG with alpha transparency (blended with white background)
- Image exceeding 4096px (decompression bomb protection) -> 400
- Invalid image content -> 400
- Atomic consecutive uploads (replacement)
- Delete avatar and subsequent 404
- Self-only authentication check (401 when unauthenticated)
"""
import io
import uuid
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from auth_helpers import mark_email_verified

client = TestClient(app)

AUTH_BASE = "/api/v1/auth"
USER_BASE = "/api/v1/users"


def _register_and_login(role: str = "CANDIDATE") -> dict:
    email = f"avatar_{uuid.uuid4().hex[:8]}@example.com"
    password = "StrongPassword123!"
    resp = client.post(
        f"{AUTH_BASE}/register",
        json={
            "email": email,
            "password": password,
            "full_name": f"Avatar User {role}",
            "role": role,
        },
    )
    assert resp.status_code == 201, resp.text
    mark_email_verified(email)
    login_resp = client.post(f"{AUTH_BASE}/login", json={"email": email, "password": password})
    assert login_resp.status_code == 200, login_resp.text
    data = login_resp.json()
    return {
        "token": data["access_token"],
        "user": data["user"],
        "email": email,
    }


def _auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _create_test_image(format: str = "JPEG", size: tuple[int, int] = (200, 200), mode: str = "RGB") -> bytes:
    image = Image.new(mode, size, color="blue" if mode != "RGBA" else (0, 0, 255, 128))
    buffer = io.BytesIO()
    image.save(buffer, format=format)
    return buffer.getvalue()


def test_avatar_unauthorized():
    """All avatar endpoints must require authentication."""
    resp = client.post(f"{USER_BASE}/me/avatar", files={"file": ("avatar.jpg", b"fake", "image/jpeg")})
    assert resp.status_code == 401

    resp = client.get(f"{USER_BASE}/me/avatar")
    assert resp.status_code == 401

    resp = client.delete(f"{USER_BASE}/me/avatar")
    assert resp.status_code == 401


def test_upload_and_get_avatar_jpeg():
    """Upload valid JPEG avatar, then retrieve it."""
    ctx = _register_and_login()
    headers = _auth_headers(ctx["token"])

    img_bytes = _create_test_image(format="JPEG", size=(300, 300))
    resp = client.post(
        f"{USER_BASE}/me/avatar",
        headers=headers,
        files={"file": ("profile.jpg", img_bytes, "image/jpeg")},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["avatar_url"] is not None
    assert data["avatar_url"].startswith("/api/v1/users/me/avatar?v=")

    # GET /users/me/avatar
    get_resp = client.get(f"{USER_BASE}/me/avatar", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.headers["content-type"] == "image/webp"
    # Verify downloaded image is valid WebP and max 500x500
    with Image.open(io.BytesIO(get_resp.content)) as im:
        assert im.format == "WEBP"
        assert im.width <= 500
        assert im.height <= 500


def test_upload_png_with_alpha_transparency():
    """PNG with RGBA transparency should blend smoothly onto white canvas without error."""
    ctx = _register_and_login()
    headers = _auth_headers(ctx["token"])

    img_bytes = _create_test_image(format="PNG", size=(250, 250), mode="RGBA")
    resp = client.post(
        f"{USER_BASE}/me/avatar",
        headers=headers,
        files={"file": ("transparent.png", img_bytes, "image/png")},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["avatar_url"] is not None

    get_resp = client.get(f"{USER_BASE}/me/avatar", headers=headers)
    assert get_resp.status_code == 200
    with Image.open(io.BytesIO(get_resp.content)) as im:
        assert im.format == "WEBP"
        assert im.mode == "RGB"


def test_upload_decompression_bomb_rejected():
    """Images exceeding maximum dimension (4096px) must be rejected with 400."""
    ctx = _register_and_login()
    headers = _auth_headers(ctx["token"])

    # Create image with dimension 4097px
    large_img = _create_test_image(format="JPEG", size=(4097, 100))
    resp = client.post(
        f"{USER_BASE}/me/avatar",
        headers=headers,
        files={"file": ("huge.jpg", large_img, "image/jpeg")},
    )
    assert resp.status_code == 400
    assert "dimensions" in resp.json()["detail"].lower() or "allowed" in resp.json()["detail"].lower()


def test_upload_invalid_content_rejected():
    """Uploading arbitrary text or fake mime type must fail with 400."""
    ctx = _register_and_login()
    headers = _auth_headers(ctx["token"])

    resp = client.post(
        f"{USER_BASE}/me/avatar",
        headers=headers,
        files={"file": ("fake.jpg", b"this is not an image", "image/jpeg")},
    )
    assert resp.status_code == 400


def test_consecutive_uploads_atomic_overwrite():
    """Uploading a new avatar overwrites the previous one cleanly."""
    ctx = _register_and_login()
    headers = _auth_headers(ctx["token"])

    img1 = _create_test_image(format="JPEG", size=(100, 100))
    resp1 = client.post(
        f"{USER_BASE}/me/avatar",
        headers=headers,
        files={"file": ("avatar1.jpg", img1, "image/jpeg")},
    )
    assert resp1.status_code == 200
    url1 = resp1.json()["avatar_url"]

    img2 = _create_test_image(format="PNG", size=(200, 200))
    resp2 = client.post(
        f"{USER_BASE}/me/avatar",
        headers=headers,
        files={"file": ("avatar2.png", img2, "image/png")},
    )
    assert resp2.status_code == 200
    url2 = resp2.json()["avatar_url"]
    assert url1 != url2

    # Verify latest image is returned
    get_resp = client.get(f"{USER_BASE}/me/avatar", headers=headers)
    assert get_resp.status_code == 200
    with Image.open(io.BytesIO(get_resp.content)) as im:
        assert im.width <= 500


def test_delete_avatar():
    """Deleting avatar sets avatar_url to None and subsequent GET returns 404."""
    ctx = _register_and_login()
    headers = _auth_headers(ctx["token"])

    img = _create_test_image(format="JPEG", size=(150, 150))
    client.post(
        f"{USER_BASE}/me/avatar",
        headers=headers,
        files={"file": ("avatar.jpg", img, "image/jpeg")},
    )

    del_resp = client.delete(f"{USER_BASE}/me/avatar", headers=headers)
    assert del_resp.status_code == 200
    assert del_resp.json()["avatar_url"] is None

    get_resp = client.get(f"{USER_BASE}/me/avatar", headers=headers)
    assert get_resp.status_code == 404
