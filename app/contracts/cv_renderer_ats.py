import enum
import json
from dataclasses import dataclass
from pathlib import Path


class CVATSStatus(str, enum.Enum):
    UNREVIEWED = "UNREVIEWED"
    ATS_FRIENDLY = "ATS_FRIENDLY"
    ATS_CAUTION = "ATS_CAUTION"
    NOT_ATS_FRIENDLY = "NOT_ATS_FRIENDLY"


@dataclass(frozen=True)
class CVRendererATSQualification:
    status: CVATSStatus
    qualification_version: str
    evidence: str


_MANIFEST_PATH = Path(__file__).with_name("cv_renderer_ats_qualifications.json")
_RAW_MANIFEST = json.loads(_MANIFEST_PATH.read_text(encoding="utf-8"))
ATS_QUALIFICATION_VERSION: str = _RAW_MANIFEST["qualification_version"]
_QUALIFICATIONS: dict[str, CVRendererATSQualification] = {
    layout_key: CVRendererATSQualification(
        status=CVATSStatus(entry["status"]),
        qualification_version=ATS_QUALIFICATION_VERSION,
        evidence=entry["evidence"],
    )
    for layout_key, entry in _RAW_MANIFEST["renderers"].items()
}
_UNREVIEWED = CVRendererATSQualification(
    status=CVATSStatus.UNREVIEWED,
    qualification_version=ATS_QUALIFICATION_VERSION,
    evidence="No validated GJob ATS qualification evidence exists for this renderer.",
)


def get_cv_renderer_ats_qualification(layout_key: str | enum.Enum) -> CVRendererATSQualification:
    normalized = str(layout_key.value if isinstance(layout_key, enum.Enum) else layout_key)
    return _QUALIFICATIONS.get(normalized, _UNREVIEWED)


def cv_renderer_layout_keys_for_status(status: CVATSStatus) -> tuple[str, ...]:
    return tuple(
        layout_key
        for layout_key, qualification in _QUALIFICATIONS.items()
        if qualification.status == status
    )
