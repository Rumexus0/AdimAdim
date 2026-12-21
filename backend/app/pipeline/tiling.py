"""High-resolution image tiling for small text/details (spec 1B)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.pipeline.preprocess import bgr_to_png_bytes, bytes_to_bgr


@dataclass(frozen=True)
class Tile:
    index: int
    bbox_norm: tuple[float, float, float, float]  # x0, y0, x1, y1 in 0..1
    png_bytes: bytes


def make_tiles(
    png_bytes: bytes,
    *,
    original_longest_side: int | None = None,
    trigger_side: int = 2500,
    max_side: int = 1024,
    overlap: float = 0.10,
) -> list[Tile]:
    """Split a high-resolution image into up to 4 overlapping tiles (2x2 or 2x1/1x2).
    Only triggered when original_longest_side (or current longest side) > trigger_side."""
    img = bytes_to_bgr(png_bytes)
    h, w = img.shape[:2]
    longest = original_longest_side if original_longest_side is not None else max(w, h)
    if longest <= trigger_side:
        return []

    cols = 2 if w >= h * 0.7 else 1
    rows = 2 if h >= w * 0.7 else 1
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
                import cv2
                s = max_side / max(ch, cw)
                crop = cv2.resize(crop, (max(1, round(cw * s)), max(1, round(ch * s))), interpolation=cv2.INTER_AREA)
            tiles.append(
                Tile(
                    index=idx,
                    bbox_norm=(round(x0 / w, 4), round(y0 / h, 4), round(x1 / w, 4), round(y1 / h, 4)),
                    png_bytes=bgr_to_png_bytes(crop),
                )
            )
            idx += 1
    return tiles
