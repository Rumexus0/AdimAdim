"""Privacy TTL sweeper: deletes guest/unsaved uploads and unsaved solutions after 1 hour."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import SolutionRecord, Upload
from app.logging import get_logger

log = get_logger(__name__)


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def run_cleanup_once(db: Session, *, now: datetime | None = None) -> dict[str, int]:
    """Delete expired unsaved uploads (both file on disk and DB row) and expired unsaved solutions."""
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

    sols = db.execute(select(SolutionRecord).where(SolutionRecord.saved.is_(False))).scalars().all()
    for sol in sols:
        if sol.expires_at is not None and _as_utc(sol.expires_at) <= ts:
            db.delete(sol)
            deleted_solutions += 1

    if deleted_uploads or deleted_solutions:
        db.commit()
        log.info(
            "Privacy cleanup completed",
            extra={"data": {"deleted_uploads": deleted_uploads, "deleted_solutions": deleted_solutions}},
        )
    return {"deleted_uploads": deleted_uploads, "deleted_solutions": deleted_solutions}
