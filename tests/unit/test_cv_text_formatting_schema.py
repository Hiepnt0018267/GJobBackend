import pytest
from pydantic import ValidationError

from app.schemas.cv import CVPresentationUpdateRequest


def test_text_formatting_is_bounded_presentation_metadata():
    value = CVPresentationUpdateRequest.model_validate({
        "text_formatting": {
            "version": 1,
            "fields": {
                "summary": {
                    "spans": [
                        {"text": "Backend", "marks": {"bold": True, "font_size": 13, "color": "#15989b"}}
                    ]
                }
            },
        }
    })
    dumped = value.model_dump(mode="json", exclude_none=True)
    assert dumped["text_formatting"]["fields"]["summary"]["spans"][0]["marks"]["color"] == "#15989B"


@pytest.mark.parametrize("payload", [
    {"text_formatting": {"version": 1, "fields": {"../unsafe": {"spans": [{"text": "x", "marks": {}}]}}}},
    {"text_formatting": {"version": 1, "fields": {"summary": {"spans": [{"text": "x", "marks": {"font_size": 100}}]}}}},
    {"text_formatting": {"version": 1, "fields": {"summary": {"spans": [{"text": "x", "marks": {"color": "url(javascript:alert(1))"}}]}}}},
])
def test_text_formatting_rejects_unsafe_contract_values(payload):
    with pytest.raises(ValidationError):
        CVPresentationUpdateRequest.model_validate(payload)
