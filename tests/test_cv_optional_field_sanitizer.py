import asyncio
import copy
import json

import httpx
import pytest
from pydantic import ValidationError

from app.ai.ollama_provider import OllamaProvider
from app.ai.ollama_token_budget import PromptAccounting
from app.schemas.cv_extraction_wire import CVExtractionProviderResponse
from app.schemas.cv_optional_field_sanitizer import sanitize_optional_cv_fields
from app.services.cv_structured_extraction_service import (
    CVExtractionCorrectionError,
    CVStructuredExtractionService,
)


class _Diagnostics:
    def __init__(self):
        self.events = {}

    def record_contact_field_drop(self, field, code):
        self.events[(field, code)] = {"field": field, "code": code}


class _RawProvider:
    def __init__(self, payload):
        self.payload = payload
        self.calls = 0

    async def generate_structured(self, **_):
        self.calls += 1
        return copy.deepcopy(self.payload)


class _Counter:
    async def count(self, _):
        return PromptAccounting(100, 0, 10240)


def _ollama(payload):
    def handler(_):
        return httpx.Response(
            200,
            json={
                "done": True,
                "done_reason": "stop",
                "message": {"content": json.dumps(payload)},
                "prompt_eval_count": 100,
                "eval_count": 20,
            },
        )

    return OllamaProvider(
        base_url="http://mock.invalid",
        model="qwen3:8b",
        transport=httpx.MockTransport(handler),
        token_counter=_Counter(),
        max_retries=0,
    )


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("github.com/test", "https://github.com/test"),
        ("www.github.com/test", "https://www.github.com/test"),
        ("https://github.com/test", "https://github.com/test"),
    ],
)
def test_github_valid_values_are_normalized_or_preserved(value, expected):
    result = sanitize_optional_cv_fields(
        {"personal_info": {"github_url": value}}
    )
    assert result["personal_info"]["github_url"] == expected


@pytest.mark.parametrize(
    "value",
    [
        "github.con/test",
        "github.com.evil.com/test",
        "notgithub.com/test",
        "testuser",
        "@test",
        "N/A",
        "javascript:alert(1)",
        "data:text/html,test",
        "file:///tmp/test",
    ],
)
def test_github_invalid_or_unsafe_values_are_dropped(value):
    result = sanitize_optional_cv_fields(
        {"personal_info": {"github_url": value}}
    )
    assert result["personal_info"]["github_url"] is None


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("linkedin.com/in/test", "https://linkedin.com/in/test"),
        ("www.linkedin.com/in/test", "https://www.linkedin.com/in/test"),
        ("https://linkedin.com/in/test", "https://linkedin.com/in/test"),
    ],
)
def test_linkedin_valid_values_are_normalized_or_preserved(value, expected):
    result = sanitize_optional_cv_fields(
        {"personal_info": {"linkedin_url": value}}
    )
    assert result["personal_info"]["linkedin_url"] == expected


@pytest.mark.parametrize(
    "value",
    [
        "linkedin.com.evil.com/in/test",
        "notlinkedin.com/in/test",
        "evil.com/in/test",
        "javascript:alert(1)",
    ],
)
def test_linkedin_rejects_other_hosts_and_unsafe_schemes(value):
    result = sanitize_optional_cv_fields(
        {"personal_info": {"linkedin_url": value}}
    )
    assert result["personal_info"]["linkedin_url"] is None


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("example.com/portfolio", "https://example.com/portfolio"),
        ("https://example.com/project", "https://example.com/project"),
        ("http://example.com/project", "http://example.com/project"),
    ],
)
def test_generic_urls_are_normalized_or_preserved(value, expected):
    result = sanitize_optional_cv_fields(
        {"personal_info": {"portfolio_url": value}}
    )
    assert result["personal_info"]["portfolio_url"] == expected


@pytest.mark.parametrize(
    "value",
    [
        "https://user:pass@example.com",
        "example",
        "bad host.com/path",
        "https://example..com",
        "ftp://example.com/file",
        "vbscript:msgbox(1)",
    ],
)
def test_generic_urls_reject_credentials_bad_hosts_and_schemes(value):
    result = sanitize_optional_cv_fields(
        {"personal_info": {"portfolio_url": value}}
    )
    assert result["personal_info"]["portfolio_url"] is None


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("person@example.com", "person@example.com"),
        ("abc@", None),
        ("not-an-email", None),
        ("N/A", None),
    ],
)
def test_email_is_preserved_or_dropped_without_guessing(value, expected):
    result = sanitize_optional_cv_fields({"personal_info": {"email": value}})
    assert result["personal_info"]["email"] == expected


def test_syntactically_valid_email_typo_is_not_guessed_or_corrected():
    result = sanitize_optional_cv_fields(
        {"personal_info": {"email": "person@gmial.com"}}
    )
    assert result["personal_info"]["email"] == "person@gmial.com"


@pytest.mark.parametrize(
    "value",
    ["+84 912 345 678", "(024) 1234-5678", "0912.345.678", "0912 345 678"],
)
def test_phone_preserves_supported_formatting(value):
    result = sanitize_optional_cv_fields({"personal_info": {"phone": value}})
    assert result["personal_info"]["phone"] == value


@pytest.mark.parametrize(
    "value",
    ["+", "---", "()", "12-34", "abc123", "0912 ext abc", "1234567890123456", "1" * 21],
)
def test_phone_rejects_non_phone_values_and_bounds(value):
    result = sanitize_optional_cv_fields({"personal_info": {"phone": value}})
    assert result["personal_info"]["phone"] is None


def test_project_certificate_urls_and_input_immutability():
    payload = {
        "projects": [
            {"name": "Valid", "project_url": "example.com/project"},
            {"name": "Invalid", "project_url": "javascript:alert(1)"},
        ],
        "certificates": [
            {"name": "Valid", "credential_url": "https://example.com/cert"},
            {"name": "Invalid", "credential_url": "not a url"},
        ],
    }
    original = copy.deepcopy(payload)

    result = sanitize_optional_cv_fields(payload)

    assert payload == original
    assert result["projects"][0]["project_url"] == "https://example.com/project"
    assert result["projects"][1]["project_url"] is None
    assert result["certificates"][0]["credential_url"] == "https://example.com/cert"
    assert result["certificates"][1]["credential_url"] is None


def test_sanitizer_is_idempotent_and_diagnostics_are_unique_and_value_free():
    raw_values = ["private@", "github.com.evil.com/private", "abc123"]
    payload = {
        "personal_info": {
            "email": raw_values[0],
            "github_url": raw_values[1],
            "phone": raw_values[2],
        }
    }
    diagnostics = _Diagnostics()

    first = sanitize_optional_cv_fields(payload, diagnostics)
    second = sanitize_optional_cv_fields(first, diagnostics)
    serialized = json.dumps(list(diagnostics.events.values()))

    assert first == second
    assert len(diagnostics.events) == 3
    assert all(raw not in serialized for raw in raw_values)


def test_avatar_is_removed_from_ai_wire_and_cannot_fail_validation():
    schema = CVExtractionProviderResponse.model_json_schema()
    assert "avatar_url" not in schema["$defs"]["CVPersonalInfoWire"]["properties"]

    result = CVExtractionProviderResponse.model_validate(
        {"personal_info": {"avatar_url": "not-a-url", "full_name": "Candidate"}}
    )
    assert result.personal_info.full_name == "Candidate"
    assert not hasattr(result.personal_info, "avatar_url")


def test_ollama_sanitizes_before_its_pydantic_validation():
    service = CVStructuredExtractionService(
        provider=_ollama(
            {
                "personal_info": {"github_url": "github.com/test"},
                "experiences": [{"company_name": "A", "position": "Engineer"}],
            }
        )
    )

    result = asyncio.run(service.extract_from_text("Synthetic CV"))

    assert str(result.personal_info.github_url) == "https://github.com/test"
    assert service.last_diagnostics.snapshot()["contact_fields_dropped"] == 0


def test_ollama_invalid_field_is_counted_once_across_both_boundaries(caplog):
    raw_url = "github.com.evil.com/private-value"
    service = CVStructuredExtractionService(
        provider=_ollama({"personal_info": {"github_url": raw_url}})
    )

    result = asyncio.run(service.extract_from_text("Synthetic CV"))
    diagnostics = service.last_diagnostics.snapshot()

    assert result.personal_info.github_url is None
    assert diagnostics["contact_fields_dropped"] == 1
    assert diagnostics["contact_field_drops"] == [
        {
            "field": "personal_info.github_url",
            "code": "INVALID_OPTIONAL_FIELD_DROPPED",
        }
    ]
    assert raw_url not in json.dumps(diagnostics)
    assert raw_url not in caplog.text


def test_gemini_style_raw_dict_uses_same_service_sanitizer_without_repair():
    provider = _RawProvider(
        {
            "personal_info": {
                "email": "abc@",
                "github_url": "github.com.evil.com/test",
                "linkedin_url": "linkedin.com/in/test",
            },
            "educations": [{"school_name": "University"}],
            "experiences": [{"company_name": "A", "position": "Engineer"}],
            "skills": [{"name": "Python"}],
        }
    )
    repair = _RawProvider({})
    service = CVStructuredExtractionService(provider=provider, repair_provider=repair)

    result = asyncio.run(service.extract_from_text("Synthetic CV"))
    diagnostics = service.last_diagnostics.snapshot()

    assert result.personal_info.email is None
    assert result.personal_info.github_url is None
    assert str(result.personal_info.linkedin_url) == "https://linkedin.com/in/test"
    assert result.experiences[0].position == "Engineer"
    assert provider.calls == 1
    assert repair.calls == 0
    assert diagnostics["contact_fields_dropped"] == 2
    assert len(diagnostics["contact_field_drops"]) == 2


def test_core_structural_error_still_fails():
    provider = _RawProvider({"experiences": "not-a-list"})
    repair = _RawProvider({})
    service = CVStructuredExtractionService(provider=provider, repair_provider=repair)

    with pytest.raises(CVExtractionCorrectionError):
        asyncio.run(service.extract_from_text("Synthetic CV"))

    assert provider.calls == 1
    assert repair.calls == 0
