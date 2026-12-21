"""Magic-byte sniffing, size/pixel limits, EXIF stripping and safe PNG re-encoding."""
from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from typing import Literal

from PIL import Image, ImageOps
import pillow_heif

pillow_heif.register_heif_opener()

ImageKind = Literal["jpeg", "png", "webp", "heic"]
_HEIC_BRANDS = {b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1"}


class UploadValidationError(ValueError):
    def __init__(self, code: str, message: str, status_code: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(frozen=True)
class NormalizedImage:
    png_bytes: bytes
    width: int
    height: int
    sha256: str
    original_kind: ImageKind
    original_width: int
    original_height: int


def sniff_type(head: bytes) -> ImageKind | None:
    """Detect real image format solely from magic bytes (never trust filename or MIME)."""
    if len(head) >= 3 and head[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if len(head) >= 8 and head[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if len(head) >= 12 and head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in _HEIC_BRANDS:
            return "heic"
        # Check compatible brands list in ftyp box
        if any(b in head[12:64] for b in _HEIC_BRANDS):
            return "heic"
    return None


def normalize_image(
    data: bytes,
    *,
    max_bytes: int = 10 * 1024 * 1024,
    max_pixels: int = 40_000_000,
    max_side: int = 2048,
) -> NormalizedImage:
    if not data:
        raise UploadValidationError("empty_file", "Boş dosya yüklenemez.")
    if len(data) > max_bytes:
        raise UploadValidationError(
            "file_too_large",
            f"Dosya boyutu {max_bytes // (1024 * 1024)} MB sınırını aşıyor.",
            status_code=413,
        )
    kind = sniff_type(data[:64])
    if kind is None:
        raise UploadValidationError(
            "unsupported_format",
            "Desteklenmeyen dosya biçimi. Yalnızca JPG, PNG, WEBP veya HEIC yükleyebilirsiniz.",
        )

    old_limit = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = max_pixels
    try:
        with Image.open(io.BytesIO(data)) as raw:
            raw.load()
            orig_w, orig_h = raw.size
            if orig_w * orig_h > max_pixels:
                raise UploadValidationError("image_too_large", "Görüntü çözünürlüğü çok yüksek.")
            transposed = ImageOps.exif_transpose(raw)
            if transposed.mode in ("RGBA", "LA") or (
                transposed.mode == "P" and "transparency" in transposed.info
            ):
                bg = Image.new("RGB", transposed.size, (255, 255, 255))
                rgba = transposed.convert("RGBA")
                bg.paste(rgba, mask=rgba.split()[3])
                rgb = bg
            else:
                rgb = transposed.convert("RGB")
    except UploadValidationError:
        raise
    except Image.DecompressionBombError as exc:
        raise UploadValidationError("image_too_large", "Görüntü çözünürlüğü sınırı aşıyor.") from exc
    except Exception as exc:
        raise UploadValidationError("corrupt_image", "Görüntü dosyası okunamadı veya bozuk.") from exc
    finally:
        Image.MAX_IMAGE_PIXELS = old_limit

    w, h = rgb.size
    longest = max(w, h)
    if longest > max_side:
        scale = max_side / longest
        rgb = rgb.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.Resampling.LANCZOS)
        w, h = rgb.size

    # Re-encode cleanly as PNG without any EXIF, ICC, XMP, or trailing polyglot payloads.
    out = io.BytesIO()
    rgb.save(out, format="PNG", optimize=True)
    png_bytes = out.getvalue()
    pixel_sha = hashlib.sha256(rgb.tobytes() + f"{w}x{h}".encode()).hexdigest()
    return NormalizedImage(
        png_bytes=png_bytes,
        width=w,
        height=h,
        sha256=pixel_sha,
        original_kind=kind,
        original_width=orig_w,
        original_height=orig_h,
    )
