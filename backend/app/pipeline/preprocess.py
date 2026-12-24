"""Image crop/rotate, coherent text-line deskewing, shadow-aware LAB enhancement,
gentle unsharp masking for tiny math subscripts/exponents, and blur/contrast metrics."""
from __future__ import annotations

from dataclasses import dataclass
import io
import math
from typing import Literal

import cv2
import numpy as np
from PIL import Image

from app.schemas.extraction import CropBox


@dataclass(frozen=True)
class PreprocessResult:
    enhanced_png: bytes
    gray: np.ndarray
    bgr: np.ndarray
    skew_deg: float
    laplacian_var: float
    contrast_std: float
    is_severely_blurry: bool


def bytes_to_bgr(png_bytes: bytes) -> np.ndarray:
    arr = np.frombuffer(png_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Could not decode image bytes")
    return img


def bgr_to_png_bytes(img: np.ndarray) -> bytes:
    ok, enc = cv2.imencode(".png", img)
    if not ok:
        raise ValueError("Could not encode PNG")
    return enc.tobytes()


def apply_crop_rotate(
    png_bytes: bytes,
    crop: CropBox | None = None,
    rotation: Literal[0, 90, 180, 270] = 0,
) -> bytes:
    with Image.open(io.BytesIO(png_bytes)) as im:
        im = im.convert("RGB")
        if rotation:
            # PIL rotates CCW; clockwise rotation = -rotation
            im = im.rotate(-rotation, expand=True)
        if crop is not None:
            w, h = im.size
            x0 = max(0, min(crop.x, w - 1))
            y0 = max(0, min(crop.y, h - 1))
            x1 = max(x0 + 1, min(crop.x + crop.width, w))
            y1 = max(y0 + 1, min(crop.y + crop.height, h))
            im = im.crop((x0, y0, x1, y1))
        out = io.BytesIO()
        im.save(out, format="PNG", optimize=True)
        return out.getvalue()


def deskew_bgr(bgr: np.ndarray, *, max_angle: float = 12.0) -> tuple[np.ndarray, float]:
    """Correct small page-tilt skew (0.6°..12°) ONLY when >= 3 coherent text lines agree on the tilt.
    Never rotates single geometric shapes or inclined-plane physics diagrams."""
    h, w = bgr.shape[:2]
    if min(h, w) < 180:
        return bgr, 0.0

    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    # Inverted binary mask of dark ink strokes
    bw = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 25, 12
    )
    kw = max(15, min(45, w // 22))
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (kw, 3))
    merged = cv2.dilate(bw, kernel, iterations=1)
    contours, _ = cv2.findContours(merged, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    angles: list[float] = []
    for cnt in contours:
        if len(cnt) < 5:
            continue
        x, y, cw, ch = cv2.boundingRect(cnt)
        if cw < max(48, w // 10) or ch < 6 or ch > h // 6 or cw < 2.8 * ch:
            continue
        [vx, vy, _x0, _y0] = cv2.fitLine(cnt, cv2.DIST_L2, 0, 0.01, 0.01)
        ang = math.degrees(math.atan2(float(vy[0] if np.ndim(vy) else vy), float(vx[0] if np.ndim(vx) else vx)))
        if ang > 90.0:
            ang -= 180.0
        elif ang < -90.0:
            ang += 180.0
        if abs(ang) <= max_angle:
            angles.append(ang)

    if len(angles) < 3:
        return bgr, 0.0

    arr = np.array(angles, dtype=np.float64)
    q25, med, q75 = np.percentile(arr, [25, 50, 75])
    iqr = float(q75 - q25)
    skew = float(med)
    if iqr > 2.8 or abs(skew) < 0.6 or abs(skew) > max_angle:
        return bgr, 0.0

    center = (w * 0.5, h * 0.5)
    mat = cv2.getRotationMatrix2D(center, skew, 1.0)
    rotated = cv2.warpAffine(
        bgr,
        mat,
        (w, h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(255, 255, 255),
    )
    return rotated, round(skew, 2)


def _level_broad_shadows(l_ch: np.ndarray) -> np.ndarray:
    """Gently flatten broad phone/hand shadows on light paper while preserving
    local shaded regions ('taralı alan') in geometry and integral graphs."""
    h, w = l_ch.shape[:2]
    # Skip dark-background screenshots (median luminance < 115)
    if float(np.median(l_ch)) < 115.0:
        return l_ch
    sigma = max(25.0, min(h, w) / 7.5)
    # Morph close removes thin ink before estimating broad illumination envelope
    close_k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
    ink_suppressed = cv2.morphologyEx(l_ch, cv2.MORPH_CLOSE, close_k)
    illum = cv2.GaussianBlur(ink_suppressed, (0, 0), sigmaX=sigma, sigmaY=sigma)
    spread = float(np.percentile(illum, 95) - np.percentile(illum, 5))
    if spread < 22.0:
        return l_ch
    target = float(np.percentile(illum, 92))
    leveled = np.clip(l_ch.astype(np.float32) * (target / np.maximum(illum.astype(np.float32), 40.0)), 0, 255)
    # 55% leveled + 45% original preserves intentional gray shading inside figures
    blended = 0.55 * leveled + 0.45 * l_ch.astype(np.float32)
    return np.clip(blended, 0, 255).astype(np.uint8)


def preprocess_with_metrics(png_bytes: bytes) -> PreprocessResult:
    """Full OCR/diagram vision enhancement: coherent deskew -> broad shadow leveling ->
    LAB color-preserving CLAHE -> mild unsharp mask for tiny exponents/subscripts."""
    bgr0 = bytes_to_bgr(png_bytes)
    raw_gray = cv2.cvtColor(bgr0, cv2.COLOR_BGR2GRAY)
    lap_var = float(cv2.Laplacian(raw_gray, cv2.CV_64F).var())
    contrast_std = float(raw_gray.std())

    bgr, skew_deg = deskew_bgr(bgr0)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)

    l_leveled = _level_broad_shadows(l_ch)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    l_clahe = clahe.apply(l_leveled)

    # Mild unsharp mask sharpens small superscripts (x^2 vs x^3), minus signs, and subscripts
    blur = cv2.GaussianBlur(l_clahe, (0, 0), sigmaX=1.0)
    l_sharp = cv2.addWeighted(l_clahe, 1.38, blur, -0.38, 0)

    enh_bgr = cv2.cvtColor(cv2.merge([l_sharp, a_ch, b_ch]), cv2.COLOR_LAB2BGR)
    gray = cv2.cvtColor(enh_bgr, cv2.COLOR_BGR2GRAY)
    # Blank/synthetic low-text canvases have low Laplacian variance naturally; only flag real textured photos
    has_ink = contrast_std > 12.0 and float((raw_gray < 200).mean()) > 0.01
    is_blurry = bool(has_ink and lap_var < 22.0)

    return PreprocessResult(
        enhanced_png=bgr_to_png_bytes(enh_bgr),
        gray=gray,
        bgr=enh_bgr,
        skew_deg=skew_deg,
        laplacian_var=round(lap_var, 2),
        contrast_std=round(contrast_std, 2),
        is_severely_blurry=is_blurry,
    )


def preprocess_for_llm(png_bytes: bytes) -> tuple[bytes, np.ndarray]:
    """Return (color_enhanced_png_bytes, grayscale_ndarray) — backward-compatible wrapper."""
    res = preprocess_with_metrics(png_bytes)
    return res.enhanced_png, res.gray
