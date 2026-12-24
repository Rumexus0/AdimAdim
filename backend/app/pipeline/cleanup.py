"""Privacy TTL sweeper: deletes guest/unsaved uploads and unsaved solutions after 1 hour."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import CacheEntry, Feedback, RequestLog, SolutionRecord, Upload, UsageCounter
from app.logging import get_logger

log = get_logger(__name__)


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def run_cleanup_once(db: Session, *, now: datetime | None = None) -> dict[str, int]:
    """Delete expired unsaved uploads/solutions (1h TTL) and prune stale cache, quota, and log rows."""
    ts = _as_utc(now or datetime.now(timezone.utc))
    deleted_uploads = 0
    deleted_solutions = 0

    uploads = db.execute(select(Upload).where(Upload.saved.is_(False))).scalars().all()
    for u in uploads:
        if _as_utc(u.expires_at) <= ts:
            p = Path(u.file_path)
            try:
                if p.exists():
                    p.unlink()
            except OSError:
                log.warning("Could not unlink expired upload file")
            db.delete(u)
            deleted_uploads += 1

    expired_sol_ids: list[str] = []
    sols = db.execute(select(SolutionRecord).where(SolutionRecord.saved.is_(False))).scalars().all()
    for sol in sols:
        if sol.expires_at is not None and _as_utc(sol.expires_at) <= ts:
            expired_sol_ids.append(sol.id)
            db.delete(sol)
            deleted_solutions += 1

    usage_cutoff_day = (ts - timedelta(days=14)).strftime("%Y-%m-%d")
    cache_cutoff = ts - timedelta(days=30)
    logs_cutoff = ts - timedelta(days=90)

    deleted_feedback = 0
    if expired_sol_ids:
        deleted_feedback += int(
            db.execute(delete(Feedback).where(Feedback.solution_id.in_(expired_sol_ids))).rowcount or 0
        )
    deleted_feedback += int(
        db.execute(delete(Feedback).where(Feedback.created_at < logs_cutoff)).rowcount or 0
    )

    deleted_usage = int(
        db.execute(delete(UsageCounter).where(UsageCounter.day < usage_cutoff_day)).rowcount or 0
    )
    deleted_cache = int(
        db.execute(delete(CacheEntry).where(CacheEntry.created_at < cache_cutoff)).rowcount or 0
    )
    deleted_logs = int(
        db.execute(delete(RequestLog).where(RequestLog.created_at < logs_cutoff)).rowcount or 0
    )

    # Always commit: bulk DELETE statements open a write transaction even when 0 rows match.
    db.commit()
    if deleted_uploads or deleted_solutions or deleted_usage or deleted_cache or deleted_logs:
        log.info(
            "Privacy and retention cleanup completed",
            extra={
                "data": {
                    "deleted_uploads": deleted_uploads,
                    "deleted_solutions": deleted_solutions,
                    "deleted_usage": deleted_usage,
                    "deleted_cache": deleted_cache,
                    "deleted_logs": deleted_logs,
                }
            },
        )
    return {
        "deleted_uploads": deleted_uploads,
        "deleted_solutions": deleted_solutions,
        "deleted_usage": deleted_usage,
        "deleted_cache": deleted_cache,
        "deleted_logs": deleted_logs,
    }
