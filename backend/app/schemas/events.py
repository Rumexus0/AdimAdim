"""SSE event helpers. Order: meta -> assumptions -> step* -> verification -> final -> done | error."""
from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel


def sse(event: str, data: Any) -> str:
    if isinstance(data, BaseModel):
        payload = data.model_dump(mode="json")
    else:
        payload = data
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


class ErrorEvent(BaseModel):
    code: str
    message_tr: str
    message_en: str
    retryable: bool = True


ERRORS: dict[str, ErrorEvent] = {
    "llm_output_invalid": ErrorEvent(code="llm_output_invalid",
        message_tr="Soru şu anda işlenemedi. Lütfen birkaç saniye sonra tekrar deneyin.",
        message_en="The question could not be processed right now. Please try again in a few seconds."),
    "llm_unavailable": ErrorEvent(code="llm_unavailable",
        message_tr="Yapay zekâ servisine ulaşılamadı. Lütfen tekrar deneyin.",
        message_en="The AI service is unreachable. Please try again."),
    "rate_limited": ErrorEvent(code="rate_limited", retryable=False,
        message_tr="Günlük ücretsiz çözüm hakkınız doldu. Giriş yaparak daha fazla soru çözebilirsiniz.",
        message_en="You have reached today's free solve limit. Sign in to solve more."),
    "budget_exceeded": ErrorEvent(code="budget_exceeded", retryable=False,
        message_tr="Günlük sistem kapasitesi doldu. Lütfen yarın tekrar deneyin.",
        message_en="Today's system capacity is exhausted. Please try again tomorrow."),
    "out_of_scope": ErrorEvent(code="out_of_scope", retryable=False,
        message_tr="Bu soru matematik, fizik veya kimya kapsamında değil.",
        message_en="This question is not about math, physics or chemistry."),
    "unsafe": ErrorEvent(code="unsafe", retryable=False,
        message_tr="Bu talep güvenlik nedeniyle yanıtlanamaz.",
        message_en="This request cannot be answered for safety reasons."),
    "needs_confirmation": ErrorEvent(code="needs_confirmation", retryable=False,
        message_tr="Önce 'Ne gördüğümün özeti' adımını onaylamanız gerekiyor.",
        message_en="Please confirm the 'what I saw' summary first."),
    "internal": ErrorEvent(code="internal",
        message_tr="Beklenmeyen bir hata oluştu. Lütfen tekrar deneyin.",
        message_en="An unexpected error occurred. Please try again."),
}
