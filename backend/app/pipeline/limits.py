"""Per-day rate limits (guest IP-HMAC: 5/day, signed-in user: 50/day) with server-error refund,
plus short-window upload burst protection."""
from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import time

from sqlalchemy import select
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

    row = db.execute(
        select(UsageCounter).where(UsageCounter.day == day, UsageCounter.subject_key == skey)
    ).scalar_one_or_none()

    if row is None:
        row = UsageCounter(day=day, subject_key=skey, count=0)
        db.add(row)

    if row.count >= limit:
        return LimitResult(allowed=False, used=row.count, limit=limit, remaining=0, subject_key=skey)

    row.count += 1
    db.commit()
    return LimitResult(
        allowed=True,
        used=row.count,
        limit=limit,
        remaining=max(0, limit - row.count),
        subject_key=skey,
    )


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
    row = db.execute(
        select(UsageCounter).where(UsageCounter.day == day, UsageCounter.subject_key == skey)
    ).scalar_one_or_none()
    if row is None:
        row = UsageCounter(day=day, subject_key=skey, count=0)
        db.add(row)
    if row.count >= limit:
        return LimitResult(allowed=False, used=row.count, limit=limit, remaining=0, subject_key=skey)
    row.count += 1
    db.commit()
    return LimitResult(
        allowed=True,
        used=row.count,
        limit=limit,
        remaining=max(0, limit - row.count),
        subject_key=skey,
    )


def refund_quota(db: Session, *, subject_key: str, now: datetime | None = None) -> None:
    """Refund 1 solve on upstream/server error so users are never charged for failures."""
    day = utc_day(now)
    row = db.execute(
        select(UsageCounter).where(UsageCounter.day == day, UsageCounter.subject_key == subject_key)
    ).scalar_one_or_none()
    if row is not None and row.count > 0:
        row.count -= 1
        db.commit()


# Bounded in-memory per-minute upload burst limiter (prunes stale keys to avoid unbounded growth)
_upload_windows: dict[str, deque[float]] = defaultdict(deque)
_last_prune_ts: float = 0.0


def check_upload_burst(client_key: str, *, max_per_minute: int = 20, now_ts: float | None = None) -> bool:
    global _last_prune_ts
    t = now_ts if now_ts is not None else time.monotonic()
    cutoff = t - 60.0
    if t - _last_prune_ts > 120.0 or len(_upload_windows) > 5000:
        stale = [k for k, dq in _upload_windows.items() if not dq or dq[-1] < cutoff]
        for k in stale:
            _upload_windows.pop(k, None)
        _last_prune_ts = t
    q = _upload_windows[client_key]
    while q and q[0] < cutoff:
        q.popleft()
    if len(q) >= max_per_minute:
        return False
    q.append(t)
    return True
