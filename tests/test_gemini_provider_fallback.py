"""Unit tests for GeminiProvider single-layer retry, fallback model chain, and safe logging."""

import asyncio
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock

from google.genai.errors import ClientError, ServerError
import pytest
from tenacity import wait_none

from app.ai.exceptions import (
    AIAuthenticationError,
    AIProviderError,
    AIProviderRequestError,
    AIRateLimitError,
)
from app.ai.gemini_provider import GeminiProvider
from app.core.config import Settings


def _make_server_error(status_code: int, message: str = "Overloaded") -> ServerError:
    return ServerError(status_code, {"error": {"code": status_code, "message": message}}, None)


def _make_client_error(status_code: int, message: str = "Client error") -> ClientError:
    return ClientError(status_code, {"error": {"code": status_code, "message": message}}, None)


def test_settings_gemini_fallback_model_list_deduplicates_and_excludes_primary():
    cfg = Settings(
        DATABASE_URL="postgresql://u:p@localhost:5432/gjob",
        SECRET_KEY="s" * 32,
        gemini_model="gemini-3.5-flash-lite",
        gemini_fallback_models=" gemini-3.5-flash-lite , gemini-3.1-flash-lite , , gemini-flash-lite-latest, gemini-3.1-flash-lite ",
    )
    assert cfg.gemini_fallback_model_list == [
        "gemini-3.1-flash-lite",
        "gemini-flash-lite-latest",
    ]


def test_gemini_provider_disables_hidden_sdk_retries():
    provider = GeminiProvider(
        api_key="test-secret-key-xyz",
        model="gemini-3.5-flash-lite",
        fallback_models=["gemini-3.1-flash-lite"],
        retry_wait=wait_none(),
    )
    http_opts = provider.client._api_client._http_options
    assert http_opts.retry_options is not None
    assert http_opts.retry_options.attempts == 1
    assert provider.models == ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite")


def test_gemini_provider_falls_back_on_503_and_logs_safely(caplog):
    secret_key = "SUPER-SECRET-GEMINI-KEY-DO-NOT-LOG"
    provider = GeminiProvider(
        api_key=secret_key,
        model="gemini-3.8-flash",
        fallback_models=["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"],
        max_retries=2,
        retry_wait=wait_none(),
    )

    called_models: list[str] = []

    async def fake_generate_content(*, model, contents, config):
        del contents, config
        called_models.append(model)
        if model == "gemini-3.8-flash":
            raise _make_server_error(503, "High demand")
        if model == "gemini-3.5-flash-lite":
            raise _make_client_error(429, "Quota exceeded")
        return SimpleNamespace(text="OK from fallback")

    provider.client.aio.models.generate_content = AsyncMock(side_effect=fake_generate_content)

    with caplog.at_level(logging.WARNING, logger="gjob.ai.gemini"):
        result = asyncio.run(provider.generate_text("hello"))

    assert result == "OK from fallback"
    assert provider.last_used_model == "gemini-3.1-flash-lite"
    # Primary & middle fallback cap retries to 1 retry (2 attempts each) before failing over
    assert called_models == [
        "gemini-3.8-flash",
        "gemini-3.8-flash",
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
    ]
    joined_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    assert "status=503" in joined_logs
    assert "from_model=gemini-3.8-flash, to_model=gemini-3.5-flash-lite" in joined_logs
    assert "from_model=gemini-3.5-flash-lite, to_model=gemini-3.1-flash-lite" in joined_logs
    assert secret_key not in joined_logs


def test_gemini_provider_falls_back_immediately_on_404_retired_model():
    provider = GeminiProvider(
        api_key="test-key",
        model="gemini-2.5-flash",
        fallback_models=["gemini-3.5-flash-lite"],
        max_retries=2,
        retry_wait=wait_none(),
    )
    called_models: list[str] = []

    async def fake_generate_content(*, model, contents, config):
        del contents, config
        called_models.append(model)
        if model == "gemini-2.5-flash":
            raise _make_client_error(404, "Model retired")
        return SimpleNamespace(text="Recovered")

    provider.client.aio.models.generate_content = AsyncMock(side_effect=fake_generate_content)

    assert asyncio.run(provider.generate_text("hi")) == "Recovered"
    assert called_models == ["gemini-2.5-flash", "gemini-3.5-flash-lite"]
    assert provider.last_used_model == "gemini-3.5-flash-lite"


def test_gemini_provider_does_not_fallback_on_auth_error():
    provider = GeminiProvider(
        api_key="bad-key",
        model="gemini-3.5-flash-lite",
        fallback_models=["gemini-3.1-flash-lite"],
        max_retries=2,
        retry_wait=wait_none(),
    )
    called_models: list[str] = []

    async def fake_generate_content(*, model, contents, config):
        del contents, config
        called_models.append(model)
        raise _make_client_error(401, "Invalid API key")

    provider.client.aio.models.generate_content = AsyncMock(side_effect=fake_generate_content)

    with pytest.raises(AIAuthenticationError):
        asyncio.run(provider.generate_text("hi"))
    assert called_models == ["gemini-3.5-flash-lite"]


def test_gemini_provider_raises_clean_error_when_all_models_exhausted():
    provider = GeminiProvider(
        api_key="test-key",
        model="gemini-3.5-flash-lite",
        fallback_models=["gemini-3.1-flash-lite"],
        max_retries=1,
        retry_wait=wait_none(),
    )
    provider.client.aio.models.generate_content = AsyncMock(
        side_effect=_make_server_error(503, "All overloaded")
    )

    with pytest.raises(AIProviderError):
        asyncio.run(provider.generate_text("hi"))

    # Also verify 429 across all models raises AIRateLimitError
    provider.client.aio.models.generate_content = AsyncMock(
        side_effect=_make_client_error(429, "Quota")
    )
    with pytest.raises(AIRateLimitError):
        asyncio.run(provider.generate_text("hi"))

    # And single retired 404 model without fallbacks raises AIProviderRequestError
    single = GeminiProvider(
        api_key="test-key",
        model="gemini-2.5-flash",
        fallback_models=[],
        max_retries=1,
        retry_wait=wait_none(),
    )
    single.client.aio.models.generate_content = AsyncMock(
        side_effect=_make_client_error(404, "Retired")
    )
    with pytest.raises(AIProviderRequestError):
        asyncio.run(single.generate_text("hi"))
