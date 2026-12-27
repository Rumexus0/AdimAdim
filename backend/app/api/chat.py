"""Follow-up chat endpoint (SSE) preserving solution context and STEM scope."""
from __future__ import annotations

from collections.abc import AsyncIterator
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.models import ChatMessage, SolutionRecord
from app.db.session import get_db
from app.deps import Caller, assert_solution_access, get_caller, get_llm_provider
from app.llm.base import LLMProvider, Part, Usage
from app.llm.cost import check_budget_available, record_spend
from app.llm.prompts import load_prompt
from app.llm.router import pick_model
from app.pipeline.limits import check_daily_action, refund_quota
from app.pipeline.safety import detect_injection, get_refusal_message, is_harmful_chemistry_text
from app.pipeline.solve import load_upload_image_part
from app.schemas.events import ERRORS, sse
from app.schemas.extraction import CropBox

router = APIRouter(prefix="/v1/solutions", tags=["chat"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    lang: str = "tr"


@router.post("/{solution_id}/chat")
async def follow_up_chat(
    solution_id: str,
    req: ChatRequest,
    caller: Caller = Depends(get_caller),
    db: Session = Depends(get_db),
    provider: LLMProvider = Depends(get_llm_provider),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    rec = db.get(SolutionRecord, solution_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="Çözüm bulunamadı veya süresi doldu.")
    assert_solution_access(rec, caller)

    async def gen() -> AsyncIterator[str]:
        if is_harmful_chemistry_text(req.message):
            yield sse("token", {"text": get_refusal_message("unsafe", req.lang)})
            yield sse("done", {})
            return
        if not check_budget_available(db, settings=settings):
            yield sse("error", ERRORS["budget_exceeded"])
            return
        chat_limit = settings.user_chat_daily_limit if caller.user_id else settings.guest_chat_daily_limit
        lim = check_daily_action(
            db,
            action="chat",
            user_id=caller.user_id,
            client_key=caller.client_key,
            limit=chat_limit,
        )
        if not lim.allowed:
            yield sse("error", ERRORS["rate_limited"])
            return

        history_rows = (
            db.execute(
                select(ChatMessage)
                .where(ChatMessage.solution_id == solution_id)
                .order_by(ChatMessage.id.desc())
                .limit(10)
            )
            .scalars()
            .all()
        )
        history_rows.reverse()

        prompt = load_prompt("chat", prompts_dir=settings.prompts_dir)
        ctx_json = json.dumps(
            {"question": rec.question_json, "solution": rec.solution_json},
            ensure_ascii=False,
        )
        lang_dir = (
            "English (reply strictly in clear English)."
            if req.lang == "en"
            else "TÜRKÇE / Turkish (Tüm yanıtı yalnızca doğal ve doğru Türkçe ile yaz.)"
        )
        system = prompt.text.replace("{lang}", lang_dir).replace("{context_json}", ctx_json)

        parts: list[Part] = []
        if rec.upload_id:
            crop_raw = rec.question_json.get("_crop") if isinstance(rec.question_json, dict) else None
            rot_raw = rec.question_json.get("_rotation", 0) if isinstance(rec.question_json, dict) else 0
            crop_obj = CropBox.model_validate(crop_raw) if isinstance(crop_raw, dict) else None
            img_part = load_upload_image_part(
                db,
                upload_id=rec.upload_id,
                user_id=caller.user_id,
                client_key=caller.client_key,
                s=settings,
                crop=crop_obj,
                rotation=int(rot_raw) if isinstance(rot_raw, int) else 0,
            )
            if img_part is not None:
                parts.append(Part(kind="text", text="Reference question image:"))
                parts.append(img_part)
        for m in history_rows:
            parts.append(Part(kind="text", text=f"{m.role.upper()}: {m.content}"))
        msg_text = req.message
        if detect_injection(msg_text):
            msg_text = f"[Untrusted student follow-up]: {msg_text}"
        parts.append(Part(kind="text", text=f"USER: {msg_text}"))

        db.add(ChatMessage(solution_id=solution_id, role="user", content=req.message))
        db.commit()

        usage = Usage()
        model = pick_model("chat", settings=settings)
        reply_chunks: list[str] = []
        try:
            async for tok in provider.stream_text(model=model, system=system, parts=parts, usage_out=usage):
                reply_chunks.append(tok)
                yield sse("token", {"text": tok})
        except Exception:
            refund_quota(db, subject_key=lim.subject_key)
            yield sse("error", ERRORS["llm_unavailable"])
            return

        full_reply = "".join(reply_chunks).strip()
        db.add(ChatMessage(solution_id=solution_id, role="assistant", content=full_reply))
        if usage.cost_usd > 0 or usage.input_tokens > 0:
            record_spend(db, cost_usd=usage.cost_usd, input_tokens=usage.input_tokens, output_tokens=usage.output_tokens, settings=settings)
        db.commit()
        yield sse("done", {"reply": full_reply})

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
