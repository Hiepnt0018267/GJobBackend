"""Canonical job level resolution and audit helpers (JOB-EXPERIENCE-LEVEL-MIGRATION-01).

Implements the Product Owner approved decision:
- level is the single standard job level.
- Prioritizes existing job.level (never overwrites).
- Fallback strictly uses approved deterministic mappings:
    SENIOR  -> JobLevel.SENIOR
    LEAD    -> JobLevel.LEAD
    MANAGER -> JobLevel.MANAGER
- ENTRY and MID are NOT mapped automatically; kept as None and flagged for review.
- Detects and reports conflicts between existing level and legacy experience_level.
- Never mutates experience_requirement.
"""

from dataclasses import dataclass
import enum
from typing import Optional

from app.models.job import ExperienceLevel, Job, JobLevel


APPROVED_EXPERIENCE_LEVEL_MAP: dict[ExperienceLevel, JobLevel] = {
    ExperienceLevel.SENIOR: JobLevel.SENIOR,
    ExperienceLevel.LEAD: JobLevel.LEAD,
    ExperienceLevel.MANAGER: JobLevel.MANAGER,
}

UNMAPPED_EXPERIENCE_LEVELS: frozenset[ExperienceLevel] = frozenset({
    ExperienceLevel.ENTRY,
    ExperienceLevel.MID,
})


class CanonicalResolutionStatus(str, enum.Enum):
    EXISTING = "EXISTING"
    CONFIRMED_BACKFILL = "CONFIRMED_BACKFILL"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    EMPTY = "EMPTY"


@dataclass(frozen=True)
class CanonicalLevelResolution:
    canonical_level: Optional[JobLevel]
    status: CanonicalResolutionStatus
    conflict_detected: bool
    conflict_message: Optional[str] = None


def check_level_conflict(
    level: Optional[JobLevel],
    experience_level: Optional[ExperienceLevel],
) -> tuple[bool, Optional[str]]:
    """Detect whether existing level and experience_level contradict each other."""
    if level is None or experience_level is None:
        return False, None

    if experience_level in APPROVED_EXPERIENCE_LEVEL_MAP:
        expected = APPROVED_EXPERIENCE_LEVEL_MAP[experience_level]
        if level != expected:
            return (
                True,
                f"Conflicting levels: level='{level.value}' vs experience_level='{experience_level.value}' (expected '{expected.value}')",
            )
        return False, None

    if experience_level == ExperienceLevel.ENTRY:
        if level in (JobLevel.SENIOR, JobLevel.LEAD, JobLevel.MANAGER, JobLevel.DIRECTOR, JobLevel.EXECUTIVE):
            return (
                True,
                f"Conflicting levels: level='{level.value}' contradicts ENTRY experience_level",
            )
        return False, None

    if experience_level == ExperienceLevel.MID:
        if level in (JobLevel.INTERN, JobLevel.DIRECTOR, JobLevel.EXECUTIVE):
            return (
                True,
                f"Conflicting levels: level='{level.value}' contradicts MID experience_level",
            )
        return False, None

    return False, None


def resolve_canonical_job_level(
    level: Optional[JobLevel],
    experience_level: Optional[ExperienceLevel],
) -> CanonicalLevelResolution:
    """Inspect and resolve the canonical JobLevel according to approved policy."""
    conflict_detected, conflict_msg = check_level_conflict(level, experience_level)

    # 1. Existing level takes priority (never overwritten)
    if level is not None:
        return CanonicalLevelResolution(
            canonical_level=level,
            status=CanonicalResolutionStatus.EXISTING,
            conflict_detected=conflict_detected,
            conflict_message=conflict_msg,
        )

    # 2. Level is None, inspect experience_level
    if experience_level is None:
        return CanonicalLevelResolution(
            canonical_level=None,
            status=CanonicalResolutionStatus.EMPTY,
            conflict_detected=False,
            conflict_message=None,
        )

    # 3. Fallback only for approved mappings
    if experience_level in APPROVED_EXPERIENCE_LEVEL_MAP:
        mapped_level = APPROVED_EXPERIENCE_LEVEL_MAP[experience_level]
        return CanonicalLevelResolution(
            canonical_level=mapped_level,
            status=CanonicalResolutionStatus.CONFIRMED_BACKFILL,
            conflict_detected=False,
            conflict_message=None,
        )

    # 4. ENTRY / MID must not be guessed (kept as None, flagged for review)
    return CanonicalLevelResolution(
        canonical_level=None,
        status=CanonicalResolutionStatus.NEEDS_REVIEW,
        conflict_detected=False,
        conflict_message=None,
    )


def get_canonical_job_level(
    level: Optional[JobLevel],
    experience_level: Optional[ExperienceLevel],
) -> Optional[JobLevel]:
    """Return the resolved canonical JobLevel or None."""
    return resolve_canonical_job_level(level, experience_level).canonical_level


@dataclass
class BackfillAuditSummary:
    total_scanned: int = 0
    already_had_level: int = 0
    confirmed_backfilled: int = 0
    needs_review: int = 0
    both_null: int = 0
    conflicts_detected: int = 0
    conflict_details: list[dict[str, str]] = None

    def __post_init__(self):
        if self.conflict_details is None:
            self.conflict_details = []


def audit_and_backfill_job(job: Job, apply: bool = False) -> CanonicalLevelResolution:
    """Audit a job record, optionally applying confirmed backfill in-place (in session)."""
    resolution = resolve_canonical_job_level(job.level, job.experience_level)
    if apply and resolution.status == CanonicalResolutionStatus.CONFIRMED_BACKFILL:
        job.level = resolution.canonical_level
    return resolution

