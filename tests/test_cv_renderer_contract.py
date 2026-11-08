import json
from pathlib import Path

from app.models.cv_template import CVTemplateLayoutKey
from app.models.cv_template_taxonomy import CVCandidateStyle


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_renderer_manifest_matches_backend_enum_and_product_styles_are_bounded():
    manifest = json.loads((PROJECT_ROOT / "app" / "contracts" / "cv_renderer_keys.json").read_text(encoding="utf-8"))
    assert manifest == [value.value for value in CVTemplateLayoutKey]
    assert len(manifest) == len(set(manifest)) == 9
    assert [value.value for value in CVCandidateStyle] == ["SIMPLE", "PROFESSIONAL", "IMPRESSIVE"]


def test_renderer_defaults_are_identical_across_backend_and_frontend():
    backend = json.loads(
        (PROJECT_ROOT / "app" / "contracts" / "cv_renderer_defaults.json").read_text(encoding="utf-8")
    )
    frontend = json.loads(
        (PROJECT_ROOT.parent / "GJobFrontend" / "src" / "contracts" / "cvRendererDefaults.json").read_text(encoding="utf-8")
    )
    assert backend == frontend
    assert set(backend) == {value.value for value in CVTemplateLayoutKey}
    for config in backend.values():
        assert set(config) == {
            "primary_color", "secondary_color", "font_family", "font_scale",
            "section_spacing", "line_spacing", "heading_style", "default_section_visibility",
        }
