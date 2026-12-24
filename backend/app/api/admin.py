"""Simple admin dashboard API: stats, costs, budget status, feedbacks, and unverified/unreadable review queue.
Never exposes uploaded images or PII."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.models import DailySpend, Feedback, RequestLog, SolutionRecord
from app.db.session import get_db
from app.deps import Caller, require_admin
from app.llm.cost import utc_day
from app.logging import redact

router = APIRouter(prefix="/v1/admin", tags=["admin"])


@router.get("/overview")
def admin_overview(
    _admin: Caller = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    total_solutions = db.execute(select(func.count()).select_from(SolutionRecord)).scalar() or 0
    distinct_users = (
        db.execute(select(func.count(func.distinct(SolutionRecord.user_id))).where(SolutionRecord.user_id.is_not(None))).scalar()
        or 0
    )
    failed_requests = db.execute(select(func.count()).select_from(RequestLog).where(RequestLog.ok.is_(False))).scalar() or 0
    latencies = [
        int(x)
        for x in db.execute(
            select(RequestLog.latency_ms)
            .where(RequestLog.endpoint == "/v1/solve", RequestLog.ok.is_(True))
            .order_by(RequestLog.id.desc())
            .limit(1000)
        ).scalars().all()
    ]
    avg_latency = round(sum(latencies) / len(latencies), 1) if latencies else 0.0
    latencies.sort()
    p95_latency = latencies[int(0.95 * (len(latencies) - 1))] if latencies else 0

    today = db.get(DailySpend, utc_day())
    today_usd = today.usd if today else 0.0
    total_usd = float(db.execute(select(func.coalesce(func.sum(DailySpend.usd), 0.0))).scalar() or 0.0)

    fb_up = db.execute(select(func.count()).select_from(Feedback).where(Feedback.rating == "up")).scalar() or 0
    fb_down = db.execute(select(func.count()).select_from(Feedback).where(Feedback.rating == "down")).scalar() or 0
    recent_fb = (
        db.execute(select(Feedback).order_by(Feedback.id.desc()).limit(25)).scalars().all()
    )

    review_rows = (
        db.execute(
            select(SolutionRecord)
            .where(
                or_(
                    SolutionRecord.verification_status.in_(["unverified", "failed"]),
                    SolutionRecord.has_unreadable.is_(True),
                )
            )
            .order_by(SolutionRecord.created_at.desc())
            .limit(50)
        )
        .scalars()
        .all()
    )

    return {
        "counts": {
            "active_users_with_solutions": distinct_users,
            "total_solutions": total_solutions,
            "failed_requests": failed_requests,
            "feedback_up": fb_up,
            "feedback_down": fb_down,
        },
        "latency": {"avg_ms": avg_latency, "p95_ms": p95_latency},
        "budget": {
            "today_usd": round(today_usd, 6),
            "daily_limit_usd": settings.daily_budget_usd,
            "warn_threshold_usd": round(settings.daily_budget_usd * settings.budget_warn_ratio, 4),
            "warning_active": today_usd >= settings.daily_budget_usd * settings.budget_warn_ratio,
            "exceeded": today_usd >= settings.daily_budget_usd,
            "total_usd": round(total_usd, 6),
        },
        "recent_feedback": [
            {
                "id": f.id,
                "solution_id": f.solution_id,
                "rating": f.rating,
                "category": f.category,
                "comment": redact(f.comment) if f.comment else None,
                "created_at": f.created_at.isoformat(),
            }
            for f in recent_fb
        ],
        "review_queue": [
            {
                "id": r.id,
                "subject": r.subject,
                "topic": r.topic,
                "verification_status": r.verification_status,
                "has_unreadable": r.has_unreadable,
                "question_text": redact((r.question_json.get("plain_text") or "")[:240]),
                "verification_detail": redact((r.solution_json.get("verification") or {}).get("detail", "")),
                "created_at": r.created_at.isoformat(),
            }
            for r in review_rows
        ],
    }
