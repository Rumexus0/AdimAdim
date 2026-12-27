"""Upload endpoint: magic-byte validation, EXIF strip, PNG re-encode, face PII check, 1h TTL."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.models import Upload
from app.db.session import get_db
from app.deps import Caller, assert_upload_access, get_caller
from app.pipeline.limits import check_upload_burst, subject_key_for
from app.pipeline.preprocess import apply_crop_rotate
from app.pipeline.upload_validation import UploadValidationError, normalize_image
from app.schemas.extraction import CropBox
from app.tools.faces import detect_faces

router = APIRouter(prefix="/v1/uploads", tags=["uploads"])
# Cap simultaneous heavy image/PDF rasterization jobs to prevent RAM exhaustion under upload floods
_vision_sem_cap: int = 0
_vision_sem: asyncio.Semaphore | None = None


def _get_vision_sem(cap: int) -> asyncio.Semaphore:
    global _vision_sem_cap, _vision_sem
    safe_cap = max(1, int(cap))
    if _vision_sem is None or _vision_sem_cap != safe_cap:
        _vision_sem_cap = safe_cap
        _vision_sem = asyncio.Semaphore(safe_cap)
    return _vision_sem


def _normalize_and_store_sync(raw: bytes, settings: Settings, pdf_page: int = 1):
    norm = normalize_image(
        raw,
        max_bytes=settings.max_upload_bytes,
        max_pixels=settings.max_pixels,
        pdf_page=pdf_page,
    )
    upload_id = str(uuid.uuid4())
    uploads_dir = settings.data_dir / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    file_path = uploads_dir / f"{upload_id}.png"
    file_path.write_bytes(norm.png_bytes)
    faces = detect_faces(norm.png_bytes)
    return upload_id, file_path, norm, faces


@router.post("")
async def create_upload(
    file: UploadFile = File(...),
    page: int = Form(default=1, ge=1, le=50),
    caller: Caller = Depends(get_caller),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    burst_key = subject_key_for(user_id=caller.user_id, client_key=caller.client_key)
    if not check_upload_burst(burst_key):
        raise HTTPException(
            status_code=429,
            detail="Çok fazla yükleme isteği. Lütfen bir dakika bekleyin.",
            headers={"Retry-After": "60"},
        )

    # Read up to max_upload_bytes + 1 so oversized payloads are rejected early
    raw = await file.read(settings.max_upload_bytes + 1)
    sem = _get_vision_sem(settings.max_concurrent_vision)
    try:
        await asyncio.wait_for(sem.acquire(), timeout=12.0)
    except asyncio.TimeoutError as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "server_busy", "message": "Görsel işleme kuyruğu yoğun. Lütfen birkaç saniye sonra tekrar deneyin."},
            headers={"Retry-After": "5"},
        ) from exc
    try:
        upload_id, file_path, norm, faces = await asyncio.to_thread(_normalize_and_store_sync, raw, settings, page)
    except UploadValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message}) from exc
    finally:
        sem.release()
    now = datetime.now(timezone.utc)
    rec = Upload(
        id=upload_id,
        user_id=caller.user_id,
        client_key=caller.client_key,
        sha256=norm.sha256,
        width=norm.width,
        height=norm.height,
        file_path=str(file_path),
        image_bytes=norm.png_bytes,
        saved=False,
        faces_detected=len(faces),
        created_at=now,
        expires_at=now + timedelta(seconds=settings.upload_ttl_seconds),
    )
    db.add(rec)
    db.commit()

    return {
        "upload_id": upload_id,
        "preview_url": f"/api/uploads/{upload_id}/preview",
        "width": norm.width,
        "height": norm.height,
        "sha256": norm.sha256,
        "original_kind": norm.original_kind,
        "page_count": norm.page_count,
        "current_page": norm.current_page,
        "faces_detected": len(faces),
        "face_boxes": faces,
    }


def read_upload_bytes(rec: Upload, *, data_dir: Path | None = None) -> bytes | None:
    """Read normalized PNG bytes from local disk cache, falling back to DB `image_bytes` if container restarted."""
    p = Path(rec.file_path)
    within_root = True
    if data_dir is not None:
        try:
            within_root = data_dir.resolve() in p.resolve().parents
        except OSError:
            within_root = False
        if not within_root:
            return None
    if p.is_file():
        return p.read_bytes()
    if rec.image_bytes:
        raw = bytes(rec.image_bytes)
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(raw)
        except OSError:
            pass
        return raw
    return None


@router.get("/{upload_id}/preview", response_model=None)
def get_preview(
    upload_id: str,
    crop: str | None = None,
    rotation: int = 0,
    caller: Caller = Depends(get_caller),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FileResponse | Response:
    rec = db.get(Upload, upload_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="Yükleme bulunamadı veya süresi doldu.")
    assert_upload_access(rec, caller)

    crop_box: CropBox | None = None
    if crop:
        try:
            cx, cy, cw, ch = [int(v) for v in crop.split(",")]
            if cx >= 0 and cy >= 0 and cw > 0 and ch > 0:
                crop_box = CropBox(x=cx, y=cy, width=cw, height=ch)
        except Exception:
            crop_box = None
    rot = rotation if rotation in (0, 90, 180, 270) else 0
    sec_headers = {
        "Cache-Control": "private, max-age=300",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'",
    }

    if crop_box is None and rot == 0:
        p = Path(rec.file_path)
        try:
            within_root = settings.data_dir.resolve() in p.resolve().parents
        except OSError:
            within_root = False
        if within_root and p.is_file():
            return FileResponse(p, media_type="image/png", headers=sec_headers)
    raw = read_upload_bytes(rec, data_dir=settings.data_dir)
    if raw is None:
        raise HTTPException(status_code=404, detail="Görsel dosyası silinmiş.")
    if crop_box is not None or rot != 0:
        raw = apply_crop_rotate(raw, crop_box, rot)  # type: ignore[arg-type]
    return Response(content=raw, media_type="image/png", headers=sec_headers)
