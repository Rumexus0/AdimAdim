"""Token cost computation and daily budget accounting."""
from __future__ import annotations

from datetime import datetime, timezone

import httpx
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


def record_spend(
    db: Session,
    *,
    cost_usd: float,
    input_tokens: int = 0,
    output_tokens: int = 0,
    now: datetime | None = None,
    settings: Settings | None = None,
) -> tuple[DailySpend, bool]:
    """Add spend to today's counter. Returns (row, newly_warned)."""
    s = settings or get_settings()
    day = utc_day(now)
    row = db.get(DailySpend, day)
    if row is None:
        row = DailySpend(day=day, usd=0.0, tokens_in=0, tokens_out=0, warned=False)
        db.add(row)
    row.usd = round(row.usd + max(0.0, cost_usd), 6)
    row.tokens_in += max(0, input_tokens)
    row.tokens_out += max(0, output_tokens)
    newly_warned = False
    if not row.warned and s.daily_budget_usd > 0 and row.usd >= s.daily_budget_usd * s.budget_warn_ratio:
        row.warned = True
        newly_warned = True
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
    db.commit()
    return row, newly_warned
