"""FastAPI shared dependencies: internal token verification, caller identity, admin check, provider."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import secrets

from fastapi import Depends, Header, HTTPException, Request

from app.config import Settings, get_settings
from app.db.models import SolutionRecord, Upload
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


def compute_share_token(solution_id: str, settings: Settings | None = None) -> str:
    s = settings or get_settings()
    return hmac.new(
        s.ip_hmac_secret.encode("utf-8"),
        f"share:{solution_id}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:24]


def verify_share_token(solution_id: str, token: str | None, settings: Settings | None = None) -> bool:
    if not token:
        return False
    expected = compute_share_token(solution_id, settings)
    return secrets.compare_digest(token.strip(), expected)


def _is_expired(saved: bool, expires_at: datetime | None) -> bool:
    if saved or expires_at is None:
        return False
    exp = expires_at if expires_at.tzinfo is not None else expires_at.replace(tzinfo=timezone.utc)
    return exp <= datetime.now(timezone.utc)


def assert_upload_access(
    up: Upload,
    caller: Caller,
    *,
    detail: str = "Bu görsele erişim yetkiniz yok.",
) -> None:
    if _is_expired(bool(up.saved), up.expires_at):
        raise HTTPException(status_code=404, detail="Yükleme bulunamadı veya süresi doldu.")
    if caller.is_admin:
        return
    if up.user_id:
        if caller.user_id != up.user_id:
            raise HTTPException(status_code=403, detail=detail)
        return
    # Guest upload: require matching daily IP-HMAC client_key
    if caller.client_key != up.client_key:
        raise HTTPException(status_code=403, detail=detail)


def assert_solution_access(
    rec: SolutionRecord,
    caller: Caller,
    *,
    share_token: str | None = None,
    settings: Settings | None = None,
    detail: str = "Bu çözüme erişim yetkiniz yok.",
) -> bool:
    """Verify solution has not expired and caller owns it (or holds a valid read-only share_token).
    Returns True when accessed strictly via read-only share token, False when owner/admin."""
    if _is_expired(bool(rec.saved), rec.expires_at):
        raise HTTPException(status_code=404, detail="Çözüm bulunamadı veya süresi doldu.")
    if caller.is_admin:
        return False
    if rec.user_id:
        if caller.user_id == rec.user_id:
            return False
    else:
        if caller.client_key == rec.client_key:
            return False
    if share_token and verify_share_token(rec.id, share_token, settings):
        return True
    raise HTTPException(status_code=403, detail=detail)
