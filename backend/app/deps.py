"""FastAPI shared dependencies: internal token verification, caller identity, admin check, provider."""
from __future__ import annotations

from dataclasses import dataclass
import secrets

from fastapi import Depends, Header, HTTPException, Request

from app.config import Settings, get_settings
from app.llm.base import LLMProvider
from app.llm.mock import get_provider
from app.pipeline.limits import compute_client_key


@dataclass(frozen=True)
class Caller:
    user_id: str | None
    user_email: str | None
    client_key: str
    is_admin: bool


def verify_internal_token(
    x_internal_token: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> None:
    if not x_internal_token or not secrets.compare_digest(x_internal_token, settings.internal_token):
        raise HTTPException(status_code=401, detail="Unauthorized internal request")


def get_caller(
    request: Request,
    x_user_id: str | None = Header(default=None),
    x_user_email: str | None = Header(default=None),
    x_client_key: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
    _auth: None = Depends(verify_internal_token),
) -> Caller:
    client_key = x_client_key or compute_client_key(
        request.client.host if request.client else "127.0.0.1",
        secret=settings.ip_hmac_secret,
    )
    admins = {e.strip().lower() for e in settings.admin_emails.split(",") if e.strip()}
    is_admin = bool(x_user_email and x_user_email.strip().lower() in admins)
    return Caller(
        user_id=x_user_id or None,
        user_email=x_user_email or None,
        client_key=client_key,
        is_admin=is_admin,
    )


def require_admin(caller: Caller = Depends(get_caller)) -> Caller:
    if not caller.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    return caller


def get_llm_provider(settings: Settings = Depends(get_settings)) -> LLMProvider:
    return get_provider(settings)
