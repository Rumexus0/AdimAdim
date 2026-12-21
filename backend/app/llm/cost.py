"""Token cost computation and daily budget accounting."""
from __future__ import annotations

from datetime import datetime, timezone

import httpx
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.models import DailySpend
from app.logging import get_logger

log = get_logger(__name__)


def utc_day(now: datetime | None = None) -> str:
    dt = now or datetime.now(timezone.utc)
    return dt.strftime("%Y-%m-%d")


def estimate_cost(model: str, input_tokens: int, output_tokens: int, settings: Settings | None = None) -> float:
    s = settings or get_settings()
    if model == "mock" or not model:
        return 0.0
    is_strong = any(k in model.lower() for k in ("pro", "helium", "hydrogen", "neon")) or model == s.gemini_model_strong
    in_price = s.price_strong_in if is_strong else s.price_light_in
    out_price = s.price_strong_out if is_strong else s.price_light_out
    return round((input_tokens * in_price + output_tokens * out_price) / 1_000_000.0, 6)


def check_budget_available(db: Session, *, now: datetime | None = None, settings: Settings | None = None) -> bool:
    s = settings or get_settings()
    row = db.get(DailySpend, utc_day(now))
    if row is None:
        return True
    return row.usd < s.daily_budget_usd


def _dialect_insert(db: Session):
    if db.get_bind().dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert as pg_insert

        return pg_insert
    from sqlalchemy.dialects.sqlite import insert as sqlite_insert

    return sqlite_insert


def record_spend(
    db: Session,
    *,
    cost_usd: float,
    input_tokens: int = 0,
    output_tokens: int = 0,
    now: datetime | None = None,
    settings: Settings | None = None,
) -> tuple[DailySpend, bool]:
    """Atomically add spend to today's counter. Returns (row, newly_warned)."""
    s = settings or get_settings()
    day = utc_day(now)
    delta_usd = round(max(0.0, cost_usd), 6)
    delta_in = max(0, input_tokens)
    delta_out = max(0, output_tokens)

    ins = (
        _dialect_insert(db)(DailySpend)
        .values(day=day, usd=0.0, tokens_in=0, tokens_out=0, warned=False)
        .on_conflict_do_nothing(index_elements=["day"])
    )
    db.execute(ins)
    db.execute(
        update(DailySpend)
        .where(DailySpend.day == day)
        .values(
            usd=DailySpend.usd + delta_usd,
            tokens_in=DailySpend.tokens_in + delta_in,
            tokens_out=DailySpend.tokens_out + delta_out,
        )
    )

    newly_warned = False
    if s.daily_budget_usd > 0:
        wres = db.execute(
            update(DailySpend)
            .where(
                DailySpend.day == day,
                DailySpend.warned.is_(False),
                DailySpend.usd >= s.daily_budget_usd * s.budget_warn_ratio - 1e-9,
            )
            .values(warned=True)
        )
        newly_warned = (wres.rowcount or 0) > 0

    db.commit()
    db.expire_all()
    row = db.get(DailySpend, day)
    assert row is not None
    row.usd = round(float(row.usd), 6)

    if newly_warned:
        log.warning(
            "Daily LLM budget warning threshold reached",
            extra={"data": {"day": day, "usd": row.usd, "limit": s.daily_budget_usd}},
        )
        if s.budget_webhook_url:
            try:
                httpx.post(
                    s.budget_webhook_url,
                    json={"event": "budget_warning", "day": day, "usd": row.usd, "limit": s.daily_budget_usd},
                    timeout=3.0,
                )
            except Exception:
                log.warning("Budget webhook delivery failed")
    return row, newly_warned
