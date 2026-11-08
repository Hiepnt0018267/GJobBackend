"""CV-BUILDER-02 content/presentation lifecycle integration tests."""

from datetime import datetime, timezone
from copy import deepcopy
import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.cv import CV, CVSourceType
from app.models.cv_presentation import CVPresentation
from app.models.cv_template import CVTemplate
from app.models.user import User, UserRole
from app.services.matching_fingerprint import fingerprint_cv
from app.services.matching_input_mapper import build_cv_matching_input


client = TestClient(app)
BASE = "/api/v1/candidate/cvs"
MODERN = "20000000-0000-0000-0000-000000000001"
SECONDARY_TEMPLATE = "20000000-0000-0000-0000-000000000002"


@pytest.fixture
def candidate():
    db = SessionLocal()
    user = User(
        email=f"cv_builder_02_{uuid.uuid4().hex}@example.com",
        password_hash=hash_password("password123"),
        full_name="Synthetic CV Builder",
        role=UserRole.CANDIDATE,
        email_verified_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    user_id = user.id
    token = create_access_token(
        {"sub": str(user.id), "role": user.role.value, "auth_version": user.auth_version}
    )
    db.close()
    yield user_id, {"Authorization": f"Bearer {token}"}
    db = SessionLocal()
    db.query(User).filter(User.id == user_id).delete()
    db.commit()
    db.close()


def _payload(**overrides):
    payload = {
        "title": "Synthetic Builder CV",
        "template_id": MODERN,
        "personal_info": {"full_name": "Synthetic Candidate"},
        "career_objective": "Build reliable APIs",
        "educations": [],
        "experiences": [],
        "skills": [{"name": "Python"}],
        "projects": [],
        "certificates": [{"name": "Synthetic Certificate"}],
        "languages": [],
    }
    payload.update(overrides)
    return payload


def _create(headers, **overrides):
    response = client.post(BASE, json=_payload(**overrides), headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def _record_precompute(monkeypatch):
    calls = []

    async def record(kind, entity_id):
        calls.append((kind, entity_id))

    monkeypatch.setattr("app.routers.cvs.precompute_entity", record)
    return calls


def test_builder_create_has_one_presentation_and_compatibility_aliases(candidate):
    _, headers = candidate
    created = _create(headers)

    assert created["content_version"] == 1
    assert created["template_id"] == MODERN
    assert created["template"]["id"] == MODERN
    assert created["presentation"]["template_id"] == MODERN
    assert created["presentation"]["locale"] == "vi"
    assert created["presentation"]["presentation_version"] == 1
    assert created["presentation"]["template_config_snapshot"] == created["template"]["theme_config"]
    assert created["presentation"]["candidate_overrides"] == {}

    db = SessionLocal()
    try:
        assert db.query(CVPresentation).filter_by(cv_id=uuid.UUID(created["id"])).count() == 1
    finally:
        db.close()


def test_presentation_values_are_bounded_and_deletion_cascades(candidate):
    _, headers = candidate
    created = _create(headers)

    for invalid in (
        {"locale": "fr"},
        {"primary_color": "url(javascript:alert(1))"},
        {"secondary_color": "linear-gradient(red, blue)"},
        {"font_family": "Comic Sans"},
        {"section_visibility": {"unknown_section": False}},
        {"template_config_snapshot": {"primary_color": "#000000"}},
    ):
        response = client.patch(
            f"{BASE}/{created['id']}/presentation",
            json=invalid,
            headers=headers,
        )
        assert response.status_code == 422, response.text

    assert client.delete(f"{BASE}/{created['id']}", headers=headers).status_code == 204
    db = SessionLocal()
    try:
        assert db.query(CVPresentation).filter_by(cv_id=uuid.UUID(created["id"])).count() == 0
    finally:
        db.close()


def test_title_only_and_noop_content_do_not_precompute(candidate, monkeypatch):
    _, headers = candidate
    created = _create(headers)
    calls = _record_precompute(monkeypatch)

    changed = client.patch(
        f"{BASE}/{created['id']}/content",
        json={"title": "Renamed Builder CV"},
        headers=headers,
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["content_version"] == 2
    assert changed.json()["presentation"]["presentation_version"] == 1
    assert calls == []

    noop = client.patch(
        f"{BASE}/{created['id']}/content",
        json={"title": "Renamed Builder CV"},
        headers=headers,
    )
    assert noop.status_code == 200, noop.text
    assert noop.json()["content_version"] == 2
    assert calls == []


def test_presentation_fields_preserve_content_fingerprint_and_do_not_precompute(
    candidate, monkeypatch
):
    _, headers = candidate
    created = _create(headers)
    cv_id = uuid.UUID(created["id"])
    db = SessionLocal()
    try:
        cv = db.query(CV).filter_by(id=cv_id).one()
        before = fingerprint_cv(build_cv_matching_input(cv))
    finally:
        db.close()
    calls = _record_precompute(monkeypatch)

    response = client.patch(
        f"{BASE}/{created['id']}/presentation",
        json={
            "template_id": SECONDARY_TEMPLATE,
            "locale": "en",
            "primary_color": "#123",
            "secondary_color": "#445566",
            "font_family": "ARIAL",
            "font_scale": "LARGE",
            "line_spacing": "RELAXED",
            "section_visibility": {"certificates": False},
            "text_formatting": {
                "version": 1,
                "fields": {
                    "summary": {
                        "spans": [
                            {"text": "Build ", "marks": {}},
                            {"text": "reliable APIs", "marks": {"bold": True, "color": "#15989B"}},
                        ]
                    }
                },
            },
        },
        headers=headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["content_version"] == 1
    assert body["presentation"]["presentation_version"] == 2
    assert body["presentation"]["locale"] == "en"
    assert body["presentation"]["candidate_overrides"]["primary_color"] == "#112233"
    assert body["presentation"]["candidate_overrides"]["section_visibility"]["certificates"] is False
    assert body["presentation"]["candidate_overrides"]["text_formatting"]["fields"]["summary"]["spans"][1]["marks"]["bold"] is True
    assert body["presentation"]["template_config_snapshot"] == body["template"]["theme_config"]
    assert body["certificates"] == created["certificates"]
    assert calls == []

    db = SessionLocal()
    try:
        cv = db.query(CV).filter_by(id=cv_id).one()
        assert fingerprint_cv(build_cv_matching_input(cv)) == before
    finally:
        db.close()

    noop = client.patch(
        f"{BASE}/{created['id']}/presentation",
        json={"template_id": SECONDARY_TEMPLATE, "locale": "en"},
        headers=headers,
    )
    assert noop.status_code == 200, noop.text
    assert noop.json()["presentation"]["presentation_version"] == 2
    assert calls == []


def test_override_patch_distinguishes_omitted_null_and_value(candidate):
    _, headers = candidate
    created = _create(headers)
    endpoint = f"{BASE}/{created['id']}/presentation"

    set_font = client.patch(endpoint, json={"font_family": "ROBOTO"}, headers=headers)
    assert set_font.status_code == 200, set_font.text
    assert set_font.json()["presentation"]["candidate_overrides"]["font_family"] == "ROBOTO"

    omitted = client.patch(endpoint, json={"primary_color": "#ABC"}, headers=headers)
    assert omitted.status_code == 200, omitted.text
    assert omitted.json()["presentation"]["candidate_overrides"]["font_family"] == "ROBOTO"
    assert omitted.json()["presentation"]["candidate_overrides"]["primary_color"] == "#AABBCC"

    cleared = client.patch(endpoint, json={"font_family": None}, headers=headers)
    assert cleared.status_code == 200, cleared.text
    assert "font_family" not in cleared.json()["presentation"]["candidate_overrides"]

    replaced = client.patch(endpoint, json={"font_family": "INTER"}, headers=headers)
    assert replaced.status_code == 200, replaced.text
    assert replaced.json()["presentation"]["candidate_overrides"]["font_family"] == "INTER"

    version = replaced.json()["presentation"]["presentation_version"]
    noop = client.patch(endpoint, json={"font_family": "INTER"}, headers=headers)
    assert noop.status_code == 200, noop.text
    assert noop.json()["presentation"]["presentation_version"] == version


def test_reset_uses_stored_snapshot_and_new_cv_gets_latest_admin_defaults(candidate):
    _, headers = candidate
    created = _create(headers)
    old_snapshot = deepcopy(created["presentation"]["template_config_snapshot"])
    endpoint = f"{BASE}/{created['id']}/presentation"
    customized = client.patch(
        endpoint,
        json={"primary_color": "#7C3AED", "section_visibility": {"projects": False}},
        headers=headers,
    )
    assert customized.status_code == 200, customized.text

    db = SessionLocal()
    template = db.query(CVTemplate).filter_by(id=uuid.UUID(MODERN)).one()
    original_theme = deepcopy(template.theme_config)
    updated_theme = {**original_theme, "primary_color": "#0F766E", "font_family": "ROBOTO"}
    try:
        template.theme_config = updated_theme
        db.commit()

        reset = client.patch(endpoint, json={"reset_overrides": True}, headers=headers)
        assert reset.status_code == 200, reset.text
        reset_body = reset.json()
        assert reset_body["presentation"]["candidate_overrides"] == {}
        assert reset_body["presentation"]["template_config_snapshot"] == old_snapshot

        new_cv = _create(headers, title="New snapshot CV")
        assert new_cv["presentation"]["template_config_snapshot"] == updated_theme
        assert new_cv["presentation"]["template_config_snapshot"] != old_snapshot
    finally:
        template = db.query(CVTemplate).filter_by(id=uuid.UUID(MODERN)).one()
        template.theme_config = original_theme
        db.commit()
        db.close()


def test_template_switch_snapshots_atomically_and_resets_visual_overrides(candidate):
    _, headers = candidate
    created = _create(headers)
    endpoint = f"{BASE}/{created['id']}/presentation"
    customized = client.patch(
        endpoint,
        json={
            "primary_color": "#7C3AED",
            "font_family": "ROBOTO",
            "section_visibility": {"projects": False},
        },
        headers=headers,
    )
    assert customized.status_code == 200, customized.text

    switched = client.patch(
        endpoint,
        json={"template_id": SECONDARY_TEMPLATE, "primary_color": "#ABC"},
        headers=headers,
    )
    assert switched.status_code == 200, switched.text
    body = switched.json()
    presentation = body["presentation"]
    assert body["content_version"] == 1
    assert presentation["presentation_version"] == 3
    assert presentation["template_id"] == SECONDARY_TEMPLATE
    assert presentation["template_config_snapshot"] == body["template"]["theme_config"]
    assert presentation["candidate_overrides"] == {
        "primary_color": "#AABBCC",
        "section_visibility": {"projects": False},
    }
    assert body["skills"] == created["skills"]

    before_failure = deepcopy(presentation)
    rejected = client.patch(
        endpoint,
        json={"template_id": str(uuid.uuid4()), "font_family": "ARIAL"},
        headers=headers,
    )
    assert rejected.status_code == 422, rejected.text
    after_failure = client.get(f"{BASE}/{created['id']}", headers=headers).json()["presentation"]
    assert after_failure == before_failure


def test_real_content_change_precomputes_once_and_legacy_mixed_is_atomic(
    candidate, monkeypatch
):
    _, headers = candidate
    created = _create(headers)
    calls = _record_precompute(monkeypatch)

    content = client.patch(
        f"{BASE}/{created['id']}/content",
        json={"skills": [{"name": "Python"}, {"name": "Docker"}]},
        headers=headers,
    )
    assert content.status_code == 200, content.text
    assert content.json()["content_version"] == 2
    assert len(calls) == 1

    invalid = client.patch(
        f"{BASE}/{created['id']}",
        json={"title": "Must roll back", "template_id": str(uuid.uuid4())},
        headers=headers,
    )
    assert invalid.status_code == 422
    unchanged = client.get(f"{BASE}/{created['id']}", headers=headers).json()
    assert unchanged["title"] == created["title"]
    assert unchanged["content_version"] == 2

    mixed = client.patch(
        f"{BASE}/{created['id']}",
        json={
            "title": "Atomic mixed update",
            "skills": [{"name": "Rust"}],
            "template_id": SECONDARY_TEMPLATE,
        },
        headers=headers,
    )
    assert mixed.status_code == 200, mixed.text
    body = mixed.json()
    assert body["content_version"] == 3
    assert body["presentation"]["presentation_version"] == 2
    assert body["template_id"] == SECONDARY_TEMPLATE
    assert len(calls) == 2


def test_presentation_is_owner_only_and_uploaded_cv_has_none(candidate):
    candidate_id, headers = candidate
    other_id, other_headers = next(_other_candidate())
    builder = _create(headers)
    try:
        assert client.patch(
            f"{BASE}/{builder['id']}/presentation",
            json={"locale": "en"},
            headers=other_headers,
        ).status_code == 404

        db = SessionLocal()
        uploaded = CV(
            candidate_id=candidate_id,
            source_type=CVSourceType.UPLOADED,
            title="Synthetic upload",
            storage_key=f"synthetic/{uuid.uuid4()}.pdf",
            original_filename="synthetic.pdf",
            mime_type="application/pdf",
            file_size=32,
            uploaded_at=datetime.now(timezone.utc),
        )
        db.add(uploaded)
        db.commit()
        db.refresh(uploaded)
        uploaded_id = uploaded.id
        db.close()

        detail = client.get(f"{BASE}/{uploaded_id}", headers=headers)
        assert detail.status_code == 200, detail.text
        assert detail.json()["presentation"] is None
        assert detail.json()["template_id"] is None
        assert client.patch(
            f"{BASE}/{uploaded_id}/presentation",
            json={"locale": "en"},
            headers=headers,
        ).status_code == 422
    finally:
        db = SessionLocal()
        db.query(User).filter(User.id == other_id).delete()
        db.commit()
        db.close()


def _other_candidate():
    db = SessionLocal()
    user = User(
        email=f"cv_builder_other_{uuid.uuid4().hex}@example.com",
        password_hash=hash_password("password123"),
        full_name="Other Synthetic Candidate",
        role=UserRole.CANDIDATE,
        email_verified_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(
        {"sub": str(user.id), "role": user.role.value, "auth_version": user.auth_version}
    )
    value = (user.id, {"Authorization": f"Bearer {token}"})
    db.close()
    yield value
