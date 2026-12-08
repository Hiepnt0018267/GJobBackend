from datetime import timedelta
import pytest

from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_access_token,
    decode_refresh_token,
    hash_token,
)


def test_token_type_separation_prevents_confusion():
    data = {"sub": "12345", "role": "CANDIDATE", "auth_version": 1}

    access_token = create_access_token(data)
    refresh_token = create_refresh_token(data)

    # Access token decodes as access, rejected as refresh
    access_payload = decode_access_token(access_token)
    assert access_payload is not None
    assert access_payload["sub"] == "12345"
    assert access_payload["token_type"] == "access"
    assert decode_refresh_token(access_token) is None, "Access token must not decode as refresh token"

    # Refresh token decodes as refresh, rejected as access
    refresh_payload = decode_refresh_token(refresh_token)
    assert refresh_payload is not None
    assert refresh_payload["sub"] == "12345"
    assert refresh_payload["token_type"] == "refresh"
    assert decode_access_token(refresh_token) is None, "Refresh token must not decode as access token"


def test_expired_token_returns_none():
    data = {"sub": "12345", "role": "CANDIDATE"}
    expired_access = create_access_token(data, expires_delta=timedelta(seconds=-10))
    expired_refresh = create_refresh_token(data, expires_delta=timedelta(seconds=-10))

    assert decode_access_token(expired_access) is None
    assert decode_refresh_token(expired_refresh) is None


def test_hash_token_deterministic():
    token = "sample_test_token_string"
    h1 = hash_token(token)
    h2 = hash_token(token)
    assert len(h1) == 64
    assert h1 == h2
    assert h1 != hash_token("different_token")


if __name__ == "__main__":
    test_token_type_separation_prevents_confusion()
    test_expired_token_returns_none()
    test_hash_token_deterministic()
    print("ALL REFRESH TOKEN SECURITY UNIT TESTS PASSED!")
