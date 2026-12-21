"""Upload endpoint: magic-byte validation, EXIF strip, PNG re-encode, face PII check, 1h TTL."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.models import Upload
from app.db.session import get_db
from app.deps import Caller, get_caller
from app.pipeline.limits import check_upload_burst
from app.pipeline.upload_validation import UploadValidationError, normalize_image
from app.tools.faces import detect_faces

router = APIRouter(prefix="/v1/uploads", tags=["uploads"])


@router.post("")
async def create_upload(
    file: UploadFile = File(...),
    caller: Caller = Depends(get_caller),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    if not check_upload_burst(caller.client_key):
        raise HTTPException(status_code=429, detail="Çok fazla yükleme isteği. Lütfen bir dakika bekleyin.")

    # Read up to max_upload_bytes + 1 so oversized payloads are rejected early
    raw = await file.read(settings.max_upload_bytes + 1)
    try:
        norm = normalize_image(
            raw,
            max_bytes=settings.max_upload_bytes,
            max_pixels=settings.max_pixels,
        )
    except UploadValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": exc.message}) from exc

    upload_id = str(uuid.uuid4())
    uploads_dir = settings.data_dir / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    file_path = uploads_dir / f"{upload_id}.png"
    file_path.write_bytes(norm.png_bytes)

    faces = detect_faces(norm.png_bytes)
    now = datetime.now(timezone.utc)
    rec = Upload(
        id=upload_id,
        user_id=caller.user_id,
        client_key=caller.client_key,
        sha256=norm.sha256,
        width=norm.width,
        height=norm.height,
        file_path=str(file_path),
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
        "faces_detected": len(faces),
        "face_boxes": faces,
    }


@router.get("/{upload_id}/preview")
def get_preview(
    upload_id: str,
    caller: Caller = Depends(get_caller),
    db: Session = Depends(get_db),
) -> FileResponse:
    rec = db.get(Upload, upload_id)
    if rec is None:
        raise HTTPException(status_code=404, detail="Yükleme bulunamadı veya süresi doldu.")
    if rec.user_id and caller.user_id != rec.user_id and not caller.is_admin:
        raise HTTPException(status_code=403, detail="Bu görsele erişim yetkiniz yok.")
    p = Path(rec.file_path)
    if not p.exists():
        raise HTTPException(status_code=404, detail="Görsel dosyası silinmiş.")
    return FileResponse(p, media_type="image/png", headers={"Cache-Control": "private, max-age=300"})
