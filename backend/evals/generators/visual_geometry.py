"""Generator for visual/geometry golden dataset (vgeo01..vgeo12).

Run from backend/:
    .\\.venv\\Scripts\\python -m evals.generators.visual_geometry
"""
from __future__ import annotations

import math
import sys
import textwrap
from pathlib import Path
from typing import Any

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Arc
import numpy as np
import sympy as sp
import yaml

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.schemas.formal import FormalProblem  # noqa: E402
from app.schemas.visual import (  # noqa: E402
    GeometryElement,
    Unreadable,
    VisualData,
)
from evals.generators.augment import augment, blot  # noqa: E402

EVALS_DIR = BACKEND_DIR / "evals"
DATASET_PATH = EVALS_DIR / "datasets" / "visual" / "geometry.yaml"
IMAGES_DIR = EVALS_DIR / "images" / "visual"
CAVEAT_PATH = EVALS_DIR / "assets" / "fonts" / "Caveat.ttf"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "mathtext.fontset": "dejavusans",
})


def _caveat_fp(size: float = 17.0, weight: str = "normal") -> FontProperties:
    return FontProperties(fname=str(CAVEAT_PATH), size=size, weight=weight)


def _fig_to_bgr(fig: plt.Figure) -> np.ndarray:
    fig.canvas.draw()
    w, h = fig.canvas.get_width_height()
    rgba = np.frombuffer(fig.canvas.buffer_rgba(), dtype=np.uint8).reshape(h, w, 4)
    return cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGR)


def _text_bbox_px(fig: plt.Figure, artist: Any, pad: int = 5) -> tuple[int, int, int, int]:
    fig.canvas.draw()
    _, h = fig.canvas.get_width_height()
    renderer = fig.canvas.get_renderer()
    bb = artist.get_window_extent(renderer=renderer)
    x0 = int(bb.x0) - pad
    x1 = int(bb.x1) + pad
    y0 = int(h - bb.y1) - pad
    y1 = int(h - bb.y0) + pad
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    half = max((x1 - x0) // 2, (y1 - y0) // 2) + 5
    return (cx - half, cy - half, cx + half, cy + half)


def _new_geo_figure(
    question_text: str,
    q_num: str,
    handdrawn: bool = False,
    not_to_scale: bool = False,
    figsize: tuple[float, float] = (10.5, 8.2),
    dpi: int = 120,
) -> tuple[plt.Figure, plt.Axes]:
    bg = "#FCFBF4" if handdrawn else "#FDFDFB"
    fig = plt.figure(figsize=figsize, dpi=dpi, facecolor=bg)
    wrapped = textwrap.fill(question_text, width=62 if handdrawn else 76)
    n_lines = wrapped.count("\n") + 1
    top_margin = max(0.72, 0.88 - 0.045 * n_lines)
    ax = fig.add_axes([0.06, 0.06, 0.88, top_margin - 0.09])
    ax.set_facecolor(bg)
    ax.set_aspect("equal")
    ax.axis("off")

    if handdrawn:
        fp_q = _caveat_fp(21.0, weight="bold")
        fp_body = _caveat_fp(19.5)
        fig.text(0.055, 0.945, f"{q_num}.", fontproperties=fp_q, color="#1E293B", va="top", ha="left")
        fig.text(0.105, 0.945, wrapped, fontproperties=fp_body, color="#1E293B", va="top", ha="left", linespacing=1.28)
    else:
        fig.text(0.055, 0.945, f"{q_num}.", fontsize=15, fontweight="bold", color="#1A365D", va="top", ha="left")
        fig.text(0.105, 0.945, wrapped, fontsize=13.5, color="#1A1A1A", va="top", ha="left", linespacing=1.38)

    if not_to_scale:
        if handdrawn:
            fig.text(0.93, 0.04, "(Şekil ölçekli değildir)", fontproperties=_caveat_fp(15.5),
                     color="#475569", ha="right", va="bottom")
        else:
            fig.text(0.93, 0.04, "(Şekil ölçekli değildir)", fontsize=11, style="italic",
                     color="#475569", ha="right", va="bottom")
    return fig, ax


def _draw_segment(
    ax: plt.Axes,
    p1: tuple[float, float],
    p2: tuple[float, float],
    color: str = "#1E293B",
    lw: float = 2.3,
    ls: str = "-",
    wobbly: bool = False,
    rng: np.random.Generator | None = None,
    zorder: int = 3,
) -> None:
    if not wobbly:
        ax.plot([p1[0], p2[0]], [p1[1], p2[1]], color=color, linewidth=lw, linestyle=ls, solid_capstyle="round", zorder=zorder)
        return
    if rng is None:
        rng = np.random.default_rng(42)
    n = 36
    t = np.linspace(0.0, 1.0, n)
    xs = p1[0] + t * (p2[0] - p1[0])
    ys = p1[1] + t * (p2[1] - p1[1])
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    length = math.hypot(dx, dy) + 1e-9
    nx, ny = -dy / length, dx / length
    # Smooth low-frequency hand wobble vanishing at endpoints
    amp = 0.014 * length
    phase1 = float(rng.uniform(0, 2 * math.pi))
    phase2 = float(rng.uniform(0, 2 * math.pi))
    env = np.sin(math.pi * t)
    wob = env * amp * (0.7 * np.sin(2 * math.pi * t + phase1) + 0.3 * np.sin(5 * math.pi * t + phase2))
    ax.plot(xs + wob * nx, ys + wob * ny, color=color, linewidth=lw, linestyle=ls, solid_capstyle="round", zorder=zorder)


def _draw_circle(
    ax: plt.Axes,
    center: tuple[float, float],
    r: float,
    color: str = "#1E293B",
    lw: float = 2.3,
    wobbly: bool = False,
    rng: np.random.Generator | None = None,
) -> None:
    theta = np.linspace(0, 2 * np.pi, 240)
    if wobbly:
        if rng is None:
            rng = np.random.default_rng(42)
        p1, p2 = float(rng.uniform(0, 6.28)), float(rng.uniform(0, 6.28))
        rr = r * (1.0 + 0.015 * np.sin(3 * theta + p1) + 0.008 * np.sin(5 * theta + p2))
    else:
        rr = np.full_like(theta, r)
    ax.plot(center[0] + rr * np.cos(theta), center[1] + rr * np.sin(theta), color=color, linewidth=lw, zorder=3)


def _draw_right_angle(
    ax: plt.Axes,
    v: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    size: float = 0.55,
    color: str = "#1E293B",
    wobbly: bool = False,
    rng: np.random.Generator | None = None,
) -> None:
    u1 = np.array([p1[0] - v[0], p1[1] - v[1]], dtype=float)
    u2 = np.array([p2[0] - v[0], p2[1] - v[1]], dtype=float)
    u1 = u1 / (np.linalg.norm(u1) + 1e-9) * size
    u2 = u2 / (np.linalg.norm(u2) + 1e-9) * size
    c1 = (v[0] + u1[0], v[1] + u1[1])
    c2 = (v[0] + u1[0] + u2[0], v[1] + u1[1] + u2[1])
    c3 = (v[0] + u2[0], v[1] + u2[1])
    _draw_segment(ax, c1, c2, color=color, lw=1.6, wobbly=wobbly, rng=rng)
    _draw_segment(ax, c2, c3, color=color, lw=1.6, wobbly=wobbly, rng=rng)
    ax.scatter([v[0] + 0.5 * (u1[0] + u2[0])], [v[1] + 0.5 * (u1[1] + u2[1])], s=12, color=color, zorder=4)


def _draw_equal_mark(
    ax: plt.Axes,
    p1: tuple[float, float],
    p2: tuple[float, float],
    count: int = 1,
    size: float = 0.25,
    color: str = "#DC2626",
) -> None:
    mx, my = 0.5 * (p1[0] + p2[0]), 0.5 * (p1[1] + p2[1])
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    L = math.hypot(dx, dy) + 1e-9
    tx, ty = dx / L, dy / L
    nx, ny = -dy / L, dx / L
    offsets = [0.0] if count == 1 else [-0.14, 0.14]
    for off in offsets:
        cx, cy = mx + off * tx, my + off * ty
        ax.plot([cx - size * nx, cx + size * nx], [cy - size * ny, cy + size * ny], color=color, lw=2.0, zorder=5)


def _draw_parallel_mark(
    ax: plt.Axes,
    p1: tuple[float, float],
    p2: tuple[float, float],
    count: int = 1,
    size: float = 0.28,
    color: str = "#0284C7",
    t_pos: float = 0.5,
) -> None:
    mx = p1[0] + t_pos * (p2[0] - p1[0])
    my = p1[1] + t_pos * (p2[1] - p1[1])
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    L = math.hypot(dx, dy) + 1e-9
    tx, ty = dx / L, dy / L
    nx, ny = -dy / L, dx / L
    offsets = [0.0] if count == 1 else [-0.20, 0.20]
    for off in offsets:
        cx, cy = mx + off * tx, my + off * ty
        tip = (cx + 0.5 * size * tx, cy + 0.5 * size * ty)
        w1 = (cx - 0.6 * size * tx + 0.55 * size * nx, cy - 0.6 * size * ty + 0.55 * size * ny)
        w2 = (cx - 0.6 * size * tx - 0.55 * size * nx, cy - 0.6 * size * ty - 0.55 * size * ny)
        ax.plot([w1[0], tip[0], w2[0]], [w1[1], tip[1], w2[1]], color=color, lw=2.0, zorder=5)


def _draw_angle_arc(
    ax: plt.Axes,
    v: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    radius: float = 0.9,
    color: str = "#1D4ED8",
) -> tuple[float, float]:
    a1 = math.degrees(math.atan2(p1[1] - v[1], p1[0] - v[0])) % 360.0
    a2 = math.degrees(math.atan2(p2[1] - v[1], p2[0] - v[0])) % 360.0
    diff = (a2 - a1) % 360.0
    if diff > 180.0:
        a1, a2 = a2, a1
        diff = 360.0 - diff
    arc = Arc(v, 2 * radius, 2 * radius, angle=0.0, theta1=a1, theta2=a1 + diff, color=color, lw=1.8, zorder=4)
    ax.add_patch(arc)
    mid_rad = math.radians(a1 + 0.5 * diff)
    return (v[0] + 1.55 * radius * math.cos(mid_rad), v[1] + 1.55 * radius * math.sin(mid_rad))


def _label(ax: plt.Axes, pos: tuple[float, float], text: str, handdrawn: bool = False,
           size: float = 13.5, color: str = "#111827", weight: str = "bold", **kw):
    if handdrawn:
        return ax.text(pos[0], pos[1], text, fontproperties=_caveat_fp(size + 5.5, weight=weight),
                       color=color, ha=kw.pop("ha", "center"), va=kw.pop("va", "center"), zorder=6, **kw)
    return ax.text(pos[0], pos[1], text, fontsize=size, fontweight=weight,
                   color=color, ha=kw.pop("ha", "center"), va=kw.pop("va", "center"), zorder=6, **kw)


def _save_geo_image(
    item_id: str,
    bgr: np.ndarray,
    aug_strength: str | None,
    seed: int,
    blot_bbox: tuple[int, int, int, int] | None = None,
) -> str:
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    out = bgr.copy()
    if blot_bbox is not None:
        out = blot(out, blot_bbox, seed=seed + 500)
    if aug_strength is not None:
        out = augment(out, seed=seed, strength=aug_strength)
    path = IMAGES_DIR / f"{item_id}.png"
    cv2.imwrite(str(path), out)
    return f"images/visual/{item_id}.png"


def build_items() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    x = sp.Symbol("x", real=True, positive=True)

    # ------------------------------------------------------------------
    # vgeo01: Right triangle Pythagoras (clean, proportional, TR)
    # ------------------------------------------------------------------
    ans1 = float(sp.sqrt(sp.Integer(6) ** 2 + sp.Integer(8) ** 2))
    q1 = "Şekildeki ABC dik üçgeninde m(∠B) = 90°, |AB| = 6 cm ve |BC| = 8 cm olduğuna göre |AC| hipotenüs uzunluğu kaç cm'dir?"
    fig, ax = _new_geo_figure(q1, "1")
    B, C, A = (0.0, 0.0), (8.0, 0.0), (0.0, 6.0)
    for p, q in [(A, B), (B, C), (C, A)]:
        _draw_segment(ax, p, q)
    _draw_right_angle(ax, B, A, C, size=0.6)
    _label(ax, (-0.5, 6.3), "A")
    _label(ax, (-0.5, -0.45), "B")
    _label(ax, (8.45, -0.45), "C")
    _label(ax, (-1.1, 3.0), "6 cm", color="#1D4ED8")
    _label(ax, (4.0, -0.7), "8 cm", color="#1D4ED8")
    _label(ax, (4.6, 3.55), "x = ?", color="#DC2626", size=14)
    ax.set_xlim(-2.2, 9.8)
    ax.set_ylim(-1.6, 7.2)
    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    img1 = _save_geo_image("vgeo01", bgr, None, 201)
    vd1 = VisualData(
        visual_type="geometry",
        seen_summary="B açısı dik, AB=6 cm ve BC=8 cm olan ABC dik üçgeni; AC kenarı soruluyor.",
        geometry=[
            GeometryElement(id="v_A", kind="vertex", label="A", confidence=1.0),
            GeometryElement(id="v_B", kind="vertex", label="B", confidence=1.0),
            GeometryElement(id="v_C", kind="vertex", label="C", confidence=1.0),
            GeometryElement(id="rt_B", kind="right_angle", label="∠B", value=90.0, unit="deg", refs=["A", "B", "C"], confidence=1.0),
            GeometryElement(id="side_AB", kind="length", label="AB", value=6.0, unit="cm", refs=["A", "B"], confidence=1.0),
            GeometryElement(id="side_BC", kind="length", label="BC", value=8.0, unit="cm", refs=["B", "C"], confidence=1.0),
            GeometryElement(id="side_AC", kind="side", label="AC", refs=["A", "C"], confidence=1.0),
        ],
        scale_reliable=True,
        confidence=1.0,
    )
    fp1 = FormalProblem(
        kind="solve_equation",
        checkable=True,
        sympy_exprs=["x**2 = 6**2 + 8**2"],
        variables=["x"],
        expected_unit="cm",
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vgeo01",
        "category": "geometry",
        "visual_type": "geometry",
        "subject": "math",
        "topic": "Pisagor teoremi",
        "difficulty": "easy",
        "lang": "tr",
        "image": img1,
        "handdrawn": False,
        "latex": r"\text{Şekildeki } ABC \text{ dik üçgeninde } m(\widehat{B}) = 90^\circ,\ |AB| = 6\text{ cm},\ |BC| = 8\text{ cm olduğuna göre } |AC| \text{ kaç cm'dir?}",
        "plain_text": q1,
        "gold_visual_data": vd1.model_dump(),
        "answer": {"value": ans1, "expr": None, "unit": "cm", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp1.model_dump(),
    })

    # ------------------------------------------------------------------
    # vgeo02: Isosceles triangle angle sum (NOT TO SCALE, augmented light, TR)
    # Drawn deliberately lopsided (AB visually longer than AC, angle A ~65 deg though labeled 40 deg)
    # ------------------------------------------------------------------
    ans2 = float(sp.solve(sp.Eq(40 + 2 * x, 180), x)[0])
    q2 = "Şekildeki ABC üçgeninde |AB| = |AC| ve m(∠A) = 40° olduğuna göre m(∠B) açısı kaç derecedir?"
    fig, ax = _new_geo_figure(q2, "2", not_to_scale=True)
    # Deliberately non-proportional coordinates!
    B, C, A = (0.0, 0.0), (8.2, 0.0), (5.3, 5.2)
    for p, q in [(A, B), (B, C), (C, A)]:
        _draw_segment(ax, p, q)
    _draw_equal_mark(ax, A, B, count=2)
    _draw_equal_mark(ax, A, C, count=2)
    la = _draw_angle_arc(ax, A, B, C, radius=1.05, color="#1D4ED8")
    lb = _draw_angle_arc(ax, B, C, A, radius=1.15, color="#DC2626")
    _label(ax, (A[0], A[1] + 0.5), "A")
    _label(ax, (-0.45, -0.4), "B")
    _label(ax, (8.65, -0.4), "C")
    _label(ax, (la[0] - 0.15, la[1] - 0.15), "40°", color="#1D4ED8")
    _label(ax, (lb[0] + 0.25, lb[1] + 0.05), "x", color="#DC2626", size=14)
    ax.set_xlim(-1.4, 9.6)
    ax.set_ylim(-1.2, 6.4)
    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    img2 = _save_geo_image("vgeo02", bgr, "light", 202)
    vd2 = VisualData(
        visual_type="geometry",
        seen_summary="Ölçekli olmayan ABC ikizkenar üçgeni; AB ve AC üzerinde çift eşitlik çizgisi, ∠A = 40°.",
        geometry=[
            GeometryElement(id="eq_AB_AC", kind="equal_mark", label="|AB|=|AC|", refs=["AB", "AC"], confidence=1.0),
            GeometryElement(id="angle_A", kind="angle", label="∠A", value=40.0, unit="deg", refs=["B", "A", "C"], confidence=1.0),
            GeometryElement(id="angle_B", kind="angle", label="∠B", refs=["A", "B", "C"], confidence=1.0),
        ],
        scale_reliable=False,
        confidence=1.0,
    )
    fp2 = FormalProblem(
        kind="solve_equation",
        checkable=True,
        sympy_exprs=["40 + 2*x = 180"],
        variables=["x"],
        expected_unit="deg",
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vgeo02",
        "category": "geometry",
        "visual_type": "geometry",
        "subject": "math",
        "topic": "ikizkenar üçgende açılar",
        "difficulty": "easy",
        "lang": "tr",
        "image": img2,
        "handdrawn": False,
        "latex": r"\text{Şekildeki } ABC \text{ üçgeninde } |AB| = |AC| \text{ ve } m(\widehat{A}) = 40^\circ \text{ olduğuna göre } m(\widehat{B}) \text{ kaç derecedir?}",
        "plain_text": q2,
        "gold_visual_data": vd2.model_dump(),
        "answer": {"value": ans2, "expr": None, "unit": "deg", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp2.model_dump(),
    })

    # ------------------------------------------------------------------
    # vgeo03: Similar triangles with DE || BC (clean, proportional, TR)
    # AD=4, DB=6, DE=5 => BC = 5 * (4+6)/4 = 12.5
    # ------------------------------------------------------------------
    ans3 = float(sp.solve(sp.Eq(sp.Rational(4, 4 + 6), 5 / x), x)[0])
    q3 = "Şekildeki ABC üçgeninde DE ∥ BC, |AD| = 4 cm, |DB| = 6 cm ve |DE| = 5 cm olduğuna göre |BC| uzunluğu kaç cm'dir?"
    fig, ax = _new_geo_figure(q3, "3")
    B, C, A = (0.0, 0.0), (10.0, 0.0), (3.5, 7.0)
    ratio = 4.0 / 10.0
    D = (A[0] + ratio * (B[0] - A[0]), A[1] + ratio * (B[1] - A[1]))
    E = (A[0] + ratio * (C[0] - A[0]), A[1] + ratio * (C[1] - A[1]))
    for p, q in [(A, B), (B, C), (C, A), (D, E)]:
        _draw_segment(ax, p, q)
    _draw_parallel_mark(ax, D, E, count=1, t_pos=0.68)
    _draw_parallel_mark(ax, B, C, count=1, t_pos=0.68)
    _label(ax, (A[0], A[1] + 0.45), "A")
    _label(ax, (-0.45, -0.35), "B")
    _label(ax, (10.45, -0.35), "C")
    _label(ax, (D[0] - 0.5, D[1] + 0.15), "D")
    _label(ax, (E[0] + 0.5, E[1] + 0.15), "E")
    _label(ax, (0.5 * (A[0] + D[0]) - 0.95, 0.5 * (A[1] + D[1]) + 0.1), "4 cm", color="#1D4ED8")
    _label(ax, (0.5 * (D[0] + B[0]) - 1.0, 0.5 * (D[1] + B[1]) + 0.1), "6 cm", color="#1D4ED8")
    _label(ax, (0.5 * (D[0] + E[0]) - 0.3, D[1] + 0.42), "5 cm", color="#0F766E")
    _label(ax, (5.0, -0.65), "x = ?", color="#DC2626", size=14)
    ax.set_xlim(-1.8, 11.4)
    ax.set_ylim(-1.4, 8.0)
    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    img3 = _save_geo_image("vgeo03", bgr, None, 203)
    vd3 = VisualData(
        visual_type="geometry",
        seen_summary="DE || BC paralel işaretli ABC üçgeni; AD=4 cm, DB=6 cm, DE=5 cm, BC soruluyor.",
        geometry=[
            GeometryElement(id="par_DE_BC", kind="parallel_mark", label="DE ∥ BC", refs=["DE", "BC"], confidence=1.0),
            GeometryElement(id="side_AD", kind="length", label="AD", value=4.0, unit="cm", refs=["A", "D"], confidence=1.0),
            GeometryElement(id="side_DB", kind="length", label="DB", value=6.0, unit="cm", refs=["D", "B"], confidence=1.0),
            GeometryElement(id="side_DE", kind="length", label="DE", value=5.0, unit="cm", refs=["D", "E"], confidence=1.0),
            GeometryElement(id="side_BC", kind="side", label="BC", refs=["B", "C"], confidence=1.0),
        ],
        scale_reliable=True,
        confidence=1.0,
    )
    fp3 = FormalProblem(
        kind="solve_equation",
        checkable=True,
        sympy_exprs=["4 / (4 + 6) = 5 / x"],
        variables=["x"],
        expected_unit="cm",
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vgeo03",
        "category": "geometry",
        "visual_type": "geometry",
        "subject": "math",
        "topic": "üçgenlerde benzerlik (Thales)",
        "difficulty": "medium",
        "lang": "tr",
        "image": img3,
        "handdrawn": False,
        "latex": r"\text{Şekildeki } ABC \text{ üçgeninde } DE \parallel BC,\ |AD|=4\text{ cm},\ |DB|=6\text{ cm},\ |DE|=5\text{ cm olduğuna göre } |BC| \text{ kaç cm'dir?}",
        "plain_text": q3,
        "gold_visual_data": vd3.model_dump(),
        "answer": {"value": ans3, "expr": None, "unit": "cm", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp3.model_dump(),
    })

    # ------------------------------------------------------------------
    # vgeo04: Triangle area with altitude (BLOTTED side BC = 14 cm, clean, TR)
    # ------------------------------------------------------------------
    ans4 = float(sp.Rational(1, 2) * 14 * 9)
    q4 = "Şekildeki ABC üçgeninde AH ⊥ BC ve |AH| = 9 cm olduğuna göre ABC üçgeninin alanı kaç cm²'dir?"
    fig, ax = _new_geo_figure(q4, "4")
    B, C, A, H = (0.0, 0.0), (14.0, 0.0), (5.0, 9.0), (5.0, 0.0)
    for p, q in [(A, B), (B, C), (C, A)]:
        _draw_segment(ax, p, q)
    _draw_segment(ax, A, H, ls="--", color="#0369A1", lw=2.0)
    _draw_right_angle(ax, H, A, C, size=0.7)
    _label(ax, (5.0, 9.55), "A")
    _label(ax, (-0.55, -0.45), "B")
    _label(ax, (14.55, -0.45), "C")
    _label(ax, (5.0, -0.6), "H")
    _label(ax, (3.65, 4.6), "9 cm", color="#0369A1")
    # Dimension arrow for BC below the base
    ax.annotate("", xy=(0.0, -1.65), xytext=(14.0, -1.65), arrowprops={"arrowstyle": "<->", "color": "#1D4ED8", "lw": 1.6})
    bc_artist = _label(ax, (7.0, -2.25), "14 cm", color="#1D4ED8", size=14)
    ax.set_xlim(-1.5, 15.6)
    ax.set_ylim(-3.2, 10.4)
    blot_box4 = _text_bbox_px(fig, bc_artist, pad=5)
    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    img4 = _save_geo_image("vgeo04", bgr, None, 204, blot_bbox=blot_box4)
    vd4 = VisualData(
        visual_type="geometry",
        seen_summary="AH ⊥ BC yüksekliği 9 cm olan ABC üçgeni; BC taban uzunluğu etiketi lekeli.",
        geometry=[
            GeometryElement(id="rt_H", kind="right_angle", label="∠AHC", value=90.0, unit="deg", refs=["A", "H", "C"], confidence=1.0),
            GeometryElement(id="side_AH", kind="length", label="AH", value=9.0, unit="cm", refs=["A", "H"], confidence=1.0),
            GeometryElement(id="side_BC", kind="length", label="BC", value=14.0, unit="cm", refs=["B", "C"], confidence=0.0),
        ],
        unreadable=[
            Unreadable(
                id="side_BC",
                description="BC taban uzunluğu etiketi mürekkep lekesi nedeniyle okunamıyor.",
                location_hint="BC tabanının altındaki uzunluk etiketi",
            )
        ],
        scale_reliable=True,
        confidence=0.65,
    )
    fp4 = FormalProblem(
        kind="evaluate",
        checkable=True,
        target_expr="14 * 9 / 2",
        expected_unit="cm**2",
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vgeo04",
        "category": "geometry",
        "visual_type": "geometry",
        "subject": "math",
        "topic": "üçgende alan",
        "difficulty": "easy",
        "lang": "tr",
        "image": img4,
        "handdrawn": False,
        "latex": r"\text{Şekildeki } ABC \text{ üçgeninde } AH \perp BC \text{ ve } |AH| = 9\text{ cm olduğuna göre } A(ABC) \text{ kaç cm}^2\text{'dir?}",
        "plain_text": q4,
        "gold_visual_data": vd4.model_dump(),
        "answer": {"value": ans4, "expr": None, "unit": "cm**2", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": ["side_BC"],
        "formal": fp4.model_dump(),
    })

    # ------------------------------------------------------------------
    # vgeo05: Hand-drawn right triangle (HANDDRAWN + NOT TO SCALE + augmented medium, TR)
    # KL = 5 cm, KM = 13 cm => LM = 12 cm; drawn with nearly equal legs!
    # ------------------------------------------------------------------
    ans5 = float(sp.sqrt(sp.Integer(13) ** 2 - sp.Integer(5) ** 2))
    q5 = "KLM dik üçgeninde L açısı 90°, |KL| = 5 cm ve |KM| = 13 cm olduğuna göre |LM| kenarı kaç cm'dir?"
    fig, ax = _new_geo_figure(q5, "5", handdrawn=True, not_to_scale=True)
    rng5 = np.random.default_rng(205)
    # Deliberately equal-looking legs (6.2 and 6.4) though true lengths are 5 and 12!
    L, M, K = (0.0, 0.0), (6.4, 0.0), (0.0, 6.2)
    for p, q in [(K, L), (L, M), (M, K)]:
        _draw_segment(ax, p, q, color="#1E293B", lw=2.6, wobbly=True, rng=rng5)
    _draw_right_angle(ax, L, K, M, size=0.65, wobbly=True, rng=rng5)
    _label(ax, (-0.5, 6.5), "K", handdrawn=True, size=16)
    _label(ax, (-0.5, -0.45), "L", handdrawn=True, size=16)
    _label(ax, (6.85, -0.45), "M", handdrawn=True, size=16)
    _label(ax, (-1.15, 3.1), "5 cm", handdrawn=True, size=16, color="#1D4ED8")
    _label(ax, (4.1, 3.65), "13 cm", handdrawn=True, size=16, color="#1D4ED8")
    _label(ax, (3.2, -0.75), "x = ?", handdrawn=True, size=17, color="#B91C1C")
    ax.set_xlim(-2.2, 8.2)
    ax.set_ylim(-1.6, 7.4)
    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    img5 = _save_geo_image("vgeo05", bgr, "medium", 205)
    vd5 = VisualData(
        visual_type="geometry",
        seen_summary="El çizimi ve ölçekli olmayan KLM dik üçgeni; ∠L=90°, KL=5 cm, KM=13 cm, LM soruluyor.",
        geometry=[
            GeometryElement(id="rt_L", kind="right_angle", label="∠L", value=90.0, unit="deg", refs=["K", "L", "M"], confidence=1.0),
            GeometryElement(id="side_KL", kind="length", label="KL", value=5.0, unit="cm", refs=["K", "L"], confidence=1.0),
            GeometryElement(id="side_KM", kind="length", label="KM", value=13.0, unit="cm", refs=["K", "M"], confidence=1.0),
            GeometryElement(id="side_LM", kind="side", label="LM", refs=["L", "M"], confidence=1.0),
        ],
        scale_reliable=False,
        confidence=1.0,
    )
    fp5 = FormalProblem(
        kind="solve_equation",
        checkable=True,
        sympy_exprs=["5**2 + x**2 = 13**2"],
        variables=["x"],
        expected_unit="cm",
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vgeo05",
        "category": "geometry",
        "visual_type": "geometry",
        "subject": "math",
        "topic": "dik üçgende Pisagor (el çizimi)",
        "difficulty": "easy",
        "lang": "tr",
        "image": img5,
        "handdrawn": True,
        "latex": r"\text{KLM dik üçgeninde } m(\widehat{L}) = 90^\circ,\ |KL|=5\text{ cm},\ |KM|=13\text{ cm olduğuna göre } |LM| \text{ kaç cm'dir?}",
        "plain_text": q5,
        "gold_visual_data": vd5.model_dump(),
        "answer": {"value": ans5, "expr": None, "unit": "cm", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp5.model_dump(),
    })

    # ------------------------------------------------------------------
    # vgeo06: Trapezoid area (clean, proportional, TR)
    # AB=13, DC=7, h=6 => area = (13+7)*6/2 = 60
    # ------------------------------------------------------------------
    ans6 = float(sp.Rational(13 + 7, 2) * 6)
    q6 = "Şekildeki ABCD yamuğunda DC ∥ AB, |DC| = 7 cm, |AB| = 13 cm ve yükseklik |DH| = 6 cm olduğuna göre yamuğun alanı kaç cm²'dir?"
    fig, ax = _new_geo_figure(q6, "6")
    A, B, C, D, H = (0.0, 0.0), (13.0, 0.0), (10.5, 6.0), (3.5, 6.0), (3.5, 0.0)
    for p, q in [(A, B), (B, C), (C, D), (D, A)]:
        _draw_segment(ax, p, q)
    _draw_segment(ax, D, H, ls="--", color="#0369A1", lw=2.0)
    _draw_right_angle(ax, H, D, B, size=0.6)
    _draw_parallel_mark(ax, D, C, count=1, t_pos=0.65)
    _draw_parallel_mark(ax, A, B, count=1, t_pos=0.65)
    _label(ax, (-0.45, -0.4), "A")
    _label(ax, (13.45, -0.4), "B")
    _label(ax, (10.9, 6.4), "C")
    _label(ax, (3.2, 6.45), "D")
    _label(ax, (3.5, -0.5), "H")
    _label(ax, (7.0, 6.55), "7 cm", color="#1D4ED8")
    _label(ax, (6.5, -0.75), "13 cm", color="#1D4ED8")
    _label(ax, (4.45, 3.0), "6 cm", color="#0369A1")
    ax.set_xlim(-1.4, 14.4)
    ax.set_ylim(-1.5, 7.4)
    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    img6 = _save_geo_image("vgeo06", bgr, None, 206)
    vd6 = VisualData(
        visual_type="geometry",
        seen_summary="DC || AB yamuğu; üst taban 7 cm, alt taban 13 cm, yükseklik DH=6 cm (dik açı işaretli).",
        geometry=[
            GeometryElement(id="par_DC_AB", kind="parallel_mark", label="DC ∥ AB", refs=["DC", "AB"], confidence=1.0),
            GeometryElement(id="rt_H", kind="right_angle", label="∠DHB", value=90.0, unit="deg", refs=["D", "H", "B"], confidence=1.0),
            GeometryElement(id="side_DC", kind="length", label="DC", value=7.0, unit="cm", refs=["D", "C"], confidence=1.0),
            GeometryElement(id="side_AB", kind="length", label="AB", value=13.0, unit="cm", refs=["A", "B"], confidence=1.0),
            GeometryElement(id="side_DH", kind="length", label="DH", value=6.0, unit="cm", refs=["D", "H"], confidence=1.0),
        ],
        scale_reliable=True,
        confidence=1.0,
    )
    fp6 = FormalProblem(
        kind="evaluate",
        checkable=True,
        target_expr="(13 + 7) * 6 / 2",
        expected_unit="cm**2",
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vgeo06",
        "category": "geometry",
        "visual_type": "geometry",
        "subject": "math",
        "topic": "yamuğun alanı",
        "difficulty": "easy",
        "lang": "tr",
        "image": img6,
        "handdrawn": False,
        "latex": r"\text{Şekildeki } ABCD \text{ yamuğunda } DC \parallel AB,\ |DC|=7\text{ cm},\ |AB|=13\text{ cm},\ |DH|=6\text{ cm olduğuna göre alan kaç cm}^2\text{'dir?}",
        "plain_text": q6,
        "gold_visual_data": vd6.model_dump(),
        "answer": {"value": ans6, "expr": None, "unit": "cm**2", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp6.model_dump(),
    })

    # ------------------------------------------------------------------
    # vgeo07: Parallelogram consecutive angles (augmented light, proportional, TR)
    # ------------------------------------------------------------------
    ans7 = float(sp.solve(sp.Eq(68 + x, 180), x)[0])
    q7 = "Şekildeki ABCD paralelkenarında m(∠A) = 68° olduğuna göre m(∠B) açısı kaç derecedir?"
    fig, ax = _new_geo_figure(q7, "7")
    rad68 = math.radians(68.0)
    side_ad = 5.5
    A = (0.0, 0.0)
    B = (9.0, 0.0)
    D = (side_ad * math.cos(rad68), side_ad * math.sin(rad68))
    C = (B[0] + D[0], B[1] + D[1])
    for p, q in [(A, B), (B, C), (C, D), (D, A)]:
        _draw_segment(ax, p, q)
    _draw_parallel_mark(ax, A, B, count=1, t_pos=0.52)
    _draw_parallel_mark(ax, D, C, count=1, t_pos=0.52)
    _draw_parallel_mark(ax, A, D, count=2, t_pos=0.52)
    _draw_parallel_mark(ax, B, C, count=2, t_pos=0.52)
    la = _draw_angle_arc(ax, A, B, D, radius=1.1, color="#1D4ED8")
    lb = _draw_angle_arc(ax, B, C, A, radius=1.1, color="#DC2626")
    _label(ax, (-0.45, -0.4), "A")
    _label(ax, (9.45, -0.4), "B")
    _label(ax, (C[0] + 0.45, C[1] + 0.35), "C")
    _label(ax, (D[0] - 0.45, D[1] + 0.35), "D")
    _label(ax, (la[0] + 0.15, la[1]), "68°", color="#1D4ED8")
    _label(ax, (lb[0] - 0.1, lb[1] + 0.1), "x", color="#DC2626", size=14)
    ax.set_xlim(-1.5, 12.2)
    ax.set_ylim(-1.2, 6.2)
    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    img7 = _save_geo_image("vgeo07", bgr, "light", 207)
    vd7 = VisualData(
        visual_type="geometry",
        seen_summary="Karşılıklı kenarları paralel işaretli ABCD paralelkenarı; ∠A = 68°, ∠B soruluyor.",
        geometry=[
            GeometryElement(id="par_AB_DC", kind="parallel_mark", label="AB ∥ DC", refs=["AB", "DC"], confidence=1.0),
            GeometryElement(id="par_AD_BC", kind="parallel_mark", label="AD ∥ BC", refs=["AD", "BC"], confidence=1.0),
            GeometryElement(id="angle_A", kind="angle", label="∠A", value=68.0, unit="deg", refs=["D", "A", "B"], confidence=1.0),
            GeometryElement(id="angle_B", kind="angle", label="∠B", refs=["A", "B", "C"], confidence=1.0),
        ],
        scale_reliable=True,
        confidence=1.0,
    )
    fp7 = FormalProblem(
        kind="solve_equation",
        checkable=True,
        sympy_exprs=["68 + x = 180"],
        variables=["x"],
        expected_unit="deg",
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vgeo07",
        "category": "geometry",
        "visual_type": "geometry",
        "subject": "math",
        "topic": "paralelkenarda açılar",
        "difficulty": "easy",
        "lang": "tr",
        "image": img7,
        "handdrawn": False,
        "latex": r"\text{Şekildeki } ABCD \text{ paralelkenarında } m(\widehat{A}) = 68^\circ \text{ olduğuna göre } m(\widehat{B}) \text{ kaç derecedir?}",
        "plain_text": q7,
        "gold_visual_data": vd7.model_dump(),
        "answer": {"value": ans7, "expr": None, "unit": "deg", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp7.model_dump(),
    })

    # ------------------------------------------------------------------
    # vgeo08: Circle inscribed angle vs central angle (clean, proportional, TR)
    # Central angle AOB = 116 deg => inscribed angle ACB = 58 deg
    # ------------------------------------------------------------------
    ans8 = float(sp.Rational(116, 2))
    q8 = "O merkezli çemberde merkez açı m(∠AOB) = 116° olduğuna göre aynı yayı gören çevre açı m(∠ACB) kaç derecedir?"
    fig, ax = _new_geo_figure(q8, "8")
    O = (0.0, 0.0)
    R = 4.2
    _draw_circle(ax, O, R)
    angA, angB, angC = math.radians(-148), math.radians(-32), math.radians(102)
    A = (R * math.cos(angA), R * math.sin(angA))
    B = (R * math.cos(angB), R * math.sin(angB))
    C = (R * math.cos(angC), R * math.sin(angC))
    for p, q in [(O, A), (O, B), (C, A), (C, B)]:
        _draw_segment(ax, p, q, color="#1E293B" if p == C else "#0369A1")
    ax.scatter([O[0], A[0], B[0], C[0]], [O[1], A[1], B[1], C[1]], color="#1E293B", s=35, zorder=5)
    lo = _draw_angle_arc(ax, O, A, B, radius=1.0, color="#0369A1")
    lc = _draw_angle_arc(ax, C, A, B, radius=1.1, color="#DC2626")
    _label(ax, (0.35, 0.35), "O")
    _label(ax, (A[0] - 0.45, A[1] - 0.35), "A")
    _label(ax, (B[0] + 0.45, B[1] - 0.35), "B")
    _label(ax, (C[0] - 0.2, C[1] + 0.5), "C")
    _label(ax, (lo[0], lo[1] - 0.15), "116°", color="#0369A1")
    _label(ax, (lc[0], lc[1] - 0.1), "x", color="#DC2626", size=14)
    ax.set_xlim(-5.5, 5.5)
    ax.set_ylim(-5.2, 5.2)
    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    img8 = _save_geo_image("vgeo08", bgr, None, 208)
    vd8 = VisualData(
        visual_type="geometry",
        seen_summary="O merkezli çemberde merkez açı ∠AOB = 116° ve aynı AB yayını gören çevre açı ∠ACB = x.",
        geometry=[
            GeometryElement(id="circle_O", kind="circle", label="O merkezli çember", refs=["O"], confidence=1.0),
            GeometryElement(id="angle_AOB", kind="angle", label="∠AOB", value=116.0, unit="deg", refs=["A", "O", "B"], confidence=1.0),
            GeometryElement(id="angle_ACB", kind="angle", label="∠ACB", refs=["A", "C", "B"], confidence=1.0),
        ],
        scale_reliable=True,
        confidence=1.0,
    )
    fp8 = FormalProblem(
        kind="evaluate",
        checkable=True,
        target_expr="116 / 2",
        expected_unit="deg",
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vgeo08",
        "category": "geometry",
        "visual_type": "geometry",
        "subject": "math",
        "topic": "çemberde merkez ve çevre açı",
        "difficulty": "easy",
        "lang": "tr",
        "image": img8,
        "handdrawn": False,
        "latex": r"\text{O merkezli çemberde } m(\widehat{AOB}) = 116^\circ \text{ olduğuna göre } m(\widehat{ACB}) \text{ kaç derecedir?}",
        "plain_text": q8,
        "gold_visual_data": vd8.model_dump(),
        "answer": {"value": ans8, "expr": None, "unit": "deg", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp8.model_dump(),
    })

    # ------------------------------------------------------------------
    # vgeo09: Circle tangent + radius right angle (NOT TO SCALE, augmented medium, TR)
    # OT = 7 cm, PT = 24 cm => OP = 25 cm; drawn with OT=3.5, PT=6.0 (non-proportional!)
    # ------------------------------------------------------------------
    ans9 = float(sp.sqrt(sp.Integer(7) ** 2 + sp.Integer(24) ** 2))
    q9 = "Şekildeki O merkezli çembere PT doğrusu T noktasında teğettir. Yarıçap |OT| = 7 cm ve |PT| = 24 cm olduğuna göre |OP| uzunluğu kaç cm'dir?"
    fig, ax = _new_geo_figure(q9, "9", not_to_scale=True)
    O = (0.0, 0.0)
    R = 3.5  # Deliberately large relative to PT=6.0 so ratio is 3.5:6 instead of 7:24!
    T = (0.0, R)
    P = (6.2, R)
    _draw_circle(ax, O, R)
    _draw_segment(ax, O, T, color="#0369A1")
    _draw_segment(ax, (-2.0, R), (7.3, R), color="#1E293B")
    _draw_segment(ax, O, P, color="#DC2626", ls="--")
    _draw_right_angle(ax, T, O, P, size=0.55)
    ax.scatter([O[0], T[0], P[0]], [O[1], T[1], P[1]], color="#1E293B", s=38, zorder=5)
    _label(ax, (-0.45, -0.35), "O")
    _label(ax, (0.0, R + 0.5), "T")
    _label(ax, (P[0] + 0.45, R + 0.4), "P")
    _label(ax, (-0.9, 1.75), "7 cm", color="#0369A1")
    _label(ax, (3.1, R + 0.52), "24 cm", color="#1D4ED8")
    _label(ax, (4.35, 1.25), "x = ?", color="#DC2626", size=14)
    ax.set_xlim(-4.5, 8.2)
    ax.set_ylim(-4.3, 4.9)
    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    img9 = _save_geo_image("vgeo09", bgr, "medium", 209)
    vd9 = VisualData(
        visual_type="geometry",
        seen_summary="Ölçekli olmayan O merkezli çember ve T noktasındaki PT teğeti; OT ⊥ PT, OT=7 cm, PT=24 cm, OP soruluyor.",
        geometry=[
            GeometryElement(id="circle_O", kind="circle", label="O merkezli çember", refs=["O"], confidence=1.0),
            GeometryElement(id="rt_T", kind="right_angle", label="∠OTP", value=90.0, unit="deg", refs=["O", "T", "P"], confidence=1.0),
            GeometryElement(id="side_OT", kind="length", label="OT", value=7.0, unit="cm", refs=["O", "T"], confidence=1.0),
            GeometryElement(id="side_PT", kind="length", label="PT", value=24.0, unit="cm", refs=["P", "T"], confidence=1.0),
            GeometryElement(id="side_OP", kind="side", label="OP", refs=["O", "P"], confidence=1.0),
        ],
        scale_reliable=False,
        confidence=1.0,
    )
    fp9 = FormalProblem(
        kind="solve_equation",
        checkable=True,
        sympy_exprs=["x**2 = 7**2 + 24**2"],
        variables=["x"],
        expected_unit="cm",
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vgeo09",
        "category": "geometry",
        "visual_type": "geometry",
        "subject": "math",
        "topic": "çemberde teğet-yarıçap dikliği",
        "difficulty": "medium",
        "lang": "tr",
        "image": img9,
        "handdrawn": False,
        "latex": r"\text{O merkezli çembere } PT \text{ doğrusu } T \text{ noktasında teğettir. } |OT|=7\text{ cm},\ |PT|=24\text{ cm ise } |OP| \text{ kaç cm'dir?}",
        "plain_text": q9,
        "gold_visual_data": vd9.model_dump(),
        "answer": {"value": ans9, "expr": None, "unit": "cm", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp9.model_dump(),
    })

    # ------------------------------------------------------------------
    # vgeo10: Parallel lines with transversal (BLOTTED angle = 64 deg, clean, TR)
    # ------------------------------------------------------------------
    ans10 = float(sp.solve(sp.Eq(64 + x, 180), x)[0])
    q10 = "Şekilde d₁ ∥ d₂ paralel doğrularını kesen t doğrusu verilmiştir. Verilen açıya göre x açısı kaç derecedir?"
    fig, ax = _new_geo_figure(q10, "10")
    # Parallel horizontal lines y=4 and y=0, transversal at 64 deg
    _draw_segment(ax, (-1.0, 4.0), (11.0, 4.0), lw=2.4)
    _draw_segment(ax, (-1.0, 0.0), (11.0, 0.0), lw=2.4)
    _draw_parallel_mark(ax, (-1.0, 4.0), (11.0, 4.0), count=1, t_pos=0.18)
    _draw_parallel_mark(ax, (-1.0, 0.0), (11.0, 0.0), count=1, t_pos=0.18)
    # Transversal passing through (4, 0) and (4 + 4/tan(64), 4)
    dx_tr = 4.0 / math.tan(math.radians(64.0))
    P1 = (4.0, 0.0)
    P2 = (4.0 + dx_tr, 4.0)
    T_bot = (4.0 - 1.5 / math.tan(math.radians(64.0)), -1.5)
    T_top = (4.0 + 5.5 / math.tan(math.radians(64.0)), 5.5)
    _draw_segment(ax, T_bot, T_top, color="#0369A1", lw=2.2)
    # Interior angles on the right side of transversal: at P1 it's 64 deg, at P2 it's 116 deg (x)
    l1 = _draw_angle_arc(ax, P1, (11.0, 0.0), P2, radius=1.15, color="#1D4ED8")
    l2 = _draw_angle_arc(ax, P2, P1, (11.0, 4.0), radius=1.15, color="#DC2626")
    _label(ax, (10.5, 4.45), "d₁", color="#1E293B")
    _label(ax, (10.5, 0.45), "d₂", color="#1E293B")
    _label(ax, (T_top[0] + 0.45, T_top[1] - 0.2), "t", color="#0369A1")
    ang1_artist = _label(ax, (l1[0] + 0.4, l1[1] + 0.15), "64°", color="#1D4ED8", size=14)
    _label(ax, (l2[0] + 0.35, l2[1] - 0.1), "x", color="#DC2626", size=15)
    ax.set_xlim(-1.6, 11.8)
    ax.set_ylim(-2.0, 6.2)
    blot_box10 = _text_bbox_px(fig, ang1_artist, pad=5)
    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    img10 = _save_geo_image("vgeo10", bgr, None, 210, blot_bbox=blot_box10)
    vd10 = VisualData(
        visual_type="geometry",
        seen_summary="d1 || d2 paralel doğruları ve kesen t doğrusu; karşı durumlu iç açılardan biri lekeli, diğeri x.",
        geometry=[
            GeometryElement(id="par_d1_d2", kind="parallel_mark", label="d1 ∥ d2", refs=["d1", "d2"], confidence=1.0),
            GeometryElement(id="angle_1", kind="angle", label="iç açı 1", value=64.0, unit="deg", refs=["d2", "t"], confidence=0.0),
            GeometryElement(id="angle_x", kind="angle", label="x", refs=["d1", "t"], confidence=1.0),
        ],
        unreadable=[
            Unreadable(
                id="angle_1",
                description="d2 ile t arasındaki iç açı ölçüsü mürekkep lekesi nedeniyle okunamıyor.",
                location_hint="d2 doğrusu üzerindeki açı etiketi",
            )
        ],
        scale_reliable=True,
        confidence=0.6,
    )
    fp10 = FormalProblem(
        kind="solve_equation",
        checkable=True,
        sympy_exprs=["64 + x = 180"],
        variables=["x"],
        expected_unit="deg",
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vgeo10",
        "category": "geometry",
        "visual_type": "geometry",
        "subject": "math",
        "topic": "paralel doğrular ve kesen",
        "difficulty": "medium",
        "lang": "tr",
        "image": img10,
        "handdrawn": False,
        "latex": r"\text{Şekilde } d_1 \parallel d_2 \text{ paralel doğrularını kesen } t \text{ doğrusu verilmiştir. } x \text{ kaç derecedir?}",
        "plain_text": q10,
        "gold_visual_data": vd10.model_dump(),
        "answer": {"value": ans10, "expr": None, "unit": "deg", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": ["angle_1"],
        "formal": fp10.model_dump(),
    })

    # ------------------------------------------------------------------
    # vgeo11: Triangle congruence SAS (NOT TO SCALE, augmented light, TR)
    # ABC ≅ DEF: AB=DE=8, BC=EF=11, ∠B=∠E=55° => AC = DF => 3x - 2 = 13 => x = 5
    # ------------------------------------------------------------------
    ans11 = float(sp.solve(sp.Eq(3 * x - 2, 13), x)[0])
    q11 = "Şekildeki ABC ve DEF üçgenlerinde |AB| = |DE| = 8 cm, |BC| = |EF| = 11 cm ve m(∠B) = m(∠E) = 55°'dir. |AC| = (3x − 2) cm ve |DF| = 13 cm olduğuna göre x kaçtır?"
    fig, ax = _new_geo_figure(q11, "11", not_to_scale=True)
    # Draw two triangles with slightly different visual sizes to emphasize non-proportional drawing
    B1, C1, A1 = (0.0, 0.0), (5.2, 0.0), (2.2, 3.8)
    E2, F2, D2 = (7.2, 0.2), (11.6, 0.2), (9.0, 3.4)
    for tri in [(A1, B1, C1), (D2, E2, F2)]:
        _draw_segment(ax, tri[0], tri[1])
        _draw_segment(ax, tri[1], tri[2])
        _draw_segment(ax, tri[2], tri[0])
    _draw_equal_mark(ax, A1, B1, count=1)
    _draw_equal_mark(ax, D2, E2, count=1)
    _draw_equal_mark(ax, B1, C1, count=2, color="#0284C7")
    _draw_equal_mark(ax, E2, F2, count=2, color="#0284C7")
    lb1 = _draw_angle_arc(ax, B1, C1, A1, radius=0.9, color="#0F766E")
    le2 = _draw_angle_arc(ax, E2, F2, D2, radius=0.85, color="#0F766E")
    _label(ax, (A1[0], A1[1] + 0.4), "A")
    _label(ax, (B1[0] - 0.4, B1[1] - 0.35), "B")
    _label(ax, (C1[0] + 0.4, C1[1] - 0.35), "C")
    _label(ax, (D2[0], D2[1] + 0.4), "D")
    _label(ax, (E2[0] - 0.4, E2[1] - 0.35), "E")
    _label(ax, (F2[0] + 0.4, F2[1] - 0.35), "F")
    _label(ax, (0.55, 2.2), "8 cm", color="#DC2626", size=12)
    _label(ax, (2.6, -0.55), "11 cm", color="#0284C7", size=12)
    _label(ax, (4.55, 2.25), "3x − 2", color="#1D4ED8", size=12.5)
    _label(ax, (lb1[0] + 0.1, lb1[1] + 0.05), "55°", color="#0F766E", size=11.5)
    _label(ax, (7.45, 2.1), "8 cm", color="#DC2626", size=12)
    _label(ax, (9.4, -0.35), "11 cm", color="#0284C7", size=12)
    _label(ax, (11.15, 2.1), "13 cm", color="#1D4ED8", size=12.5)
    _label(ax, (le2[0] + 0.1, le2[1] + 0.05), "55°", color="#0F766E", size=11.5)
    ax.set_xlim(-1.2, 12.8)
    ax.set_ylim(-1.2, 4.9)
    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    img11 = _save_geo_image("vgeo11", bgr, "light", 211)
    vd11 = VisualData(
        visual_type="geometry",
        seen_summary="Ölçekli olmayan iki üçgen (ABC ve DEF); KAK eşliği (8 cm, 55°, 11 cm) ile AC=3x-2 ve DF=13 cm.",
        geometry=[
            GeometryElement(id="eq_AB_DE", kind="equal_mark", label="AB=DE", value=8.0, unit="cm", refs=["AB", "DE"], confidence=1.0),
            GeometryElement(id="eq_BC_EF", kind="equal_mark", label="BC=EF", value=11.0, unit="cm", refs=["BC", "EF"], confidence=1.0),
            GeometryElement(id="angle_B", kind="angle", label="∠B", value=55.0, unit="deg", refs=["A", "B", "C"], confidence=1.0),
            GeometryElement(id="angle_E", kind="angle", label="∠E", value=55.0, unit="deg", refs=["D", "E", "F"], confidence=1.0),
            GeometryElement(id="side_DF", kind="length", label="DF", value=13.0, unit="cm", refs=["D", "F"], confidence=1.0),
            GeometryElement(id="side_AC", kind="side", label="3x - 2", refs=["A", "C"], confidence=1.0),
        ],
        scale_reliable=False,
        confidence=1.0,
    )
    fp11 = FormalProblem(
        kind="solve_equation",
        checkable=True,
        sympy_exprs=["3*x - 2 = 13"],
        variables=["x"],
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vgeo11",
        "category": "geometry",
        "visual_type": "geometry",
        "subject": "math",
        "topic": "üçgenlerde eşlik (KAK)",
        "difficulty": "medium",
        "lang": "tr",
        "image": img11,
        "handdrawn": False,
        "latex": r"\text{Şekildeki } ABC \text{ ve } DEF \text{ üçgenlerinde } |AB|=|DE|=8\text{ cm},\ |BC|=|EF|=11\text{ cm},\ m(\widehat{B})=m(\widehat{E})=55^\circ,\ |AC|=3x-2,\ |DF|=13 \text{ ise } x \text{ kaçtır?}",
        "plain_text": q11,
        "gold_visual_data": vd11.model_dump(),
        "answer": {"value": ans11, "expr": None, "unit": "", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp11.model_dump(),
    })

    # ------------------------------------------------------------------
    # vgeo12: Hand-drawn circle chord + perpendicular from center (HANDDRAWN + augmented medium, TR)
    # Chord AB = 16 cm, OH = 6 cm, OH ⊥ AB => AH = 8 cm => r = OA = sqrt(8^2 + 6^2) = 10 cm
    # ------------------------------------------------------------------
    ans12 = float(sp.sqrt((sp.Integer(16) / 2) ** 2 + sp.Integer(6) ** 2))
    q12 = "O merkezli çemberde AB kirişinin uzunluğu 16 cm ve merkezden kirişe indirilen dikme |OH| = 6 cm'dir. Çemberin yarıçapı r kaç cm'dir?"
    fig, ax = _new_geo_figure(q12, "12", handdrawn=True)
    rng12 = np.random.default_rng(212)
    O = (0.0, 0.0)
    R = 5.0  # Scale 1 unit = 2 cm => OH=3.0, AH=4.0, R=5.0 (proportional!)
    A = (-4.0, -3.0)
    B = (4.0, -3.0)
    H = (0.0, -3.0)
    _draw_circle(ax, O, R, wobbly=True, rng=rng12, lw=2.6)
    _draw_segment(ax, A, B, lw=2.5, wobbly=True, rng=rng12)
    _draw_segment(ax, O, H, lw=2.2, color="#0369A1", ls="--", wobbly=True, rng=rng12)
    _draw_segment(ax, O, A, lw=2.4, color="#B91C1C", wobbly=True, rng=rng12)
    _draw_right_angle(ax, H, O, B, size=0.55, wobbly=True, rng=rng12)
    _draw_equal_mark(ax, A, H, count=1, size=0.28)
    _draw_equal_mark(ax, H, B, count=1, size=0.28)
    ax.scatter([O[0]], [O[1]], color="#1E293B", s=45, zorder=5)
    _label(ax, (0.35, 0.45), "O", handdrawn=True, size=16)
    _label(ax, (-4.55, -3.3), "A", handdrawn=True, size=16)
    _label(ax, (4.55, -3.3), "B", handdrawn=True, size=16)
    _label(ax, (0.0, -3.6), "H", handdrawn=True, size=15)
    _label(ax, (0.85, -1.5), "6 cm", handdrawn=True, size=16, color="#0369A1")
    _label(ax, (-2.55, -1.0), "r = ?", handdrawn=True, size=17, color="#B91C1C")
    _label(ax, (0.0, -4.35), "|AB| = 16 cm", handdrawn=True, size=16, color="#1D4ED8")
    ax.set_xlim(-6.2, 6.2)
    ax.set_ylim(-5.6, 5.6)
    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    img12 = _save_geo_image("vgeo12", bgr, "medium", 212)
    vd12 = VisualData(
        visual_type="geometry",
        seen_summary="El çizimi O merkezli çemberde |AB|=16 cm kirişi, OH ⊥ AB (|OH|=6 cm), AH=HB eşitlik işaretli; yarıçap r soruluyor.",
        geometry=[
            GeometryElement(id="circle_O", kind="circle", label="O merkezli çember", refs=["O"], confidence=1.0),
            GeometryElement(id="rt_H", kind="right_angle", label="∠OHB", value=90.0, unit="deg", refs=["O", "H", "B"], confidence=1.0),
            GeometryElement(id="eq_AH_HB", kind="equal_mark", label="AH=HB", refs=["AH", "HB"], confidence=1.0),
            GeometryElement(id="chord_AB", kind="length", label="AB", value=16.0, unit="cm", refs=["A", "B"], confidence=1.0),
            GeometryElement(id="side_OH", kind="length", label="OH", value=6.0, unit="cm", refs=["O", "H"], confidence=1.0),
            GeometryElement(id="radius_OA", kind="side", label="r", refs=["O", "A"], confidence=1.0),
        ],
        scale_reliable=True,
        confidence=1.0,
    )
    fp12 = FormalProblem(
        kind="solve_equation",
        checkable=True,
        sympy_exprs=["r**2 = (16/2)**2 + 6**2"],
        variables=["r"],
        expected_unit="cm",
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vgeo12",
        "category": "geometry",
        "visual_type": "geometry",
        "subject": "math",
        "topic": "çemberde kiriş ve dikme (el çizimi)",
        "difficulty": "medium",
        "lang": "tr",
        "image": img12,
        "handdrawn": True,
        "latex": r"\text{O merkezli çemberde } |AB| = 16\text{ cm},\ OH \perp AB \text{ ve } |OH| = 6\text{ cm olduğuna göre yarıçap } r \text{ kaç cm'dir?}",
        "plain_text": q12,
        "gold_visual_data": vd12.model_dump(),
        "answer": {"value": ans12, "expr": None, "unit": "cm", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp12.model_dump(),
    })

    return items


def validate_and_write(items: list[dict[str, Any]]) -> None:
    assert len(items) == 12, f"Expected 12 geometry items, got {len(items)}"
    not_to_scale_cnt = sum(1 for it in items if it["gold_visual_data"]["scale_reliable"] is False)
    handdrawn_cnt = sum(1 for it in items if it["handdrawn"] is True)
    assert not_to_scale_cnt >= 3, f"Need >=3 not-to-scale geometry items, got {not_to_scale_cnt}"
    assert handdrawn_cnt == 2, f"Need 2 handdrawn geometry items, got {handdrawn_cnt}"

    for item in items:
        vd = VisualData.model_validate(item["gold_visual_data"])
        FormalProblem.model_validate(item["formal"])
        img_path = EVALS_DIR / item["image"]
        assert img_path.exists(), f"Missing image {img_path}"
        img = cv2.imread(str(img_path))
        assert img is not None, f"Unreadable image {img_path}"
        if item["expected_unreadable"]:
            u_ids = {u.id for u in vd.unreadable}
            g_ids = {g.id for g in vd.geometry}
            for eid in item["expected_unreadable"]:
                assert eid in u_ids and eid in g_ids, f"Blotted id {eid} missing in {item['id']}"

    DATASET_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(DATASET_PATH, "w", encoding="utf-8") as f:
        yaml.safe_dump(items, f, allow_unicode=True, sort_keys=False, width=120)
    print(f"[visual_geometry] Wrote {len(items)} validated items to {DATASET_PATH} (not_to_scale={not_to_scale_cnt}, handdrawn={handdrawn_cnt})")


if __name__ == "__main__":
    validate_and_write(build_items())
