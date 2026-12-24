import math
import re
import unicodedata
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.candidate_public_profile import CandidatePublicProfile
from app.models.cv import CV, CVSourceType
from app.repositories.recruiter_talent_repository import RecruiterTalentRepository
from app.schemas.recruiter_talent import (
    RecruiterPublicCVDetail,
    RecruiterTalentDetailResponse,
    RecruiterTalentEducationPreview,
    RecruiterTalentExperiencePreview,
    RecruiterTalentListItem,
    RecruiterTalentListResponse,
    TalentExperienceBand,
    TalentSortBy,
)
from app.services.candidate_public_profile_service import extract_cv_skill_names
from app.services.cv_service import CVService


_YEAR_MONTH_RE = re.compile(r"^(?P<year>\d{4})(?:[-/](?P<month>\d{1,2}))?")
_MONTH_YEAR_RE = re.compile(r"^(?P<month>\d{1,2})[-/](?P<year>\d{4})$")
_STREET_HINT_RE = re.compile(
    r"(\d|ngõ|ngách|hẻm|số\s*\d|đường|phố|tòa\s*nhà|tầng|chung\s*cư|street|road|ward|phường|xã)",
    re.IGNORECASE,
)

_LOCATION_ALIASES: dict[str, tuple[str, ...]] = {
    "hcm": ("ho chi minh", "tphcm", "tp hcm", "sai gon"),
    "tphcm": ("ho chi minh", "tphcm", "tp hcm", "sai gon"),
    "tp hcm": ("ho chi minh", "tphcm", "tp hcm", "sai gon"),
    "ho chi minh": ("ho chi minh", "tphcm", "tp hcm", "sai gon"),
    "hn": ("ha noi", "hanoi"),
    "ha noi": ("ha noi", "hanoi"),
    "hanoi": ("ha noi", "hanoi"),
    "da nang": ("da nang", "danang"),
    "danang": ("da nang", "danang"),
}


def _fold_vi(text: str | None) -> str:
    """Accent-insensitive, case-folded Vietnamese/Latin normalizer."""
    if not text:
        return ""
    replaced = text.replace("đ", "d").replace("Đ", "D")
    decomposed = unicodedata.normalize("NFKD", replaced)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(stripped.casefold().split())


def _tokenize_folded(query: str | None) -> list[str]:
    folded = _fold_vi(query)
    if not folded:
        return []
    return [tok for tok in re.split(r"[\s,;]+", folded) if tok]


def _flatten_json_values(value: Any) -> list[str]:
    out: list[str] = []
    if isinstance(value, str):
        if value.strip():
            out.append(value)
    elif isinstance(value, list):
        for item in value:
            out.extend(_flatten_json_values(item))
    elif isinstance(value, dict):
        for item in value.values():
            out.extend(_flatten_json_values(item))
    return out


def _extract_safe_city_location(profile: CandidatePublicProfile, cv: CV) -> str | None:
    """Return only city/province-level location, stripping street addresses to protect privacy."""
    personal = cv.personal_info if isinstance(cv.personal_info, dict) else {}
    raw_candidates = [
        profile.desired_location,
        personal.get("address") if isinstance(personal.get("address"), str) else None,
        profile.user.address if profile.user is not None else None,
    ]
    for raw in raw_candidates:
        if not raw or not raw.strip():
            continue
        parts = [part.strip() for part in re.split(r"[,;\n]+", raw) if part.strip()]
        if not parts:
            continue
        for segment in reversed(parts):
            lowered = segment.casefold()
            if lowered in {"việt nam", "viet nam", "vietnam", "vn"}:
                continue
            if not _STREET_HINT_RE.search(segment):
                return segment[:80]
    return None


def _parse_year_month(value: Any) -> tuple[int, int] | None:
    now = datetime.now(timezone.utc)
    if isinstance(value, dict):
        if value.get("state") == "current":
            return (now.year, now.month)
        year = value.get("year")
        month = value.get("month") or 1
        if isinstance(year, int) and 1970 <= year <= now.year + 1:
            return (year, max(1, min(12, int(month))))
        return None
    if isinstance(value, str):
        cleaned = value.strip()
        if not cleaned:
            return None
        if cleaned.casefold() in {"present", "current", "now", "hiện tại", "nay"}:
            return (now.year, now.month)
        m_ym = _YEAR_MONTH_RE.match(cleaned)
        if m_ym:
            year = int(m_ym.group("year"))
            month = int(m_ym.group("month") or 1)
            if 1970 <= year <= now.year + 1:
                return (year, max(1, min(12, month)))
        m_my = _MONTH_YEAR_RE.match(cleaned)
        if m_my:
            year = int(m_my.group("year"))
            month = int(m_my.group("month"))
            if 1970 <= year <= now.year + 1:
                return (year, max(1, min(12, month)))
    return None


def _compute_experience_months(cv: CV) -> int | None:
    if not isinstance(cv.experiences, list) or not cv.experiences:
        return None
    now = datetime.now(timezone.utc)
    intervals: list[tuple[int, int]] = []
    for raw in cv.experiences:
        if not isinstance(raw, dict):
            continue
        start = _parse_year_month(raw.get("start_date"))
        if start is None:
            continue
        if raw.get("is_current"):
            end = (now.year, now.month)
        else:
            end = _parse_year_month(raw.get("end_date"))
        if end is None:
            continue
        start_idx = start[0] * 12 + (start[1] - 1)
        end_idx = end[0] * 12 + (end[1] - 1)
        if end_idx >= start_idx:
            intervals.append((start_idx, end_idx + 1))

    if not intervals:
        return None
    intervals.sort()
    merged: list[tuple[int, int]] = [intervals[0]]
    for start_idx, end_idx in intervals[1:]:
        prev_start, prev_end = merged[-1]
        if start_idx <= prev_end:
            merged[-1] = (prev_start, max(prev_end, end_idx))
        else:
            merged.append((start_idx, end_idx))
    total = sum(end_idx - start_idx for start_idx, end_idx in merged)
    return total if total > 0 else None


def _format_experience_duration(months: int | None) -> str | None:
    if months is None or months <= 0:
        return None
    years, rem_months = divmod(months, 12)
    if years == 0:
        return f"{rem_months} tháng"
    if rem_months == 0:
        return f"{years} năm"
    return f"{years} năm {rem_months} tháng"


def _matches_experience_band(
    months: int | None,
    exp_count: int,
    band: TalentExperienceBand,
) -> bool:
    if band == TalentExperienceBand.NO_EXPERIENCE:
        return (months is None or months == 0) and exp_count == 0
    if band == TalentExperienceBand.UNDER_1_YEAR:
        if months is not None:
            return 0 < months < 12
        return exp_count > 0
    if months is None:
        return False
    if band == TalentExperienceBand.ONE_TO_THREE_YEARS:
        return 12 <= months < 36
    if band == TalentExperienceBand.THREE_TO_FIVE_YEARS:
        return 36 <= months < 60
    if band == TalentExperienceBand.OVER_FIVE_YEARS:
        return months >= 60
    return True


def _format_cv_date_token(value: Any) -> str | None:
    if isinstance(value, str):
        cleaned = value.strip()
        return cleaned or None
    if isinstance(value, dict):
        if value.get("state") == "current":
            return "Hiện tại"
        year = value.get("year")
        month = value.get("month")
        if year and month:
            return f"{int(month):02d}/{year}"
        if year:
            return str(year)
    return None


def _extract_experience_highlights(
    cv: CV, *, limit: int = 2
) -> tuple[list[RecruiterTalentExperiencePreview], int]:
    if not isinstance(cv.experiences, list):
        return [], 0
    valid: list[RecruiterTalentExperiencePreview] = []
    for raw in cv.experiences:
        if not isinstance(raw, dict):
            continue
        position = str(raw.get("position") or "").strip()
        company = str(raw.get("company_name") or "").strip() or None
        if not position and not company:
            continue
        start = _format_cv_date_token(raw.get("start_date"))
        end = "Hiện tại" if raw.get("is_current") else _format_cv_date_token(raw.get("end_date"))
        period = f"{start} – {end}" if (start and end) else (start or end)
        valid.append(
            RecruiterTalentExperiencePreview(
                position=position or (company or ""),
                company_name=company if position else None,
                period=period,
            )
        )
    return valid[:limit], len(valid)


def _extract_education_highlights(
    cv: CV, *, limit: int = 2
) -> list[RecruiterTalentEducationPreview]:
    if not isinstance(cv.educations, list):
        return []
    highlights: list[RecruiterTalentEducationPreview] = []
    for raw in cv.educations:
        if not isinstance(raw, dict):
            continue
        school = str(raw.get("school_name") or "").strip()
        if not school:
            continue
        degree = str(raw.get("degree") or "").strip() or None
        field = str(raw.get("field_of_study") or "").strip() or None
        highlights.append(
            RecruiterTalentEducationPreview(
                school_name=school,
                degree=degree,
                field_of_study=field,
            )
        )
        if len(highlights) >= limit:
            break
    return highlights


def _extract_cv_skills(cv: CV, *, limit: int = 10) -> list[str]:
    skills = extract_cv_skill_names(cv, limit=limit)
    if len(skills) >= limit:
        return skills
    seen = {s.casefold() for s in skills}
    for proj in cv.projects or []:
        if not isinstance(proj, dict):
            continue
        for tech in proj.get("technologies") or []:
            cleaned = " ".join(str(tech).split()).strip()
            if not cleaned:
                continue
            key = cleaned.casefold()
            if key not in seen:
                seen.add(key)
                skills.append(cleaned)
                if len(skills) >= limit:
                    return skills
    return skills


def _sanitize_public_cv(cv: CV) -> RecruiterPublicCVDetail:
    personal = cv.personal_info if isinstance(cv.personal_info, dict) else {}

    def _safe_url(key: str) -> str | None:
        value = personal.get(key)
        return str(value) if value else None

    return RecruiterPublicCVDetail(
        id=cv.id,
        title=cv.title,
        source_type=cv.source_type,
        original_filename=cv.original_filename,
        mime_type=cv.mime_type,
        file_size=cv.file_size,
        uploaded_at=cv.uploaded_at,
        has_uploaded_file=bool(
            cv.source_type == CVSourceType.UPLOADED and cv.storage_key
        ),
        career_objective=cv.career_objective,
        linkedin_url=_safe_url("linkedin_url"),
        github_url=_safe_url("github_url"),
        portfolio_url=_safe_url("portfolio_url"),
        educations=list(cv.educations or []),
        experiences=list(cv.experiences or []),
        skills=list(cv.skills or []),
        projects=list(cv.projects or []),
        certificates=list(cv.certificates or []),
        languages=list(cv.languages or []),
        updated_at=cv.updated_at,
    )


def _matches_location(profile: CandidatePublicProfile, cv: CV, query: str) -> bool:
    folded_q = _fold_vi(query)
    if not folded_q:
        return True
    personal = cv.personal_info if isinstance(cv.personal_info, dict) else {}
    location_haystack = _fold_vi(
        " ".join(
            part
            for part in (
                profile.desired_location,
                personal.get("address") if isinstance(personal.get("address"), str) else None,
                profile.user.address if profile.user is not None else None,
            )
            if part
        )
    )
    if not location_haystack:
        return False
    aliases = _LOCATION_ALIASES.get(folded_q)
    if aliases:
        return any(alias in location_haystack for alias in aliases)
    return all(tok in location_haystack for tok in _tokenize_folded(folded_q))


def _profile_matches_filters(
    profile: CandidatePublicProfile,
    item: RecruiterTalentListItem,
    *,
    search_tokens: list[str],
    experience_band: TalentExperienceBand | None,
    skills: list[str],
    location: str | None,
    education: str | None,
    language_or_cert: str | None,
    company: str | None,
    exclude_keywords: list[str],
) -> bool:
    cv = profile.public_cv
    assert cv is not None

    if experience_band is not None and not _matches_experience_band(
        item.experience_months, item.experience_total_count, experience_band
    ):
        return False

    if location and not _matches_location(profile, cv, location):
        return False

    if education:
        edu_haystack = _fold_vi(" ".join(_flatten_json_values(cv.educations)))
        if not all(tok in edu_haystack for tok in _tokenize_folded(education)):
            return False

    if company:
        comp_parts = [
            f"{e.get('company_name', '')} {e.get('position', '')}"
            for e in (cv.experiences or [])
            if isinstance(e, dict)
        ]
        comp_haystack = _fold_vi(" ".join(comp_parts))
        if not all(tok in comp_haystack for tok in _tokenize_folded(company)):
            return False

    if language_or_cert:
        lang_cert_haystack = _fold_vi(
            " ".join(
                _flatten_json_values(cv.languages)
                + _flatten_json_values(cv.certificates)
                + _flatten_json_values(cv.skills)
            )
        )
        if not all(tok in lang_cert_haystack for tok in _tokenize_folded(language_or_cert)):
            return False

    if skills:
        skills_haystack = _fold_vi(
            " ".join(
                _flatten_json_values(cv.skills)
                + _flatten_json_values(cv.projects)
                + _flatten_json_values(cv.experiences)
            )
        )
        for raw_skill in skills:
            folded_skill = _fold_vi(raw_skill)
            if folded_skill and folded_skill not in skills_haystack:
                return False

    if search_tokens or exclude_keywords:
        personal = cv.personal_info if isinstance(cv.personal_info, dict) else {}
        full_haystack = _fold_vi(
            " ".join(
                [
                    profile.user.full_name or "",
                    profile.headline or "",
                    profile.summary or "",
                    profile.desired_location or "",
                    str(personal.get("address") or ""),
                    profile.user.address or "",
                    cv.title or "",
                    cv.career_objective or "",
                    *_flatten_json_values(cv.skills),
                    *_flatten_json_values(cv.experiences),
                    *_flatten_json_values(cv.educations),
                    *_flatten_json_values(cv.projects),
                    *_flatten_json_values(cv.certificates),
                    *_flatten_json_values(cv.languages),
                ]
            )
        )
        if search_tokens and not all(tok in full_haystack for tok in search_tokens):
            return False
        for raw_ex in exclude_keywords:
            folded_ex = _fold_vi(raw_ex)
            if folded_ex and folded_ex in full_haystack:
                return False

    return True


class RecruiterTalentService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = RecruiterTalentRepository(db)

    @staticmethod
    def _to_list_item(profile: CandidatePublicProfile) -> RecruiterTalentListItem:
        user = profile.user
        cv = profile.public_cv
        assert cv is not None

        exp_highlights, exp_total = _extract_experience_highlights(cv, limit=2)
        exp_months = _compute_experience_months(cv)
        derived_headline = (
            (exp_highlights[0].position if exp_highlights else None)
            or cv.title
            or profile.headline
        )
        career_objective = cv.career_objective or profile.summary or user.bio
        latest_updated = max(profile.updated_at, cv.updated_at)

        return RecruiterTalentListItem(
            candidate_id=profile.user_id,
            full_name=user.full_name,
            avatar_url=None,
            headline=derived_headline,
            location=_extract_safe_city_location(profile, cv),
            experience_months=exp_months,
            experience_duration_label=_format_experience_duration(exp_months),
            experience_total_count=exp_total,
            experience_highlights=exp_highlights,
            education_highlights=_extract_education_highlights(cv, limit=2),
            career_objective=career_objective,
            skills=_extract_cv_skills(cv, limit=10),
            public_cv_id=cv.id,
            public_cv_title=cv.title,
            public_cv_source_type=cv.source_type,
            published_at=profile.published_at,
            updated_at=latest_updated,
        )

    def list_talents(
        self,
        *,
        search: str | None = None,
        experience_band: TalentExperienceBand | None = None,
        skills: list[str] | None = None,
        location: str | None = None,
        education: str | None = None,
        language_or_cert: str | None = None,
        company: str | None = None,
        exclude_keywords: list[str] | None = None,
        sort_by: TalentSortBy = TalentSortBy.updated_desc,
        page: int = 1,
        page_size: int = 10,
    ) -> RecruiterTalentListResponse:
        search_tokens = _tokenize_folded(search)
        clean_skills = [s.strip() for s in (skills or []) if s and s.strip()]
        clean_excludes = [e.strip() for e in (exclude_keywords or []) if e and e.strip()]
        clean_location = location.strip() if location and location.strip() else None
        clean_education = education.strip() if education and education.strip() else None
        clean_lang_cert = (
            language_or_cert.strip()
            if language_or_cert and language_or_cert.strip()
            else None
        )
        clean_company = company.strip() if company and company.strip() else None

        can_paginate_in_sql = (
            sort_by == TalentSortBy.updated_desc
            and not search_tokens
            and experience_band is None
            and not clean_skills
            and clean_location is None
            and clean_education is None
            and clean_lang_cert is None
            and clean_company is None
            and not clean_excludes
        )
        if can_paginate_in_sql:
            page_profiles, total = self.repo.list_public_profiles_page(
                page=page, page_size=page_size
            )
            total_pages = math.ceil(total / page_size) if total > 0 else 0
            return RecruiterTalentListResponse(
                items=[self._to_list_item(profile) for profile in page_profiles],
                page=page,
                page_size=page_size,
                total=total,
                total_pages=total_pages,
            )

        profiles = self.repo.list_all_public_profiles()
        items: list[RecruiterTalentListItem] = []
        for profile in profiles:
            item = self._to_list_item(profile)
            if _profile_matches_filters(
                profile,
                item,
                search_tokens=search_tokens,
                experience_band=experience_band,
                skills=clean_skills,
                location=clean_location,
                education=clean_education,
                language_or_cert=clean_lang_cert,
                company=clean_company,
                exclude_keywords=clean_excludes,
            ):
                items.append(item)

        if sort_by == TalentSortBy.experience_desc:
            items.sort(
                key=lambda item: (
                    -(item.experience_months if item.experience_months is not None else -1),
                    -item.experience_total_count,
                    -item.updated_at.timestamp(),
                    str(item.candidate_id),
                )
            )
        else:
            items.sort(
                key=lambda item: (
                    -item.updated_at.timestamp(),
                    str(item.candidate_id),
                )
            )

        total = len(items)
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        start = (page - 1) * page_size
        return RecruiterTalentListResponse(
            items=items[start : start + page_size],
            page=page,
            page_size=page_size,
            total=total,
            total_pages=total_pages,
        )

    def get_talent_detail(
        self, candidate_id: uuid.UUID
    ) -> RecruiterTalentDetailResponse:
        profile = self.repo.get_public_profile_by_candidate_id(candidate_id)
        if profile is None or profile.public_cv is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Hồ sơ ứng viên không tồn tại hoặc đang ở chế độ riêng tư.",
            )
        base = self._to_list_item(profile).model_dump()
        return RecruiterTalentDetailResponse(
            **base,
            public_cv=_sanitize_public_cv(profile.public_cv),
        )

    def get_public_cv_file(self, candidate_id: uuid.UUID) -> tuple[CV, Path]:
        profile = self.repo.get_public_profile_by_candidate_id(candidate_id)
        if profile is None or profile.public_cv is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Không tìm thấy CV công khai cho ứng viên này.",
            )
        cv = profile.public_cv
        if cv.source_type != CVSourceType.UPLOADED or not cv.storage_key:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="CV công khai này là CV tạo trực tuyến, không có tệp tải lên đính kèm.",
            )
        file_path = CVService(self.db).get_uploaded_file_path(cv)
        return cv, file_path
