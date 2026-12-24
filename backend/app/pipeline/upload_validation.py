"""Magic-byte sniffing, size/pixel limits, safe PDF page rasterization (PDFium),
EXIF stripping, and clean PNG re-encoding (neutralizes polyglots & embedded scripts)."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import io
import math
from typing import Literal

from PIL import Image, ImageOps
import pillow_heif
import pypdfium2 as pdfium

pillow_heif.register_heif_opener()
# Process-wide safety ceiling against decompression bombs (per-call max_pixels check runs below).
Image.MAX_IMAGE_PIXELS = 50_000_000

ImageKind = Literal["jpeg", "png", "webp", "heic", "pdf"]
_HEIC_BRANDS = {b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1"}
MAX_PDF_PAGES = 50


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
    page_count: int = 1
    current_page: int = 1


def sniff_type(head: bytes) -> ImageKind | None:
    """Detect real format strictly from leading magic bytes (never trust filename or MIME).
    Rejects polyglot files with non-whitespace bytes prepended before `%PDF-`."""
    if len(head) >= 3 and head[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if len(head) >= 8 and head[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if len(head) >= 12 and head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in _HEIC_BRANDS or any(b in head[12:64] for b in _HEIC_BRANDS):
            return "heic"
    pdf_idx = head.find(b"%PDF-")
    if 0 <= pdf_idx <= 8 and head[:pdf_idx].strip(b" \t\r\n\x00") == b"":
        return "pdf"
    return None


def _rasterize_pdf_page(
    data: bytes,
    *,
    pdf_page: int,
    max_pixels: int,
    max_side: int,
) -> tuple[Image.Image, int, int, int, int]:
    """Safely rasterize a single 1-indexed PDF page into an RGB PIL Image via PDFium.
    Executes zero PDF JavaScript, makes zero network calls, and enforces pixel caps BEFORE allocation."""
    doc = None
    page_obj = None
    bitmap = None
    try:
        try:
            doc = pdfium.PdfDocument(data)
        except Exception as exc:
            msg = str(exc).lower()
            if "password" in msg:
                raise UploadValidationError(
                    "encrypted_pdf",
                    "Şifreli PDF dosyaları açılamaz. Lütfen şifresiz bir PDF yükleyin.",
                ) from exc
            raise UploadValidationError(
                "corrupt_pdf",
                "PDF dosyası okunamadı veya bozuk.",
            ) from exc

        total_pages = len(doc)
        if total_pages < 1:
            raise UploadValidationError("empty_pdf", "PDF dosyasında hiç sayfa bulunamadı.")
        usable_pages = min(total_pages, MAX_PDF_PAGES)
        if pdf_page < 1 or pdf_page > usable_pages:
            raise UploadValidationError(
                "invalid_pdf_page",
                f"Geçersiz PDF sayfası ({pdf_page}). Lütfen 1 ile {usable_pages} arasında bir sayfa seçin.",
            )

        page_obj = doc[pdf_page - 1]
        pt_w, pt_h = page_obj.get_size()
        if not (math.isfinite(pt_w) and math.isfinite(pt_h)) or pt_w <= 1.0 or pt_h <= 1.0:
            raise UploadValidationError("corrupt_pdf", "PDF sayfa boyutları geçersiz.")

        # Target ~2048px longest side (~200-250 DPI on A4) while capping total pixels pre-allocation
        longest_pt = max(pt_w, pt_h)
        scale = min(3.5, max(1.0, max_side / longest_pt))
        est_pixels = (pt_w * scale) * (pt_h * scale)
        if est_pixels > max_pixels:
            scale = math.sqrt(max_pixels / (pt_w * pt_h)) * 0.98
        if scale <= 0.01 or (pt_w * scale) < 8 or (pt_h * scale) < 8:
            raise UploadValidationError("image_too_large", "PDF sayfa boyutları işlenemeyecek kadar uç değerde.")

        bitmap = page_obj.render(scale=scale)
        pil_im = bitmap.to_pil()
        if pil_im.mode in ("RGBA", "LA"):
            bg = Image.new("RGB", pil_im.size, (255, 255, 255))
            rgba = pil_im.convert("RGBA")
            bg.paste(rgba, mask=rgba.split()[3])
            rgb = bg
        else:
            rgb = pil_im.convert("RGB")
        orig_w, orig_h = rgb.size
        return rgb, orig_w, orig_h, usable_pages, pdf_page
    finally:
        if bitmap is not None:
            try:
                bitmap.close()
            except Exception:
                pass
        if page_obj is not None:
            try:
                page_obj.close()
            except Exception:
                pass
        if doc is not None:
            try:
                doc.close()
            except Exception:
                pass


def normalize_image(
    data: bytes,
    *,
    max_bytes: int = 10 * 1024 * 1024,
    max_pixels: int = 40_000_000,
    max_side: int = 2048,
    pdf_page: int = 1,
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
            "Desteklenmeyen dosya biçimi. Yalnızca JPG, PNG, WEBP, HEIC veya PDF yükleyebilirsiniz.",
        )

    page_count = 1
    current_page = 1
    if kind == "pdf":
        rgb, orig_w, orig_h, page_count, current_page = _rasterize_pdf_page(
            data,
            pdf_page=pdf_page,
            max_pixels=max_pixels,
            max_side=max_side,
        )
    else:
        try:
            with Image.open(io.BytesIO(data)) as raw:
                orig_w, orig_h = raw.size
                if orig_w * orig_h > max_pixels:
                    raise UploadValidationError("image_too_large", "Görüntü çözünürlüğü çok yüksek.")
                raw.load()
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

    w, h = rgb.size
    longest = max(w, h)
    if longest > max_side:
        scale = max_side / longest
        rgb = rgb.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.Resampling.LANCZOS)
        w, h = rgb.size

    # Re-encode cleanly as PNG without any EXIF, ICC, XMP, PDF JS, or trailing polyglot payloads.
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
        page_count=page_count,
        current_page=current_page,
    )
