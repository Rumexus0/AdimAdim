"""Extraction endpoint: runs text + structured visual extraction on an uploaded image."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.models import Upload
from app.db.session import get_db
from app.deps import Caller, get_caller, get_llm_provider
from app.llm.base import LLMOutputError, LLMProvider, LLMUnavailableError
from app.llm.cost import check_budget_available
from app.pipeline.extract import run_extraction
from app.schemas.extraction import ExtractRequest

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

    up = db.get(Upload, req.upload_id)
    if up is None:
        raise HTTPException(status_code=404, detail={"code": "upload_not_found", "message": "Yüklenen görsel bulunamadı veya süresi doldu."})
    if up.user_id and caller.user_id != up.user_id and not caller.is_admin:
        raise HTTPException(status_code=403, detail="Bu görsele erişim yetkiniz yok.")

    hint = x_mock_hint if (provider.name == "mock" and x_mock_hint) else ""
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
        raise HTTPException(status_code=502, detail={"code": "llm_output_invalid", "message": "Soru şu anda okunamadı. Lütfen tekrar deneyin."}) from exc
    except LLMUnavailableError as exc:
        raise HTTPException(status_code=503, detail={"code": "llm_unavailable", "message": "Yapay zekâ servisine ulaşılamadı."}) from exc

    return {
        "extraction": ext.model_dump(mode="json"),
        "image_sha256": up.sha256,
        "meta": meta,
    }
