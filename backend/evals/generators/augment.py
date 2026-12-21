"""Photo-like degradations for synthetic test images (deterministic by seed)."""
from __future__ import annotations

import cv2
import numpy as np


def augment(img: np.ndarray, seed: int, strength: str = "medium") -> np.ndarray:
    """img: BGR or gray uint8. Returns BGR uint8 with rotation, perspective, blur, noise, lighting."""
    rng = np.random.default_rng(seed)
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    s = {"light": 0.5, "medium": 1.0, "strong": 1.6}[strength]
    h, w = img.shape[:2]
    pad = int(0.04 * max(h, w))
    img = cv2.copyMakeBorder(img, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(245, 245, 240))
    h, w = img.shape[:2]
    # perspective
    d = 0.025 * s * min(h, w)
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = src + rng.uniform(-d, d, size=(4, 2)).astype(np.float32)
    m = cv2.getPerspectiveTransform(src, dst)
    img = cv2.warpPerspective(img, m, (w, h), borderMode=cv2.BORDER_CONSTANT, borderValue=(235, 235, 230))
    # rotation
    ang = rng.uniform(-3, 3) * s
    r = cv2.getRotationMatrix2D((w / 2, h / 2), ang, 1.0)
    img = cv2.warpAffine(img, r, (w, h), borderMode=cv2.BORDER_CONSTANT, borderValue=(235, 235, 230))
    # lighting gradient
    gx = np.linspace(1.0 - 0.12 * s, 1.0, w)[None, :, None]
    gy = np.linspace(1.0, 1.0 - 0.06 * s, h)[:, None, None]
    img = np.clip(img.astype(np.float32) * gx * gy, 0, 255)
    # blur + noise
    k = 1 + 2 * int(rng.integers(0, 2) + s)
    img = cv2.GaussianBlur(img, (k, k), 0)
    img = img + rng.normal(0, 4 * s, img.shape)
    img = np.clip(img, 0, 255).astype(np.uint8)
    # jpeg roundtrip
    ok, enc = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, int(80 - 10 * s)])
    return cv2.imdecode(enc, cv2.IMREAD_COLOR)


def blot(img: np.ndarray, bbox_px: tuple[int, int, int, int], seed: int) -> np.ndarray:
    """Cover a region with an ink/coffee-like blot so that a label becomes unreadable."""
    rng = np.random.default_rng(seed)
    out = img.copy()
    x0, y0, x1, y1 = bbox_px
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    ax, ay = max(6, (x1 - x0) // 2 + 6), max(6, (y1 - y0) // 2 + 6)
    color = (40, 40, 40) if rng.random() < 0.5 else (90, 120, 150)
    cv2.ellipse(out, (cx, cy), (ax, ay), float(rng.uniform(0, 180)), 0, 360, color, -1)
    return out
