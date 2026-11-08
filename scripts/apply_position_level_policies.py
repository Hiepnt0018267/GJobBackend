"""Assign explicit JobLevel policies to the existing GJob position catalog.

The command is a dry run unless --apply is supplied. Before applying it writes a
JSON snapshot of every current policy so the catalog can be restored manually.
It never changes jobs, matching inputs, embeddings, or scores.
"""

from __future__ import annotations

import argparse
import json
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from app.core.database import SessionLocal
from app.models.cv_template_taxonomy import CVJobPosition, CVJobPositionAllowedLevel
from app.models.job import Job, JobLevel


@dataclass(frozen=True)
class Policy:
    name: str
    allowed: tuple[JobLevel, ...]
    default: JobLevel


INTERN = Policy("intern", (JobLevel.INTERN,), JobLevel.INTERN)
FRESHER = Policy("fresher", (JobLevel.JUNIOR,), JobLevel.JUNIOR)
STAFF = Policy(
    "staff",
    (JobLevel.JUNIOR, JobLevel.STAFF, JobLevel.SENIOR),
    JobLevel.STAFF,
)
PROFESSIONAL = Policy(
    "professional",
    (JobLevel.JUNIOR, JobLevel.STAFF, JobLevel.SENIOR, JobLevel.LEAD),
    JobLevel.STAFF,
)
EXPERT = Policy(
    "expert",
    (JobLevel.SENIOR, JobLevel.LEAD, JobLevel.MANAGER, JobLevel.DIRECTOR),
    JobLevel.SENIOR,
)
LEAD = Policy(
    "lead",
    (JobLevel.SENIOR, JobLevel.LEAD, JobLevel.MANAGER),
    JobLevel.LEAD,
)
MANAGER = Policy(
    "manager",
    (JobLevel.SENIOR, JobLevel.LEAD, JobLevel.MANAGER, JobLevel.DIRECTOR),
    JobLevel.MANAGER,
)
MIXED_MANAGER = Policy(
    "mixed_manager",
    (JobLevel.STAFF, JobLevel.SENIOR, JobLevel.LEAD, JobLevel.MANAGER),
    JobLevel.STAFF,
)
DIRECTOR = Policy(
    "director",
    (JobLevel.DIRECTOR, JobLevel.EXECUTIVE),
    JobLevel.DIRECTOR,
)
FACTORY_DIRECTOR = Policy(
    "factory_director",
    (JobLevel.MANAGER, JobLevel.DIRECTOR),
    JobLevel.MANAGER,
)


EXACT_POLICIES: dict[str, Policy] = {
    "ROLE_G01_P08": DIRECTOR,  # Giám đốc kinh doanh
    "ROLE_G11_P07": FACTORY_DIRECTOR,  # Quản đốc / Giám đốc xưởng
    "ROLE_G05_P07": MANAGER,  # Kế toán trưởng
    "ROLE_G04_P11": MANAGER,  # Trưởng phòng Nhân sự
    "ROLE_G16_P01": MANAGER,  # Cửa hàng trưởng
    "ROLE_G02_P11": MANAGER,  # Marketing Manager / Leader
    "ROLE_G01_P07": MANAGER,  # Sales Manager / Leader
    "ROLE_G08_P06": MANAGER,  # Logistics Manager
    "ROLE_G12_P02": LEAD,  # Bếp trưởng / Bếp chính
    "ROLE_G12_P01": MIXED_MANAGER,  # Quản lý / Trợ lý quản lý F&B
    "ROLE_G12_P05": MIXED_MANAGER,  # Quản lý buồng phòng / Nhân viên phòng
    "ROLE_G01_P09": MIXED_MANAGER,  # Account Manager / Key Account
    "ROLE_G02_P07": MIXED_MANAGER,  # Brand Marketing / Brand Manager
    "ROLE_G03_P11": MIXED_MANAGER,  # Product / Project Manager
    "BUSINESS_DEVELOPMENT": Policy(
        "business_development",
        (JobLevel.JUNIOR, JobLevel.STAFF, JobLevel.SENIOR, JobLevel.LEAD, JobLevel.MANAGER),
        JobLevel.STAFF,
    ),
    "SEO_SPECIALIST": PROFESSIONAL,  # SEO Executive / SEO Leader
    "ROLE_G19_P02": EXPERT,  # Chuyên gia tái cấu trúc doanh nghiệp
    "ROLE_G04_P05": Policy(
        "hr_business_partner",
        (JobLevel.STAFF, JobLevel.SENIOR, JobLevel.LEAD, JobLevel.MANAGER),
        JobLevel.SENIOR,
    ),
    "ROLE_G04_P09": STAFF,  # Trợ lý / Thư ký ban giám đốc
}


AMBIGUOUS_CODES = {"HTHTH"}


def fold(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value.casefold())
    return "".join(char for char in decomposed if unicodedata.category(char) != "Mn").replace("đ", "d")


def policy_for(position: CVJobPosition) -> Policy | None:
    if position.code in AMBIGUOUS_CODES:
        return None
    if position.code in EXACT_POLICIES:
        return EXACT_POLICIES[position.code]

    name = fold(position.display_name)
    if "thuc tap sinh" in name or re.search(r"\bintern\b", name):
        return INTERN
    if "moi tot nghiep" in name or "fresher" in name:
        return FRESHER
    if "giam doc" in name:
        return DIRECTOR
    if "chuyen gia" in name:
        return EXPERT
    if any(token in name for token in ("truong phong", "manager", "quan ly kho", "quan ly kinh doanh")):
        return MANAGER
    if any(token in name for token in ("truong nhom", "team lead", "leader", "bep truong", "bep chinh")):
        return LEAD

    staff_markers = (
        "nhan vien",
        "cong nhan",
        "tai xe",
        "le tan",
        "thu ngan",
        "ky thuat vien",
        "giao dich vien",
        "huong dan vien",
        "pha che",
        "phuc vu",
        "tap vu",
        "mc /",
        "phong vien",
        "nha bao",
        "photographer",
        "bien dich",
        "phien dich",
        "bien tap vien",
        "kich ban vien",
        "ke toan",
        "sales admin",
        "sales support",
        "sales associate",
    )
    if any(token in name for token in staff_markers):
        return STAFF

    return PROFESSIONAL


def snapshot(positions: list[CVJobPosition]) -> list[dict[str, object]]:
    return [
        {
            "id": str(position.id),
            "code": position.code,
            "display_name": position.display_name,
            "allowed_levels": [level.value for level in position.allowed_levels],
            "default_level": position.default_level.value if position.default_level else None,
        }
        for position in positions
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="Persist the reviewed policies")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        positions = db.query(CVJobPosition).order_by(CVJobPosition.code).all()
        planned: list[tuple[CVJobPosition, Policy]] = []
        skipped: list[CVJobPosition] = []
        distribution: Counter[str] = Counter()

        for position in positions:
            policy = policy_for(position)
            if policy is None:
                skipped.append(position)
                continue
            planned.append((position, policy))
            distribution[policy.name] += 1

        print(f"positions={len(positions)} planned={len(planned)} skipped={len(skipped)}")
        print("distribution=" + json.dumps(dict(sorted(distribution.items())), ensure_ascii=True))
        for position in skipped:
            print(f"SKIP {position.code}: {position.display_name}")

        incompatible: list[tuple[str, str]] = []
        for position, policy in planned:
            jobs = db.query(Job).filter(Job.job_position_id == position.id).all()
            for job in jobs:
                if job.level is None or job.level not in policy.allowed:
                    incompatible.append((position.code, str(job.id)))
        print(f"existing_incompatible_jobs={len(incompatible)}")
        if incompatible:
            print("incompatible_position_codes=" + ",".join(sorted({code for code, _ in incompatible})))

        if not args.apply:
            print("DRY_RUN: no data changed")
            return

        backup_dir = Path(__file__).resolve().parents[1] / "evaluation" / "results" / "job-position-level-policy"
        backup_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup_path = backup_dir / f"policy-backup-{timestamp}.json"
        backup_path.write_text(
            json.dumps(snapshot(positions), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        for position, policy in planned:
            position.allowed_level_assignments = [
                CVJobPositionAllowedLevel(level=level) for level in policy.allowed
            ]
            position.default_level = policy.default

        db.commit()
        print(f"APPLIED: updated={len(planned)} backup={backup_path}")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
