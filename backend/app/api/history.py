"""History, single-solution retrieval, consent recording, and GDPR/KVKK account deletion."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ChatMessage, ConsentRecord, Feedback, SolutionRecord, Upload
from app.db.session import get_db
from app.deps import Caller, get_caller
from app.pipeline.limits import subject_key_for

router = APIRouter(prefix="/v1", tags=["history"])


@router.get("/history")
def list_history(
    caller: Caller = Depends(get_caller),
    db: Session = Depends(get_db),
) -> dict:
    if not caller.user_id:
        return {"items": []}
    rows = (
        db.execute(
            select(SolutionRecord)
            .where(SolutionRecord.user_id == caller.user_id, SolutionRecord.saved.is_(True))
            .order_by(SolutionRecord.created_at.desc())
            .limit(100)
        )
        .scalars()
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "subject": r.subject,
                "topic": r.topic,
                "difficulty": r.difficulty,
                "mode": r.mode,
                "verification_status": r.verification_status,
                "latex": r.question_json.get("latex", ""),
                "final_latex": r.solution_json.get("final_answer", {}).get("latex", ""),
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.get("/solutions/{solution_id}")
def get_solution(
    solution_id: str,
    caller: Caller = Depends(get_caller),
    db: Session = Depends(get_db),
) -> dict:
    rec = db.get(SolutionRecord, solution_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="Çözüm bulunamadı veya süresi doldu.")
    if rec.user_id and caller.user_id != rec.user_id and not caller.is_admin:
        raise HTTPException(status_code=403, detail="Bu çözüme erişim yetkiniz yok.")
    msgs = (
        db.execute(
            select(ChatMessage)
            .where(ChatMessage.solution_id == solution_id)
            .order_by(ChatMessage.id.asc())
        )
        .scalars()
        .all()
    )
    return {
        "id": rec.id,
        "subject": rec.subject,
        "topic": rec.topic,
        "difficulty": rec.difficulty,
        "mode": rec.mode,
        "lang": rec.lang,
        "saved": rec.saved,
        "question": rec.question_json,
        "solution": rec.solution_json,
        "messages": [{"role": m.role, "content": m.content, "created_at": m.created_at.isoformat()} for m in msgs],
        "created_at": rec.created_at.isoformat(),
    }


class ConsentInput(BaseModel):
    policy_version: str = "1.0"
    save_history_opt_in: bool = False


@router.post("/privacy/consent")
def record_consent(
    body: ConsentInput,
    caller: Caller = Depends(get_caller),
    db: Session = Depends(get_db),
) -> dict:
    skey = subject_key_for(user_id=caller.user_id, client_key=caller.client_key)
    rec = ConsentRecord(
        subject_key=skey,
        policy_version=body.policy_version,
        save_history_opt_in=body.save_history_opt_in,
    )
    db.add(rec)
    db.commit()
    return {"ok": True, "id": rec.id}


@router.delete("/privacy/account")
def delete_user_data(
    caller: Caller = Depends(get_caller),
    db: Session = Depends(get_db),
) -> dict:
    """KVKK/GDPR right to erasure: delete all uploads (disk+DB), saved solutions, chats, feedback, consents."""
    if not caller.user_id:
        raise HTTPException(status_code=401, detail="Giriş yapmanız gerekiyor.")

    deleted = {"uploads": 0, "solutions": 0, "feedback": 0, "consents": 0}
    uploads = db.execute(select(Upload).where(Upload.user_id == caller.user_id)).scalars().all()
    for u in uploads:
        p = Path(u.file_path)
        if p.exists():
            try:
                p.unlink()
            except OSError:
                pass
        db.delete(u)
        deleted["uploads"] += 1

    sols = db.execute(select(SolutionRecord).where(SolutionRecord.user_id == caller.user_id)).scalars().all()
    for s in sols:
        db.delete(s)
        deleted["solutions"] += 1

    fbs = db.execute(select(Feedback).where(Feedback.user_id == caller.user_id)).scalars().all()
    for f in fbs:
        db.delete(f)
        deleted["feedback"] += 1

    cons = db.execute(select(ConsentRecord).where(ConsentRecord.subject_key == f"u:{caller.user_id}")).scalars().all()
    for c in cons:
        db.delete(c)
        deleted["consents"] += 1

    db.commit()
    return {"ok": True, "deleted": deleted}
