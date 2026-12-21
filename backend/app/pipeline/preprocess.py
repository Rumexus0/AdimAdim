"""Image crop/rotate, CLAHE color enhancement (for LLM) and grayscale copy (for OpenCV tools)."""
from __future__ import annotations

import io
from typing import Literal

import cv2
import numpy as np
from PIL import Image

from app.schemas.extraction import CropBox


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


def preprocess_for_llm(png_bytes: bytes) -> tuple[bytes, np.ndarray]:
    """Return (color_clahe_png_bytes, grayscale_ndarray).
    Color is preserved for graphs and chemistry diagrams; grayscale feeds OpenCV tools."""
    bgr = bytes_to_bgr(png_bytes)
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    l_enh = clahe.apply(l_ch)
    enh_bgr = cv2.cvtColor(cv2.merge([l_enh, a_ch, b_ch]), cv2.COLOR_LAB2BGR)
    gray = cv2.cvtColor(enh_bgr, cv2.COLOR_BGR2GRAY)
    return bgr_to_png_bytes(enh_bgr), gray
