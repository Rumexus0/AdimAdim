"""Lightweight face presence detector for PII warning on upload.
Uses OpenCV FaceDetectorYN (YuNet) when ONNX weights are available, plus a deterministic
skin-region + eye-symmetry fallback heuristic so offline environments still flag clear faces."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from app.pipeline.preprocess import bytes_to_bgr

_YUNET_PATH = Path(__file__).resolve().parent / "data" / "face_detection_yunet.onnx"


def detect_faces(png_bytes: bytes) -> list[list[float]]:
    """Return normalized [x0, y0, x1, y1] bounding boxes of suspected faces."""
    img = bytes_to_bgr(png_bytes)
    h, w = img.shape[:2]
    if h < 40 or w < 40:
        return []

    if _YUNET_PATH.exists() and hasattr(cv2, "FaceDetectorYN_create"):
        det = cv2.FaceDetectorYN_create(str(_YUNET_PATH), "", (w, h), 0.75, 0.3, 10)
        _, faces = det.detect(img)
        if faces is not None and len(faces) > 0:
            boxes: list[list[float]] = []
            for row in faces:
                x, y, bw, bh = row[:4]
                boxes.append([
                    max(0.0, round(float(x / w), 3)),
                    max(0.0, round(float(y / h), 3)),
                    min(1.0, round(float((x + bw) / w), 3)),
                    min(1.0, round(float((y + bh) / h), 3)),
                ])
            return boxes
        return []

    # Heuristic fallback: YCrCb skin-color oval with dark internal eye-like features
    ycrcb = cv2.cvtColor(img, cv2.COLOR_BGR2YCrCb)
    skin = cv2.inRange(ycrcb, (60, 133, 77), (255, 173, 127))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    skin = cv2.morphologyEx(skin, cv2.MORPH_CLOSE, kernel)
    skin = cv2.morphologyEx(skin, cv2.MORPH_OPEN, kernel)
    contours, _ = cv2.findContours(skin, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    boxes = []
    min_area = max(1200, int(0.008 * w * h))
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < min_area:
            continue
        x, y, bw, bh = cv2.boundingRect(cnt)
        aspect = bh / max(1, bw)
        fill = area / max(1, bw * bh)
        if not (0.85 <= aspect <= 1.9 and fill >= 0.45):
            continue
        # Check upper half for two darker eye-like spots (avoid flagging plain colored cards/diagrams)
        upper = gray[y + int(bh * 0.2) : y + int(bh * 0.55), x + int(bw * 0.12) : x + int(bw * 0.88)]
        if upper.size == 0:
            continue
        dark_mask = (upper < max(80, int(np.mean(upper) - 35))).astype(np.uint8)
        n_labels, _ = cv2.connectedComponents(dark_mask)
        if n_labels >= 3:  # background + at least 2 dark regions
            boxes.append([
                round(x / w, 3),
                round(y / h, 3),
                round((x + bw) / w, 3),
                round((y + bh) / h, 3),
            ])
    return boxes
