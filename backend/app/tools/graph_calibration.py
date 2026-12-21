"""OpenCV-based axis detection, tick calibration (min 2 refs), and curve reading with uncertainty."""
from __future__ import annotations

from dataclasses import dataclass
import math

import cv2
import numpy as np

from app.schemas.visual import Axis, Calibration, PointOrCurve, ReadValue, Tick, VisualData


@dataclass(frozen=True)
class AxisLines:
    x_axis_y: int | None  # y pixel of horizontal x-axis
    x_span: tuple[int, int] | None  # (x0, x1)
    y_axis_x: int | None  # x pixel of vertical y-axis
    y_span: tuple[int, int] | None  # (y0, y1)


def detect_axes(gray: np.ndarray) -> AxisLines:
    """Detect primary horizontal (x) and vertical (y) axes via Canny + HoughLinesP."""
    h, w = gray.shape[:2]
    blur = cv2.GaussianBlur(gray, (3, 3), 0)
    edges = cv2.Canny(blur, 50, 150)
    min_len_x = max(40, int(w * 0.25))
    min_len_y = max(40, int(h * 0.25))
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=60, minLineLength=min(min_len_x, min_len_y), maxLineGap=12)
    if lines is None:
        return AxisLines(None, None, None, None)

    horiz: list[tuple[float, int, int, int]] = []  # (length, y, x0, x1)
    vert: list[tuple[float, int, int, int]] = []   # (length, x, y0, y1)
    for row in lines.reshape(-1, 4):
        x1, y1, x2, y2 = [int(v) for v in row]
        dx, dy = abs(x2 - x1), abs(y2 - y1)
        length = math.hypot(dx, dy)
        if dy <= max(3, int(0.01 * h)) and dx >= min_len_x:
            y_avg = (y1 + y2) // 2
            # Ignore image frame borders
            if 5 < y_avg < h - 5:
                horiz.append((length, y_avg, min(x1, x2), max(x1, x2)))
        elif dx <= max(3, int(0.01 * w)) and dy >= min_len_y:
            x_avg = (x1 + x2) // 2
            if 5 < x_avg < w - 5:
                vert.append((length, x_avg, min(y1, y2), max(y1, y2)))

    # Pick strongest horizontal (prefer bottom half if tied) and vertical (prefer left half)
    x_y, x_span = None, None
    if horiz:
        best = max(horiz, key=lambda t: t[0] * (1.15 if t[1] > h * 0.45 else 1.0))
        x_y, x_span = best[1], (best[2], best[3])
    y_x, y_span = None, None
    if vert:
        best = max(vert, key=lambda t: t[0] * (1.15 if t[1] < w * 0.55 else 1.0))
        y_x, y_span = best[1], (best[2], best[3])
    return AxisLines(x_y, x_span, y_x, y_span)


def detect_ticks(gray: np.ndarray, axis_pos: int, span: tuple[int, int], orientation: str) -> list[int]:
    """Find short perpendicular tick marks along a detected axis line."""
    h, w = gray.shape[:2]
    inv = (gray < 180).astype(np.uint8)
    start, end = span
    profile = []
    if orientation == "x":
        band_y0 = max(0, axis_pos - 8)
        band_y1 = min(h, axis_pos + 9)
        for x in range(max(0, start + 2), min(w, end - 2)):
            # Count dark pixels away from the axis line itself
            above = int(inv[band_y0 : max(band_y0, axis_pos - 2), x].sum())
            below = int(inv[min(band_y1, axis_pos + 3) : band_y1, x].sum())
            profile.append((x, above + below))
    else:
        band_x0 = max(0, axis_pos - 8)
        band_x1 = min(w, axis_pos + 9)
        for y in range(max(0, start + 2), min(h, end - 2)):
            left = int(inv[y, band_x0 : max(band_x0, axis_pos - 2)].sum())
            right = int(inv[y, min(band_x1, axis_pos + 3) : band_x1].sum())
            profile.append((y, left + right))

    if not profile:
        return []
    # Keep peaks >= 3 pixels that are local maxima separated by >= 8 px
    ticks: list[int] = []
    i = 0
    while i < len(profile):
        pos, val = profile[i]
        if val >= 3:
            j = i
            best_pos, best_val = pos, val
            while j < len(profile) and profile[j][1] >= 2:
                if profile[j][1] > best_val:
                    best_pos, best_val = profile[j]
                j += 1
            if not ticks or (best_pos - ticks[-1]) >= 8:
                ticks.append(best_pos)
            i = j
        else:
            i += 1
    return ticks


def calibrate(
    ticks_px: list[float],
    tick_values: list[float],
    scale: str = "linear",
) -> Calibration | None:
    """Least-squares calibration mapping pixel -> value (or log10(value) for log scale).
    Requires at least 2 distinct reference points."""
    pairs = []
    for px, val in zip(ticks_px, tick_values):
        if scale == "log":
            if val <= 0:
                continue
            y = math.log10(val)
        else:
            y = float(val)
        pairs.append((float(px), y))

    # Require at least 2 distinct pixel coordinates and 2 distinct values
    if len(pairs) < 2:
        return None
    xs = np.array([p[0] for p in pairs], dtype=np.float64)
    ys = np.array([p[1] for p in pairs], dtype=np.float64)
    if np.ptp(xs) < 1e-6 or np.ptp(ys) < 1e-12:
        return None

    a, b = np.polyfit(xs, ys, 1)
    preds = a * xs + b
    resid = float(np.sqrt(np.mean((ys - preds) ** 2)))
    val_range = float(np.ptp(ys))
    err_pct = round(100.0 * resid / max(val_range, 1e-9), 4)
    return Calibration(
        a=float(a),
        b=float(b),
        residual=round(resid, 6),
        ref_count=len(pairs),
        error_pct=err_pct,
        method="opencv_ticks",
    )


def pixel_to_value(px: float, cal: Calibration, scale: str = "linear") -> float:
    raw = cal.a * px + cal.b
    return float(10.0 ** raw) if scale == "log" else float(raw)


def value_to_pixel(val: float, cal: Calibration, scale: str = "linear") -> float:
    y = math.log10(val) if scale == "log" else float(val)
    return float((y - cal.b) / cal.a)


def match_ticks_to_detected(
    ticks: list[Tick],
    detected_px: list[int],
    img_size: int,
    orientation: str,
    snap_radius_px: int = 20,
) -> list[tuple[float, float]]:
    """Pair LLM-reported tick values (with optional label_bbox or existing pixel) against
    OpenCV-detected tick coordinates."""
    matched: list[tuple[float, float]] = []
    for t in ticks:
        if t.pixel is not None:
            px = float(t.pixel)
            if detected_px:
                nearest = min(detected_px, key=lambda d: abs(d - px))
                if abs(nearest - px) <= snap_radius_px:
                    px = float(nearest)
            matched.append((px, t.value))
        elif t.label_bbox and len(t.label_bbox) == 4:
            x0, y0, x1, y1 = t.label_bbox
            center = ((x0 + x1) / 2.0) * img_size if orientation == "x" else ((y0 + y1) / 2.0) * img_size
            if detected_px:
                nearest = min(detected_px, key=lambda d: abs(d - center))
                if abs(nearest - center) <= snap_radius_px * 2:
                    matched.append((float(nearest), t.value))
                else:
                    matched.append((center, t.value))
            else:
                matched.append((center, t.value))
    return matched


def read_curve_y_at_x(
    bgr: np.ndarray,
    cal_x: Calibration,
    cal_y: Calibration,
    x_values: list[float],
    *,
    scale_x: str = "linear",
    scale_y: str = "linear",
    axes: AxisLines | None = None,
) -> list[ReadValue]:
    """Sample curve y-values at specified x-coordinates with explicit pixel-derived uncertainty."""
    h, w = bgr.shape[:2]
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)

    # Prefer saturated (colored) curve pixels; fallback to dark non-axis pixels
    colored = (hsv[:, :, 1] > 60) & (hsv[:, :, 2] < 235)
    mask = colored.copy()
    if int(mask.sum()) < 50:
        mask = gray < 140

    # Mask out detected axis lines and border margins
    if axes is not None:
        if axes.x_axis_y is not None:
            y0, y1 = max(0, axes.x_axis_y - 4), min(h, axes.x_axis_y + 5)
            mask[y0:y1, :] = False
        if axes.y_axis_x is not None:
            x0, x1 = max(0, axes.y_axis_x - 4), min(w, axes.y_axis_x + 5)
            mask[:, x0:x1] = False

    val_per_px = abs(cal_y.a)
    results: list[ReadValue] = []
    for xv in x_values:
        px_x = int(round(value_to_pixel(xv, cal_x, scale_x)))
        if not (2 <= px_x < w - 2):
            results.append(ReadValue(label=f"y({xv})", value=None, uncertainty=None, confidence=0.0))
            continue
        col = mask[:, max(0, px_x - 1) : min(w, px_x + 2)]
        ys = np.where(col.any(axis=1))[0]
        if axes and axes.y_span:
            ys = ys[(ys >= axes.y_span[0]) & (ys <= axes.y_span[1])]
        if len(ys) == 0:
            results.append(ReadValue(label=f"y({xv})", value=None, uncertainty=None, confidence=0.0))
            continue
        py = float(np.median(ys))
        y_val = pixel_to_value(py, cal_y, scale_y)
        if scale_y == "log":
            unc = round(abs(y_val) * (10.0 ** (val_per_px * 1.5 + cal_y.residual) - 1.0), 4)
        else:
            unc = round(val_per_px * 1.5 + cal_y.residual, 4)
        results.append(
            ReadValue(
                id=f"cv_y_{xv}",
                label=f"y({xv})",
                value=round(y_val, 4),
                uncertainty=max(unc, 1e-4),
                confidence=0.9 if cal_y.error_pct < 2.0 else 0.7,
            )
        )
    return results


def calibrate_visual_data(bgr: np.ndarray, vd: VisualData) -> VisualData:
    """Enrich a graph VisualData in-place with OpenCV axis calibration and uncertainty."""
    if not vd.axes:
        return vd
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape[:2]
    lines = detect_axes(gray)
    cal_by_name: dict[str, tuple[Calibration, str]] = {}

    for ax in vd.axes:
        if ax.name == "x":
            det_ticks = detect_ticks(gray, lines.x_axis_y, lines.x_span, "x") if lines.x_axis_y and lines.x_span else []
            pairs = match_ticks_to_detected(ax.ticks, det_ticks, w, "x")
        else:
            det_ticks = detect_ticks(gray, lines.y_axis_x, lines.y_span, "y") if lines.y_axis_x and lines.y_span else []
            pairs = match_ticks_to_detected(ax.ticks, det_ticks, h, "y")
        if len(pairs) >= 2:
            cal = calibrate([p[0] for p in pairs], [p[1] for p in pairs], scale=ax.scale)
            ax.calibration = cal
            if cal is not None:
                cal_by_name[ax.name] = (cal, ax.scale)

    # Attach uncertainties to point/curve readings when calibrated
    if "x" in cal_by_name and "y" in cal_by_name:
        cx, sx = cal_by_name["x"]
        cy, sy = cal_by_name["y"]
        for item in vd.points_and_curves:
            if item.x is not None and item.uncertainty_x is None and sx == "linear":
                item.uncertainty_x = round(abs(cx.a) * 1.5 + cx.residual, 4)
            if item.y is not None and item.uncertainty_y is None and sy == "linear":
                item.uncertainty_y = round(abs(cy.a) * 1.5 + cy.residual, 4)
    return vd
