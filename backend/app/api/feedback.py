"""Feedback endpoint (thumbs up/down + optional issue report)."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Feedback, SolutionRecord
from app.db.session import get_db
from app.deps import Caller, assert_solution_access, get_caller

router = APIRouter(prefix="/v1/solutions", tags=["feedback"])


class FeedbackRequest(BaseModel):
    rating: Literal["up", "down"]
    category: Literal["wrong_answer", "wrong_ocr", "unclear_steps", "visual_error", "other"] | None = None
    comment: str | None = Field(default=None, max_length=1000)


@router.post("/{solution_id}/feedback")
def submit_feedback(
    solution_id: str,
    req: FeedbackRequest,
    caller: Caller = Depends(get_caller),
    db: Session = Depends(get_db),
) -> dict:
    rec = db.get(SolutionRecord, solution_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="Çözüm bulunamadı.")
    assert_solution_access(rec, caller)

    # Upsert feedback per (solution_id, user_id) to prevent feedback spam
    stmt = select(Feedback).where(Feedback.solution_id == solution_id)
    if caller.user_id:
        stmt = stmt.where(Feedback.user_id == caller.user_id)
    else:
        stmt = stmt.where(Feedback.user_id.is_(None))
    existing = db.execute(stmt.limit(1)).scalar_one_or_none()
    if existing is not None:
        existing.rating = req.rating
        existing.category = req.category
        existing.comment = req.comment
        db.commit()
        return {"ok": True, "id": existing.id, "updated": True}

    fb = Feedback(
        solution_id=solution_id,
        user_id=caller.user_id,
        rating=req.rating,
        category=req.category,
        comment=req.comment,
    )
    db.add(fb)
    db.commit()
    return {"ok": True, "id": fb.id}
