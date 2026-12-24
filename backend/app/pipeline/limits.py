"""Per-day rate limits (guest IP-HMAC: 5/day, signed-in user: 50/day) with server-error refund,
plus short-window upload burst protection."""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import time

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.models import UsageCounter
from app.llm.cost import utc_day


@dataclass(frozen=True)
class LimitResult:
    allowed: bool
    used: int
    limit: int
    remaining: int
    subject_key: str


def compute_client_key(ip: str, *, secret: str | None = None, now: datetime | None = None) -> str:
    s = secret or get_settings().ip_hmac_secret
    day = utc_day(now)
    return hmac.new(s.encode("utf-8"), f"{day}:{ip}".encode("utf-8"), hashlib.sha256).hexdigest()[:32]


def subject_key_for(*, user_id: str | None, client_key: str) -> str:
    return f"u:{user_id}" if user_id else f"g:{client_key}"


def _dialect_insert(db: Session):
    if db.get_bind().dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert as pg_insert

        return pg_insert
    from sqlalchemy.dialects.sqlite import insert as sqlite_insert

    return sqlite_insert


def _atomic_consume(db: Session, *, day: str, skey: str, limit: int) -> LimitResult:
    ins = (
        _dialect_insert(db)(UsageCounter)
        .values(day=day, subject_key=skey, count=0)
        .on_conflict_do_nothing(index_elements=["day", "subject_key"])
    )
    db.execute(ins)
    upd = (
        update(UsageCounter)
        .where(
            UsageCounter.day == day,
            UsageCounter.subject_key == skey,
            UsageCounter.count < limit,
        )
        .values(count=UsageCounter.count + 1)
        .returning(UsageCounter.count)
    )
    new_count = db.execute(upd).scalar_one_or_none()
    db.commit()
    if new_count is not None:
        used = int(new_count)
        return LimitResult(
            allowed=True,
            used=used,
            limit=limit,
            remaining=max(0, limit - used),
            subject_key=skey,
        )
    used = int(
        db.execute(
            select(UsageCounter.count).where(UsageCounter.day == day, UsageCounter.subject_key == skey)
        ).scalar_one_or_none()
        or limit
    )
    return LimitResult(allowed=False, used=used, limit=limit, remaining=0, subject_key=skey)


def check_and_consume(
    db: Session,
    *,
    user_id: str | None,
    client_key: str,
    now: datetime | None = None,
    settings: Settings | None = None,
) -> LimitResult:
    s = settings or get_settings()
    limit = s.user_daily_limit if user_id else s.guest_daily_limit
    skey = subject_key_for(user_id=user_id, client_key=client_key)
    day = utc_day(now)
    return _atomic_consume(db, day=day, skey=skey, limit=limit)


def check_daily_action(
    db: Session,
    *,
    action: str,
    user_id: str | None,
    client_key: str,
    limit: int,
    now: datetime | None = None,
) -> LimitResult:
    """Shared DB-backed daily quota counter for non-solve endpoints (e.g. extract, chat)."""
    skey = f"{action}:{subject_key_for(user_id=user_id, client_key=client_key)}"
    day = utc_day(now)
    return _atomic_consume(db, day=day, skey=skey, limit=limit)


def refund_quota(db: Session, *, subject_key: str, now: datetime | None = None) -> None:
    """Refund 1 solve on upstream/server error so users are never charged for failures."""
    day = utc_day(now)
    db.execute(
        update(UsageCounter)
        .where(
            UsageCounter.day == day,
            UsageCounter.subject_key == subject_key,
            UsageCounter.count > 0,
        )
        .values(count=UsageCounter.count - 1)
    )
    db.commit()


# Bounded in-memory per-minute upload burst limiter (capped at 8,192 keys against spoofed-key OOM)
_MAX_UPLOAD_KEYS = 8192
_upload_windows: dict[str, deque[float]] = {}
_last_prune_ts: float = 0.0


def check_upload_burst(client_key: str, *, max_per_minute: int = 20, now_ts: float | None = None) -> bool:
    global _last_prune_ts
    t = now_ts if now_ts is not None else time.monotonic()
    cutoff = t - 60.0
    if t - _last_prune_ts > 60.0 or len(_upload_windows) >= _MAX_UPLOAD_KEYS:
        stale = [k for k, dq in _upload_windows.items() if not dq or dq[-1] < cutoff]
        for k in stale:
            _upload_windows.pop(k, None)
        while len(_upload_windows) >= _MAX_UPLOAD_KEYS:
            _upload_windows.pop(next(iter(_upload_windows)), None)
        _last_prune_ts = t
    q = _upload_windows.get(client_key)
    if q is None:
        q = deque()
        _upload_windows[client_key] = q
    while q and q[0] < cutoff:
        q.popleft()
    if len(q) >= max_per_minute:
        return False
    q.append(t)
    return True
