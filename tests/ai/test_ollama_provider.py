import asyncio
import json

import httpx
import pytest
from pydantic import BaseModel, ConfigDict

from app.ai.base import AIProvider
from app.ai.exceptions import (
    AIContextLimitError,
    AIProviderError,
    AIProviderRequestError,
    AIResponseValidationError,
    AITimeoutError,
)
from app.ai.factory import configured_ai_model, create_ai_provider
from app.ai.ollama_provider import OllamaProvider


class ExampleResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    skills: list[str]


def _response(content: object, **metadata: object) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "model": "qwen3:8b",
            "done": True,
            "done_reason": "stop",
            "message": {"role": "assistant", "content": content},
            **metadata,
        },
    )


def _provider(handler, **kwargs) -> OllamaProvider:
    from app.ai.ollama_token_budget import PromptAccounting

    class _StubCounter:
        async def count(self, payload):
            return PromptAccounting(
                prompt_tokens=800,
                special_tokens=32,
                effective_num_ctx=kwargs.get("num_ctx", 8192),
            )

    return OllamaProvider(
        base_url="http://ollama.test:11434",
        model="qwen3:8b",
        timeout_seconds=2,
        num_ctx=kwargs.pop("num_ctx", 8192),
        retry_delay_seconds=0,
        transport=httpx.MockTransport(handler),
        token_counter=_StubCounter(),
        **kwargs,
    )


def test_structured_generation_uses_raw_schema_and_validates_result() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content))
        return _response(
            json.dumps({"name": "An", "skills": ["Python"]}),
            prompt_eval_count=800,
            eval_count=20,
            total_duration=2_000_000,
            load_duration=500_000,
        )

    provider = _provider(handler)
    result = asyncio.run(
        provider.generate_structured(
            "CV text",
            ExampleResult,
            system_instruction="Extract facts only",
        )
    )

    assert result == ExampleResult(name="An", skills=["Python"])
    assert captured["model"] == "qwen3:8b"
    assert captured["stream"] is False
    assert captured["think"] is False
    assert captured["format"] == ExampleResult.model_json_schema()
    assert captured["options"] == {"temperature": 0.0, "num_ctx": 8192, "num_predict": 4608}
    assert captured['shift'] is False and captured['truncate'] is False
    messages = captured["messages"]
    assert messages[0] == {"role": "system", "content": "Extract facts only"}
    assert messages[1]["role"] == "user"
    assert messages[1]["content"].startswith("CV text\n\nReturn data matching")
    assert '"properties"' in messages[1]["content"]
    assert provider.last_metrics is not None
    assert provider.last_metrics.prompt_eval_count == 800
    assert provider.last_metrics.eval_count == 20
    assert provider.last_metrics.context_ratio == pytest.approx(800 / 8192)


def test_generate_text_accepts_missing_optional_metrics() -> None:
    provider = _provider(lambda _: _response("  ready  "))

    assert asyncio.run(provider.generate_text("ping")) == "ready"
    assert provider.last_metrics is not None
    assert provider.last_metrics.prompt_eval_count is None
    assert provider.last_metrics.context_ratio is None


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, content=b"not-json"),
        httpx.Response(200, json=[]),
        httpx.Response(200, json={"done": False, "message": {"content": "{}"}}),
        httpx.Response(200, json={"done": True}),
        _response(""),
    ],
)
def test_invalid_envelope_fails_without_retry(response: httpx.Response) -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return response

    with pytest.raises(AIResponseValidationError):
        asyncio.run(_provider(handler).generate_text("ping"))
    assert calls == 1


@pytest.mark.parametrize(
    "content",
    [
        "not-json",
        json.dumps({"name": "An"}),
        json.dumps({"name": "An", "skills": [], "extra": True}),
    ],
)
def test_invalid_structured_content_fails_without_repair(content: str) -> None:
    provider = _provider(lambda _: _response(content))

    with pytest.raises(AIResponseValidationError):
        asyncio.run(provider.generate_structured("CV", ExampleResult))


def test_actual_context_saturation_fails_closed() -> None:
    from app.ai.ollama_token_budget import PromptAccounting

    # Use a stub counter that returns very high prompt_tokens to trigger the
    # application-level saturation check (context_ratio >= 0.95) after the call.
    class HighPromptCounter:
        async def count(self, payload):
            return PromptAccounting(
                prompt_tokens=950,
                special_tokens=0,
                effective_num_ctx=1000,
            )

    provider = OllamaProvider(
        base_url="http://ollama.test:11434",
        model="qwen3:8b",
        timeout_seconds=2,
        num_ctx=1000,
        num_predict=10,
        safety_margin=1,
        retry_delay_seconds=0,
        transport=httpx.MockTransport(
            lambda _: _response(
                json.dumps({"name": "An", "skills": []}),
                prompt_eval_count=950,
                done_reason="stop",
            )
        ),
        token_counter=HighPromptCounter(),
    )

    with pytest.raises(AIContextLimitError):
        asyncio.run(provider.generate_structured("CV", ExampleResult))
    assert provider.last_metrics is not None
    assert provider.last_metrics.context_ratio == 0.95


def test_4xx_is_not_retried() -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(400, json={"error": "bad request"})

    with pytest.raises(AIProviderRequestError, match="HTTP 400"):
        asyncio.run(_provider(handler).generate_text("ping"))
    assert calls == 1


def test_5xx_is_retried_once() -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(503, json={"error": "busy"})
        return _response("ready")

    assert asyncio.run(_provider(handler).generate_text("ping")) == "ready"
    assert calls == 2


def test_exhausted_5xx_is_provider_unavailable_not_request_invalid() -> None:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(503, json={"error": "busy"})

    with pytest.raises(AIProviderError, match="HTTP 503") as raised:
        asyncio.run(_provider(handler).generate_text("ping"))
    assert not isinstance(raised.value, AIProviderRequestError)
    assert calls == 2


def test_connect_failure_is_retried_once_then_fails() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ConnectError("offline", request=request)

    with pytest.raises(AIProviderError, match="unavailable"):
        asyncio.run(_provider(handler).generate_text("ping"))
    assert calls == 2


def test_timeout_is_retried_once_then_normalized() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(AITimeoutError, match="timeout"):
        asyncio.run(_provider(handler).generate_text("ping"))
    assert calls == 2


def test_factory_selects_ollama_with_independent_llm_settings(monkeypatch) -> None:
    monkeypatch.setattr("app.ai.factory.settings.ai_provider", " OLLAMA ")
    monkeypatch.setattr("app.ai.factory.settings.ollama_base_url", "http://local")
    monkeypatch.setattr("app.ai.factory.settings.ollama_llm_model", "qwen3:test")
    monkeypatch.setattr("app.ai.factory.settings.ollama_llm_timeout_seconds", 44)
    monkeypatch.setattr("app.ai.factory.settings.ollama_llm_num_ctx", 4096)

    provider = create_ai_provider()

    assert isinstance(provider, OllamaProvider)
    assert isinstance(provider, AIProvider)
    assert provider._base_url == "http://local"
    assert provider._model == "qwen3:test"
    assert provider._timeout_seconds == 44
    assert provider._num_ctx == 4096
    assert provider._num_predict == 4608
    assert configured_ai_model() == "qwen3:test"


def test_factory_supports_feature_specific_ollama_output_budget(monkeypatch) -> None:
    monkeypatch.setattr("app.ai.factory.settings.ai_provider", "ollama")
    monkeypatch.setattr("app.ai.factory.settings.ollama_llm_num_predict", 4608)

    provider = create_ai_provider(ollama_num_predict=512)

    assert isinstance(provider, OllamaProvider)
    assert provider._num_predict == 512
