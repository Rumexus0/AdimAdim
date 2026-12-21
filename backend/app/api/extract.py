"""Extraction endpoint: runs text + structured visual extraction on an uploaded image."""
from __future__ import annotations

import time

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.models import RequestLog, Upload
from app.db.session import get_db
from app.deps import Caller, get_caller, get_llm_provider
from app.llm.base import LLMOutputError, LLMProvider, LLMUnavailableError
from app.llm.cost import check_budget_available
from app.logging import get_logger
from app.pipeline.extract import run_extraction
from app.pipeline.limits import check_daily_action, refund_quota
from app.schemas.extraction import ExtractRequest

log = get_logger(__name__)
router = APIRouter(prefix="/v1/extract", tags=["extract"])


@router.post("")
async def extract_question(
    req: ExtractRequest,
    x_mock_hint: str | None = Header(default=None),
    caller: Caller = Depends(get_caller),
    db: Session = Depends(get_db),
    provider: LLMProvider = Depends(get_llm_provider),
    settings: Settings = Depends(get_settings),
) -> dict:
    if not check_budget_available(db, settings=settings):
        raise HTTPException(status_code=503, detail={"code": "budget_exceeded", "message": "Günlük sistem kapasitesi doldu."})

    ext_limit = settings.user_extract_daily_limit if caller.user_id else settings.guest_extract_daily_limit
    lim = check_daily_action(
        db,
        action="extract",
        user_id=caller.user_id,
        client_key=caller.client_key,
        limit=ext_limit,
    )
    if not lim.allowed:
        raise HTTPException(
            status_code=429,
            detail={"code": "rate_limited", "message": "Günlük soru okuma limitiniz doldu. Giriş yaparak veya yarın tekrar deneyin."},
        )

    up = db.get(Upload, req.upload_id)
    if up is None:
        refund_quota(db, subject_key=lim.subject_key)
        raise HTTPException(status_code=404, detail={"code": "upload_not_found", "message": "Yüklenen görsel bulunamadı veya süresi doldu."})
    if up.user_id and caller.user_id != up.user_id and not caller.is_admin:
        refund_quota(db, subject_key=lim.subject_key)
        raise HTTPException(status_code=403, detail="Bu görsele erişim yetkiniz yok.")

    hint = x_mock_hint if (provider.name == "mock" and x_mock_hint) else ""
    t0 = time.perf_counter()
    try:
        ext, meta = await run_extraction(
            db=db,
            provider=provider,
            upload=up,
            crop=req.crop,
            rotation=req.rotation,
            lang=req.lang,
            mock_hint=hint,
            settings=settings,
        )
    except LLMOutputError as exc:
        refund_quota(db, subject_key=lim.subject_key)
        lat = int((time.perf_counter() - t0) * 1000)
        log.warning("Extraction invalid LLM output", extra={"data": {"error": str(exc)[:240], "latency_ms": lat}})
        db.add(RequestLog(endpoint="/v1/extract", status_code=502, ok=False, error_code="llm_output_invalid", latency_ms=lat))
        db.commit()
        raise HTTPException(status_code=502, detail={"code": "llm_output_invalid", "message": "Soru şu anda okunamadı. Lütfen tekrar deneyin."}) from exc
    except LLMUnavailableError as exc:
        refund_quota(db, subject_key=lim.subject_key)
        lat = int((time.perf_counter() - t0) * 1000)
        log.warning("Extraction LLM unavailable", extra={"data": {"error": str(exc)[:240], "latency_ms": lat}})
        db.add(RequestLog(endpoint="/v1/extract", status_code=503, ok=False, error_code="llm_unavailable", latency_ms=lat))
        db.commit()
        raise HTTPException(status_code=503, detail={"code": "llm_unavailable", "message": "Yapay zekâ servisi şu an yoğun. Lütfen birkaç saniye sonra tekrar deneyin."}) from exc
    except Exception as exc:
        refund_quota(db, subject_key=lim.subject_key)
        lat = int((time.perf_counter() - t0) * 1000)
        log.exception("Unexpected error in extract_question")
        db.add(RequestLog(endpoint="/v1/extract", status_code=500, ok=False, error_code="internal", latency_ms=lat))
        db.commit()
        raise HTTPException(status_code=500, detail={"code": "internal", "message": "Okuma sırasında beklenmeyen bir sunucu hatası oluştu. Lütfen tekrar deneyin."}) from exc

    return {
        "extraction": ext.model_dump(mode="json"),
        "image_sha256": up.sha256,
        "meta": meta,
    }
