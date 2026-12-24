"""History, single-solution retrieval, consent recording, and GDPR/KVKK account deletion."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import shutil

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.models import ChatMessage, ConsentRecord, Feedback, SolutionRecord, Upload
from app.db.session import get_db
from app.deps import Caller, assert_solution_access, compute_share_token, get_caller
from app.pipeline.limits import subject_key_for

router = APIRouter(prefix="/v1", tags=["history"])


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


@router.get("/history")
def list_history(
    saved_only: bool = Query(default=False),
    caller: Caller = Depends(get_caller),
    db: Session = Depends(get_db),
) -> dict:
    if not caller.user_id:
        return {"items": [], "summary": {"total": 0, "saved": 0, "verified": 0, "followups": 0}}
    now = datetime.now(timezone.utc)
    stmt = select(SolutionRecord).where(SolutionRecord.user_id == caller.user_id)
    if saved_only:
        stmt = stmt.where(SolutionRecord.saved.is_(True))
    rows = db.execute(stmt.order_by(SolutionRecord.created_at.desc()).limit(100)).scalars().all()
    active_rows = [
        r for r in rows
        if r.expires_at is None or (_as_utc(r.expires_at) > now)
    ]

    ids = [r.id for r in active_rows]
    msg_counts: dict[str, int] = {}
    if ids:
        counts = db.execute(
            select(ChatMessage.solution_id, func.count(ChatMessage.id))
            .where(ChatMessage.solution_id.in_(ids), ChatMessage.role == "user")
            .group_by(ChatMessage.solution_id)
        ).all()
        msg_counts = {sid: int(cnt) for sid, cnt in counts}

    items = [
        {
            "id": r.id,
            "subject": r.subject,
            "topic": r.topic,
            "difficulty": r.difficulty,
            "mode": r.mode,
            "saved": bool(r.saved),
            "verification_status": r.verification_status,
            "latex": r.question_json.get("latex", ""),
            "final_latex": r.solution_json.get("final_answer", {}).get("latex", ""),
            "choice": r.solution_json.get("final_answer", {}).get("choice"),
            "followup_count": msg_counts.get(r.id, 0),
            "expires_at": r.expires_at.isoformat() if r.expires_at else None,
            "created_at": r.created_at.isoformat(),
        }
        for r in active_rows
    ]
    return {
        "items": items,
        "summary": {
            "total": len(items),
            "saved": sum(1 for it in items if it["saved"]),
            "verified": sum(1 for it in items if it["verification_status"] == "verified"),
            "followups": sum(it["followup_count"] for it in items),
        },
    }


class SaveToggleInput(BaseModel):
    saved: bool = True


@router.patch("/solutions/{solution_id}/save")
def toggle_solution_saved(
    solution_id: str,
    body: SaveToggleInput,
    caller: Caller = Depends(get_caller),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    if not caller.user_id:
        raise HTTPException(status_code=401, detail="Giriş yapmanız gerekiyor.")
    rec = db.get(SolutionRecord, solution_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="Çözüm bulunamadı veya süresi doldu.")
    if rec.user_id != caller.user_id and not caller.is_admin:
        raise HTTPException(status_code=403, detail="Bu çözüme erişim yetkiniz yok.")
    now = datetime.now(timezone.utc)
    rec.saved = bool(body.saved)
    if rec.saved:
        rec.expires_at = now + timedelta(seconds=settings.saved_ttl_seconds)
    else:
        rec.expires_at = now + timedelta(seconds=settings.upload_ttl_seconds)

    if rec.upload_id:
        up = db.get(Upload, rec.upload_id)
        if up is not None and (up.user_id is None or up.user_id == rec.user_id):
            if rec.saved:
                saved_dir = settings.data_dir / "saved_uploads"
                saved_dir.mkdir(parents=True, exist_ok=True)
                src = Path(up.file_path)
                dst = saved_dir / f"{up.id}.png"
                if src.is_file() and src != dst:
                    try:
                        shutil.move(str(src), str(dst))
                    except OSError:
                        pass
                up.file_path = str(dst)
                up.saved = True
                up.user_id = rec.user_id
                cur_exp = _as_utc(up.expires_at)
                if cur_exp is None or cur_exp < rec.expires_at:
                    up.expires_at = rec.expires_at
            else:
                other_saved = db.execute(
                    select(func.count(SolutionRecord.id)).where(
                        SolutionRecord.upload_id == up.id,
                        SolutionRecord.id != rec.id,
                        SolutionRecord.saved.is_(True),
                    )
                ).scalar_one()
                if not other_saved:
                    up.saved = False
                    up.expires_at = rec.expires_at

    db.commit()
    return {"ok": True, "id": rec.id, "saved": rec.saved, "expires_at": rec.expires_at.isoformat() if rec.expires_at else None}


@router.delete("/solutions/{solution_id}")
def delete_single_solution(
    solution_id: str,
    caller: Caller = Depends(get_caller),
    db: Session = Depends(get_db),
) -> dict:
    if not caller.user_id:
        raise HTTPException(status_code=401, detail="Giriş yapmanız gerekiyor.")
    rec = db.get(SolutionRecord, solution_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="Çözüm bulunamadı veya süresi doldu.")
    if rec.user_id != caller.user_id and not caller.is_admin:
        raise HTTPException(status_code=403, detail="Bu çözüme erişim yetkiniz yok.")
    linked_upload_id = rec.upload_id
    owner_id = rec.user_id
    db.execute(delete(Feedback).where(Feedback.solution_id == solution_id))
    db.delete(rec)
    db.flush()

    if linked_upload_id:
        still_used = db.execute(
            select(func.count(SolutionRecord.id)).where(SolutionRecord.upload_id == linked_upload_id)
        ).scalar_one()
        if not still_used:
            up = db.get(Upload, linked_upload_id)
            if up is not None and (up.user_id is None or up.user_id == owner_id):
                p = Path(up.file_path)
                if p.exists():
                    try:
                        p.unlink()
                    except OSError:
                        pass
                db.delete(up)

    db.commit()
    return {"ok": True, "id": solution_id}


@router.get("/solutions/{solution_id}")
def get_solution(
    solution_id: str,
    share: str | None = Query(default=None),
    caller: Caller = Depends(get_caller),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    rec = db.get(SolutionRecord, solution_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="Çözüm bulunamadı veya süresi doldu.")
    is_shared = assert_solution_access(rec, caller, share_token=share, settings=settings)
    msgs = (
        []
        if is_shared
        else db.execute(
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
        "read_only": is_shared,
        "share_token": compute_share_token(rec.id, settings),
        "question": rec.question_json,
        "solution": rec.solution_json,
        "messages": [{"role": m.role, "content": m.content, "created_at": m.created_at.isoformat()} for m in msgs],
        "created_at": rec.created_at.isoformat(),
    }


class ConsentInput(BaseModel):
    policy_version: str = "2.0"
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


@router.get("/privacy/export")
def export_user_data(
    caller: Caller = Depends(get_caller),
    db: Session = Depends(get_db),
) -> dict:
    """KVKK Art. 11 / GDPR Art. 15 & 20 right of access and data portability."""
    if not caller.user_id:
        raise HTTPException(status_code=401, detail="Giriş yapmanız gerekiyor.")

    sols = (
        db.execute(
            select(SolutionRecord)
            .where(SolutionRecord.user_id == caller.user_id)
            .order_by(SolutionRecord.created_at.desc())
        )
        .scalars()
        .all()
    )
    fbs = (
        db.execute(select(Feedback).where(Feedback.user_id == caller.user_id).order_by(Feedback.id.desc()))
        .scalars()
        .all()
    )
    cons = (
        db.execute(
            select(ConsentRecord)
            .where(ConsentRecord.subject_key == f"u:{caller.user_id}")
            .order_by(ConsentRecord.id.desc())
        )
        .scalars()
        .all()
    )
    return {
        "policy_version": "2.0",
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "solutions": [
            {
                "id": s.id,
                "subject": s.subject,
                "topic": s.topic,
                "difficulty": s.difficulty,
                "mode": s.mode,
                "saved": s.saved,
                "verification_status": s.verification_status,
                "question": s.question_json,
                "solution": s.solution_json,
                "created_at": s.created_at.isoformat(),
            }
            for s in sols
        ],
        "feedback": [
            {
                "id": f.id,
                "solution_id": f.solution_id,
                "rating": f.rating,
                "category": f.category,
                "comment": f.comment,
                "created_at": f.created_at.isoformat(),
            }
            for f in fbs
        ],
        "consents": [
            {
                "policy_version": c.policy_version,
                "save_history_opt_in": c.save_history_opt_in,
                "created_at": c.created_at.isoformat(),
            }
            for c in cons
        ],
    }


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
    sol_ids = [s.id for s in sols]
    for s in sols:
        db.delete(s)
        deleted["solutions"] += 1

    fb_cond = (
        or_(Feedback.user_id == caller.user_id, Feedback.solution_id.in_(sol_ids))
        if sol_ids
        else (Feedback.user_id == caller.user_id)
    )
    fbs = db.execute(select(Feedback).where(fb_cond)).scalars().all()
    for f in fbs:
        db.delete(f)
        deleted["feedback"] += 1

    cons = db.execute(select(ConsentRecord).where(ConsentRecord.subject_key == f"u:{caller.user_id}")).scalars().all()
    for c in cons:
        db.delete(c)
        deleted["consents"] += 1

    db.commit()
    return {"ok": True, "deleted": deleted}
