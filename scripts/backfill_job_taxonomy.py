"""CLI runner for Job Taxonomy Backfill (JOB-TAXONOMY-BACKFILL-01).

Usage:
    python scripts/backfill_job_taxonomy.py [--dry-run] [--apply] [--limit N] [--verbose]

Default behavior is always --dry-run (safe, no database changes).
"""

import argparse
from pathlib import Path
import sys

# Ensure UTF-8 output on Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.database import SessionLocal
from app.services.job_taxonomy_backfill_service import JobTaxonomyBackfillService


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Backfill industry_group_id and job_position_id for legacy jobs safely."
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        default=False,
        help="Apply changes to the database. If omitted, runs in safe --dry-run mode.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Run without modifying database (default behavior).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of jobs to inspect.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        default=False,
        help="Show detailed list of all items needing review.",
    )

    args = parser.parse_args()
    apply_mode = bool(args.apply)

    db = SessionLocal()
    try:
        service = JobTaxonomyBackfillService(db)
        report = service.run_backfill(apply=apply_mode, limit=args.limit)
        print(service.format_report(report, verbose=args.verbose))
    finally:
        db.close()


if __name__ == "__main__":
    main()

