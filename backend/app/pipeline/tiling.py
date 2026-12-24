"""High-resolution & fine-detail image tiling for small math exponents, subscripts, and dense exam options (spec 1B)."""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from app.pipeline.preprocess import bgr_to_png_bytes, bytes_to_bgr


@dataclass(frozen=True)
class Tile:
    index: int
    bbox_norm: tuple[float, float, float, float]  # x0, y0, x1, y1 in 0..1
    png_bytes: bytes


def _has_dense_fine_detail(img: np.ndarray) -> bool:
    """Detect dense small text/symbols (high edge density) on medium-resolution crops (1100..1400 px)."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 60, 160)
    edge_ratio = float((edges > 0).mean())
    return edge_ratio >= 0.035


def make_tiles(
    png_bytes: bytes,
    *,
    original_longest_side: int | None = None,
    trigger_side: int = 1400,
    max_side: int = 1280,
    overlap: float = 0.14,
) -> list[Tile]:
    """Split a high-resolution or dense-detail question image into up to 4 overlapping zoomed tiles.
    Triggered when longest side > 1400 px (recall normalized uploads cap at 2048 px) OR when a
    >= 1100 px crop has high fine-stroke edge density."""
    img = bytes_to_bgr(png_bytes)
    h, w = img.shape[:2]
    longest = max(w, h, original_longest_side or 0)
    if longest <= trigger_side:
        if max(w, h) < 1100 or not _has_dense_fine_detail(img):
            return []

    cols = 2 if w >= h * 0.68 else 1
    rows = 2 if h >= w * 0.68 else 1
    if cols == 1 and rows == 1:
        cols = 2

    tiles: list[Tile] = []
    idx = 0
    for r in range(rows):
        for c in range(cols):
            x0 = 0 if c == 0 else max(0, int(w * (0.5 - overlap / 2)))
            x1 = w if c == cols - 1 else min(w, int(w * (0.5 + overlap / 2)))
            y0 = 0 if r == 0 else max(0, int(h * (0.5 - overlap / 2)))
            y1 = h if r == rows - 1 else min(h, int(h * (0.5 + overlap / 2)))
            crop = img[y0:y1, x0:x1]
            ch, cw = crop.shape[:2]
            if max(ch, cw) > max_side:
                s = max_side / max(ch, cw)
                crop = cv2.resize(
                    crop,
                    (max(1, round(cw * s)), max(1, round(ch * s))),
                    interpolation=cv2.INTER_AREA,
                )
            tiles.append(
                Tile(
                    index=idx,
                    bbox_norm=(round(x0 / w, 4), round(y0 / h, 4), round(x1 / w, 4), round(y1 / h, 4)),
                    png_bytes=bgr_to_png_bytes(crop),
                )
            )
            idx += 1
    return tiles
