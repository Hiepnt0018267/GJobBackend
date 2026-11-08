"""Unit tests for Job Level Canonicalization (JOB-EXPERIENCE-LEVEL-MIGRATION-01).

Mandatory test matrix:
- Job chỉ có level.
- Job chỉ có experience_level (SENIOR/LEAD/MANAGER vs ENTRY/MID).
- Job có cả hai giống nhau.
- Job có cả hai mâu thuẫn.
- Job cả hai null.
- Canonical level resolution respects Product Owner approved decision.
- Never touches experience_requirement.
"""

import pytest

from app.models.job import ExperienceLevel, ExperienceRequirement, Job, JobLevel
from app.services.job_level_canonicalization import (
    APPROVED_EXPERIENCE_LEVEL_MAP,
    CanonicalResolutionStatus,
    UNMAPPED_EXPERIENCE_LEVELS,
    audit_and_backfill_job,
    check_level_conflict,
    get_canonical_job_level,
    resolve_canonical_job_level,
)


def test_approved_mapping_dictionary():
    assert APPROVED_EXPERIENCE_LEVEL_MAP == {
        ExperienceLevel.SENIOR: JobLevel.SENIOR,
        ExperienceLevel.LEAD: JobLevel.LEAD,
        ExperienceLevel.MANAGER: JobLevel.MANAGER,
    }
    assert UNMAPPED_EXPERIENCE_LEVELS == frozenset({
        ExperienceLevel.ENTRY,
        ExperienceLevel.MID,
    })


def test_job_with_only_level():
    for lvl in JobLevel:
        res = resolve_canonical_job_level(level=lvl, experience_level=None)
        assert res.canonical_level == lvl
        assert res.status == CanonicalResolutionStatus.EXISTING
        assert res.conflict_detected is False
        assert res.conflict_message is None
        assert get_canonical_job_level(level=lvl, experience_level=None) == lvl


def test_job_with_only_experience_level_confirmed():
    # SENIOR -> JobLevel.SENIOR
    res_senior = resolve_canonical_job_level(level=None, experience_level=ExperienceLevel.SENIOR)
    assert res_senior.canonical_level == JobLevel.SENIOR
    assert res_senior.status == CanonicalResolutionStatus.CONFIRMED_BACKFILL
    assert res_senior.conflict_detected is False
    assert get_canonical_job_level(level=None, experience_level=ExperienceLevel.SENIOR) == JobLevel.SENIOR

    # LEAD -> JobLevel.LEAD
    res_lead = resolve_canonical_job_level(level=None, experience_level=ExperienceLevel.LEAD)
    assert res_lead.canonical_level == JobLevel.LEAD
    assert res_lead.status == CanonicalResolutionStatus.CONFIRMED_BACKFILL
    assert res_lead.conflict_detected is False
    assert get_canonical_job_level(level=None, experience_level=ExperienceLevel.LEAD) == JobLevel.LEAD

    # MANAGER -> JobLevel.MANAGER
    res_manager = resolve_canonical_job_level(level=None, experience_level=ExperienceLevel.MANAGER)
    assert res_manager.canonical_level == JobLevel.MANAGER
    assert res_manager.status == CanonicalResolutionStatus.CONFIRMED_BACKFILL
    assert res_manager.conflict_detected is False
    assert get_canonical_job_level(level=None, experience_level=ExperienceLevel.MANAGER) == JobLevel.MANAGER


def test_job_with_only_experience_level_ambiguous_entry_mid():
    # ENTRY -> must NOT map automatically, keep None, status NEEDS_REVIEW
    res_entry = resolve_canonical_job_level(level=None, experience_level=ExperienceLevel.ENTRY)
    assert res_entry.canonical_level is None
    assert res_entry.status == CanonicalResolutionStatus.NEEDS_REVIEW
    assert res_entry.conflict_detected is False
    assert get_canonical_job_level(level=None, experience_level=ExperienceLevel.ENTRY) is None

    # MID -> must NOT map automatically, keep None, status NEEDS_REVIEW
    res_mid = resolve_canonical_job_level(level=None, experience_level=ExperienceLevel.MID)
    assert res_mid.canonical_level is None
    assert res_mid.status == CanonicalResolutionStatus.NEEDS_REVIEW
    assert res_mid.conflict_detected is False
    assert get_canonical_job_level(level=None, experience_level=ExperienceLevel.MID) is None


def test_job_with_both_matching():
    # SENIOR & SENIOR
    res_senior = resolve_canonical_job_level(level=JobLevel.SENIOR, experience_level=ExperienceLevel.SENIOR)
    assert res_senior.canonical_level == JobLevel.SENIOR
    assert res_senior.status == CanonicalResolutionStatus.EXISTING
    assert res_senior.conflict_detected is False

    # LEAD & LEAD
    res_lead = resolve_canonical_job_level(level=JobLevel.LEAD, experience_level=ExperienceLevel.LEAD)
    assert res_lead.canonical_level == JobLevel.LEAD
    assert res_lead.status == CanonicalResolutionStatus.EXISTING
    assert res_lead.conflict_detected is False

    # MANAGER & MANAGER
    res_manager = resolve_canonical_job_level(level=JobLevel.MANAGER, experience_level=ExperienceLevel.MANAGER)
    assert res_manager.canonical_level == JobLevel.MANAGER
    assert res_manager.status == CanonicalResolutionStatus.EXISTING
    assert res_manager.conflict_detected is False


def test_job_with_both_conflicting():
    # JUNIOR vs SENIOR
    res = resolve_canonical_job_level(level=JobLevel.JUNIOR, experience_level=ExperienceLevel.SENIOR)
    # Existing level takes priority and is never overwritten
    assert res.canonical_level == JobLevel.JUNIOR
    assert res.status == CanonicalResolutionStatus.EXISTING
    assert res.conflict_detected is True
    assert "Conflicting levels" in res.conflict_message
    assert "SENIOR" in res.conflict_message

    # SENIOR vs ENTRY
    res_entry = resolve_canonical_job_level(level=JobLevel.SENIOR, experience_level=ExperienceLevel.ENTRY)
    assert res_entry.canonical_level == JobLevel.SENIOR
    assert res_entry.status == CanonicalResolutionStatus.EXISTING
    assert res_entry.conflict_detected is True
    assert "contradicts ENTRY" in res_entry.conflict_message


def test_job_with_both_null():
    res = resolve_canonical_job_level(level=None, experience_level=None)
    assert res.canonical_level is None
    assert res.status == CanonicalResolutionStatus.EMPTY
    assert res.conflict_detected is False
    assert res.conflict_message is None
    assert get_canonical_job_level(level=None, experience_level=None) is None


def test_audit_and_backfill_job_preserves_experience_requirement():
    mock_job = Job(
        title="Test Job",
        description="Description",
        company_name="Acme Corp",
        experience_level=ExperienceLevel.SENIOR,
        level=None,
        experience_requirement=ExperienceRequirement.MORE_THAN_FIVE_YEARS,
    )
    # Dry run
    res_dry = audit_and_backfill_job(mock_job, apply=False)
    assert res_dry.status == CanonicalResolutionStatus.CONFIRMED_BACKFILL
    assert mock_job.level is None
    assert mock_job.experience_requirement == ExperienceRequirement.MORE_THAN_FIVE_YEARS

    # Apply
    res_apply = audit_and_backfill_job(mock_job, apply=True)
    assert res_apply.status == CanonicalResolutionStatus.CONFIRMED_BACKFILL
    assert mock_job.level == JobLevel.SENIOR
    # Rule 5: Không tự động thay đổi experience_requirement
    assert mock_job.experience_requirement == ExperienceRequirement.MORE_THAN_FIVE_YEARS

