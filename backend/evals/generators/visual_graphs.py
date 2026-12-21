"""Generator for visual/graph golden dataset (vg01..vg12).

Run from backend/:
    .\\.venv\\Scripts\\python -m evals.generators.visual_graphs
"""
from __future__ import annotations

import sys
import textwrap
from pathlib import Path
from typing import Any

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pint
import sympy as sp
import yaml

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.schemas.formal import FormalProblem  # noqa: E402
from app.schemas.visual import (  # noqa: E402
    Axis,
    PointOrCurve,
    ReadValue,
    Tick,
    Unreadable,
    VisualData,
)
from evals.generators.augment import augment, blot  # noqa: E402

EVALS_DIR = BACKEND_DIR / "evals"
DATASET_PATH = EVALS_DIR / "datasets" / "visual" / "graph.yaml"
IMAGES_DIR = EVALS_DIR / "images" / "visual"

UREG = pint.UnitRegistry()

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "axes.edgecolor": "#222222",
    "axes.linewidth": 1.3,
    "mathtext.fontset": "dejavusans",
})


def _fig_to_bgr(fig: plt.Figure) -> np.ndarray:
    fig.canvas.draw()
    w, h = fig.canvas.get_width_height()
    rgba = np.frombuffer(fig.canvas.buffer_rgba(), dtype=np.uint8).reshape(h, w, 4)
    return cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGR)


def _new_exam_figure(question_text: str, q_num: str, figsize: tuple[float, float] = (10.5, 8.2), dpi: int = 120):
    fig = plt.figure(figsize=figsize, dpi=dpi, facecolor="#FDFDFB")
    # Reserve top region for wrapped question text
    wrapped = textwrap.fill(question_text, width=78)
    n_lines = wrapped.count("\n") + 1
    top_margin = max(0.74, 0.88 - 0.042 * n_lines)
    ax = fig.add_axes([0.11, 0.10, 0.83, top_margin - 0.14])
    ax.set_facecolor("#FFFFFF")
    # Header banner line
    fig.text(
        0.06, 0.945, f"{q_num}.",
        fontsize=15, fontweight="bold", color="#1A365D", va="top", ha="left",
    )
    fig.text(
        0.11, 0.945, wrapped,
        fontsize=13.5, color="#1A1A1A", va="top", ha="left", linespacing=1.38,
    )
    return fig, ax


def _extract_axes_px(
    fig: plt.Figure,
    ax: plt.Axes,
    x_ticks: list[float],
    y_ticks: list[float],
) -> tuple[dict[str, list[list[float]]], list[Tick], list[Tick]]:
    fig.canvas.draw()
    _, h = fig.canvas.get_width_height()
    y_ref = float(y_ticks[0])
    x_ref = float(x_ticks[0])
    x_pairs: list[list[float]] = []
    x_tick_objs: list[Tick] = []
    for vx in x_ticks:
        px, _ = ax.transData.transform((float(vx), y_ref))
        px_r = round(float(px), 2)
        x_pairs.append([float(vx), px_r])
        x_tick_objs.append(Tick(value=float(vx), pixel=px_r))
    y_pairs: list[list[float]] = []
    y_tick_objs: list[Tick] = []
    for vy in y_ticks:
        _, py = ax.transData.transform((x_ref, float(vy)))
        py_img = round(float(h) - float(py), 2)
        y_pairs.append([float(vy), py_img])
        y_tick_objs.append(Tick(value=float(vy), pixel=py_img))
    return {"x": x_pairs, "y": y_pairs}, x_tick_objs, y_tick_objs


def _text_bbox_px(fig: plt.Figure, artist: Any, pad: int = 5) -> tuple[int, int, int, int]:
    fig.canvas.draw()
    _, h = fig.canvas.get_width_height()
    renderer = fig.canvas.get_renderer()
    bb = artist.get_window_extent(renderer=renderer)
    x0 = int(bb.x0) - pad
    x1 = int(bb.x1) + pad
    y0 = int(h - bb.y1) - pad
    y1 = int(h - bb.y0) + pad
    # Make square-ish so rotated ellipse covers the entire label reliably
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    half = max((x1 - x0) // 2, (y1 - y0) // 2) + 4
    return (cx - half, cy - half, cx + half, cy + half)


def _save_graph_images(
    item_id: str,
    bgr_clean: np.ndarray,
    aug_strength: str | None,
    seed: int,
    blot_bbox: tuple[int, int, int, int] | None = None,
) -> tuple[str, str | None]:
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    img_work = bgr_clean.copy()
    if blot_bbox is not None:
        img_work = blot(img_work, blot_bbox, seed=seed + 500)
    if aug_strength is not None:
        clean_path = IMAGES_DIR / f"{item_id}_clean.png"
        cv2.imwrite(str(clean_path), img_work)
        img_aug = augment(img_work, seed=seed, strength=aug_strength)
        main_path = IMAGES_DIR / f"{item_id}.png"
        cv2.imwrite(str(main_path), img_aug)
        return f"images/visual/{item_id}.png", "clean"
    else:
        main_path = IMAGES_DIR / f"{item_id}.png"
        cv2.imwrite(str(main_path), img_work)
        return f"images/visual/{item_id}.png", None


def _style_cartesian(ax: plt.Axes, xlim: tuple[float, float], ylim: tuple[float, float],
                     xticks: list[float], yticks: list[float], xlabel: str = "x", ylabel: str = "y") -> None:
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    ax.set_xticks(xticks)
    ax.set_yticks(yticks)
    ax.grid(True, which="major", linestyle="--", linewidth=0.7, color="#CBD5E1", alpha=0.9)
    ax.axhline(0, color="#1E293B", linewidth=1.6, zorder=2)
    ax.axvline(0, color="#1E293B", linewidth=1.6, zorder=2)
    ax.set_xlabel(xlabel, fontsize=13, fontweight="bold", labelpad=6)
    ax.set_ylabel(ylabel, fontsize=13, fontweight="bold", labelpad=6)
    ax.tick_params(labelsize=11.5)


def build_items() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    x = sp.Symbol("x", real=True)
    t = sp.Symbol("t", real=True)

    # ------------------------------------------------------------------
    # vg01: Linear function slope (clean, TR)
    # ------------------------------------------------------------------
    expr1 = sp.Rational(3, 2) * x - 3
    slope1 = float(sp.diff(expr1, x))
    q1 = "Şekilde grafiği verilen doğrusal f(x) fonksiyonunun eğimini bulunuz."
    fig, ax = _new_exam_figure(q1, "1")
    xs = np.linspace(-2, 6, 200)
    ys = np.array([float(expr1.subs(x, v)) for v in xs])
    xticks = [-2.0, -1.0, 0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    yticks = [-6.0, -4.0, -2.0, 0.0, 2.0, 4.0, 6.0]
    _style_cartesian(ax, (-2, 6), (-6, 6), xticks, yticks, "x", "y = f(x)")
    ax.plot(xs, ys, color="#1D4ED8", linewidth=2.6, label="y = f(x)", zorder=4)
    pts = [(0.0, -3.0), (2.0, 0.0), (4.0, 3.0)]
    for px_v, py_v in pts:
        ax.scatter([px_v], [py_v], color="#DC2626", s=55, zorder=5)
        ax.annotate(f"({int(px_v)}, {int(py_v)})", (px_v, py_v), textcoords="offset points",
                    xytext=(8, -14 if py_v <= 0 else 8), fontsize=11, fontweight="bold", color="#991B1B")
    ax.legend(loc="upper left", fontsize=11.5, frameon=True)
    axes_px, xt_obj, yt_obj = _extract_axes_px(fig, ax, xticks, yticks)
    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    img_rel, px_img = _save_graph_images("vg01", bgr, None, 101)
    vd1 = VisualData(
        visual_type="function_graph",
        seen_summary="Koordinat düzleminde (0, -3), (2, 0) ve (4, 3) noktalarından geçen doğrusal f(x) grafiği.",
        axes=[
            Axis(id="x_axis", name="x", label="x", scale="linear", min=-2.0, max=6.0, ticks=xt_obj, confidence=1.0),
            Axis(id="y_axis", name="y", label="y = f(x)", scale="linear", min=-6.0, max=6.0, ticks=yt_obj, confidence=1.0),
        ],
        points_and_curves=[
            PointOrCurve(id="curve_f", kind="curve", label="f(x)", equation_guess="3/2*x - 3", confidence=1.0),
            PointOrCurve(id="pt_y_int", kind="point", label="y-kesişimi", x=0.0, y=-3.0, confidence=1.0),
            PointOrCurve(id="pt_x_int", kind="point", label="x-kesişimi", x=2.0, y=0.0, confidence=1.0),
            PointOrCurve(id="pt_3", kind="point", label="(4, 3)", x=4.0, y=3.0, confidence=1.0),
        ],
        scale_reliable=True,
        confidence=1.0,
    )
    fp1 = FormalProblem(
        kind="evaluate",
        checkable=True,
        target_expr="(3 - (-3)) / (4 - 0)",
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vg01",
        "category": "graph",
        "visual_type": "function_graph",
        "subject": "math",
        "topic": "doğrusal fonksiyon eğimi",
        "difficulty": "easy",
        "lang": "tr",
        "image": img_rel,
        "handdrawn": False,
        "latex": r"\text{Şekilde grafiği verilen doğrusal } f(x) \text{ fonksiyonunun eğimini bulunuz.}",
        "plain_text": q1,
        "gold_visual_data": vd1.model_dump(),
        "gold_axes_px": axes_px,
        "answer": {"value": slope1, "expr": None, "unit": "", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp1.model_dump(),
    })

    # ------------------------------------------------------------------
    # vg02: Parabola roots (augmented light, TR)
    # ------------------------------------------------------------------
    expr2 = x**2 - 4 * x - 5
    roots2 = sorted([float(r) for r in sp.solve(expr2, x)])
    q2 = "Grafiği verilen y = f(x) parabolünün köklerini (x-eksenini kestiği noktaların apsislerini) bulunuz."
    fig, ax = _new_exam_figure(q2, "2")
    xs = np.linspace(-2.5, 6.5, 300)
    ys = np.array([float(expr2.subs(x, v)) for v in xs])
    xticks = [-3.0, -2.0, -1.0, 0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0]
    yticks = [-10.0, -8.0, -6.0, -4.0, -2.0, 0.0, 2.0, 4.0, 6.0, 8.0]
    _style_cartesian(ax, (-3, 7), (-10, 8), xticks, yticks, "x", "y")
    ax.plot(xs, ys, color="#0F766E", linewidth=2.6, label="y = f(x)", zorder=4)
    ax.scatter([-1, 5, 2, 0], [0, 0, -9, -5], color="#DC2626", s=50, zorder=5)
    ax.annotate("(-1, 0)", (-1, 0), xytext=(-26, 10), textcoords="offset points", fontsize=10.5, fontweight="bold")
    ax.annotate("(5, 0)", (5, 0), xytext=(8, 10), textcoords="offset points", fontsize=10.5, fontweight="bold")
    ax.annotate("T(2, -9)", (2, -9), xytext=(10, -4), textcoords="offset points", fontsize=10.5, color="#334155")
    ax.legend(loc="upper center", fontsize=11.5)
    axes_px, xt_obj, yt_obj = _extract_axes_px(fig, ax, xticks, yticks)
    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    img_rel, px_img = _save_graph_images("vg02", bgr, "light", 102)
    vd2 = VisualData(
        visual_type="function_graph",
        seen_summary="x-eksenini (-1, 0) ve (5, 0) noktalarında kesen, tepe noktası T(2, -9) olan parabol grafiği.",
        axes=[
            Axis(id="x_axis", name="x", label="x", scale="linear", min=-3.0, max=7.0, ticks=xt_obj, confidence=1.0),
            Axis(id="y_axis", name="y", label="y", scale="linear", min=-10.0, max=8.0, ticks=yt_obj, confidence=1.0),
        ],
        points_and_curves=[
            PointOrCurve(id="curve_parabola", kind="curve", label="f(x)", equation_guess="x**2 - 4*x - 5", confidence=1.0),
            PointOrCurve(id="root_1", kind="point", label="kök 1", x=-1.0, y=0.0, confidence=1.0),
            PointOrCurve(id="root_2", kind="point", label="kök 2", x=5.0, y=0.0, confidence=1.0),
            PointOrCurve(id="vertex", kind="point", label="T", x=2.0, y=-9.0, confidence=1.0),
        ],
        scale_reliable=True,
        confidence=1.0,
    )
    fp2 = FormalProblem(
        kind="solve_equation",
        checkable=True,
        sympy_exprs=["x**2 - 4*x - 5 = 0"],
        variables=["x"],
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vg02",
        "category": "graph",
        "visual_type": "function_graph",
        "subject": "math",
        "topic": "parabol kökleri",
        "difficulty": "easy",
        "lang": "tr",
        "image": img_rel,
        "handdrawn": False,
        "latex": r"\text{Grafiği verilen } y = f(x) \text{ parabolünün köklerini (x-eksenini kestiği noktaların apsislerini) bulunuz.}",
        "plain_text": q2,
        "gold_visual_data": vd2.model_dump(),
        "gold_axes_px": axes_px,
        "gold_axes_px_image": px_img,
        "answer": {"value": roots2, "expr": None, "unit": "", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp2.model_dump(),
    })

    # ------------------------------------------------------------------
    # vg03: Area under piecewise linear function (clean, TR)
    # ------------------------------------------------------------------
    px3 = np.array([0.0, 2.0, 6.0, 8.0])
    py3 = np.array([0.0, 4.0, 4.0, 0.0])
    area3 = float(np.trapezoid(py3, px3))
    q3 = "Şekildeki y = f(x) grafiği ile x-ekseni arasında [0, 8] aralığında kalan boyalı bölgenin alanını hesaplayınız."
    fig, ax = _new_exam_figure(q3, "3")
    xticks = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0]
    yticks = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    _style_cartesian(ax, (-0.5, 8.8), (-0.5, 5.2), xticks, yticks, "x", "y = f(x)")
    ax.plot(px3, py3, color="#1D4ED8", linewidth=2.6, zorder=4)
    ax.fill_between(px3, py3, 0, color="#93C5FD", alpha=0.45, zorder=3)
    ax.scatter(px3, py3, color="#1E3A8A", s=45, zorder=5)
    for xv, yv in zip(px3, py3):
        if yv > 0:
            ax.vlines(xv, 0, yv, colors="#64748B", linestyles=":", linewidth=1.2)
    axes_px, xt_obj, yt_obj = _extract_axes_px(fig, ax, xticks, yticks)
    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    img_rel, _ = _save_graph_images("vg03", bgr, None, 103)
    vd3 = VisualData(
        visual_type="function_graph",
        seen_summary="(0,0)-(2,4)-(6,4)-(8,0) köşeli yamuk biçimindeki parçalı doğrusal f(x) grafiği ve altındaki boyalı alan.",
        axes=[
            Axis(id="x_axis", name="x", label="x", scale="linear", min=-0.5, max=8.8, ticks=xt_obj, confidence=1.0),
            Axis(id="y_axis", name="y", label="y = f(x)", scale="linear", min=-0.5, max=5.2, ticks=yt_obj, confidence=1.0),
        ],
        points_and_curves=[
            PointOrCurve(id="seg_1", kind="segment", label="(0,0)-(2,4)", x=2.0, y=4.0, confidence=1.0),
            PointOrCurve(id="seg_2", kind="segment", label="(2,4)-(6,4)", x=6.0, y=4.0, confidence=1.0),
            PointOrCurve(id="seg_3", kind="segment", label="(6,4)-(8,0)", x=8.0, y=0.0, confidence=1.0),
        ],
        scale_reliable=True,
        confidence=1.0,
    )
    fp3 = FormalProblem(
        kind="evaluate",
        checkable=True,
        target_expr="(8 + 4) * 4 / 2",
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vg03",
        "category": "graph",
        "visual_type": "function_graph",
        "subject": "math",
        "topic": "grafik altında kalan alan",
        "difficulty": "easy",
        "lang": "tr",
        "image": img_rel,
        "handdrawn": False,
        "latex": r"\text{Şekildeki } y = f(x) \text{ grafiği ile x-ekseni arasında } [0, 8] \text{ aralığında kalan boyalı bölgenin alanını hesaplayınız.}",
        "plain_text": q3,
        "gold_visual_data": vd3.model_dump(),
        "gold_axes_px": axes_px,
        "answer": {"value": area3, "expr": None, "unit": "", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp3.model_dump(),
    })

    # ------------------------------------------------------------------
    # vg04: Intersection of two lines (augmented medium, TR)
    # ------------------------------------------------------------------
    f4 = x + 1
    g4 = -2 * x + 7
    sol4 = sp.solve([sp.Eq(sp.Symbol("y"), f4), sp.Eq(sp.Symbol("y"), g4)], [x, sp.Symbol("y")])
    ix4, iy4 = float(sol4[x]), float(sol4[sp.Symbol("y")])
    q4 = "Grafikte verilen f(x) ve g(x) doğrularının kesişim noktasının y koordinatını (ordinatını) bulunuz."
    fig, ax = _new_exam_figure(q4, "4")
    xs = np.linspace(-1, 5, 200)
    xticks = [-1.0, 0.0, 1.0, 2.0, 3.0, 4.0, 5.0]
    yticks = [-2.0, 0.0, 2.0, 4.0, 6.0, 8.0]
    _style_cartesian(ax, (-1, 5), (-2, 8), xticks, yticks, "x", "y")
    ax.plot(xs, xs + 1, color="#1D4ED8", linewidth=2.5, label="f(x)", zorder=4)
    ax.plot(xs, -2 * xs + 7, color="#D97706", linewidth=2.5, label="g(x)", zorder=4)
    ax.scatter([0, 0, 3.5, -1, ix4], [1, 7, 0, 0, iy4], color="#1E293B", s=45, zorder=5)
    ax.scatter([ix4], [iy4], color="#DC2626", s=65, zorder=6)
    ax.annotate("(0, 1)", (0, 1), xytext=(-40, 4), textcoords="offset points", fontsize=10.5)
    ax.annotate("(0, 7)", (0, 7), xytext=(8, 2), textcoords="offset points", fontsize=10.5)
    ax.annotate("(3.5, 0)", (3.5, 0), xytext=(4, 8), textcoords="offset points", fontsize=10.5)
    ax.annotate("K", (ix4, iy4), xytext=(10, 4), textcoords="offset points", fontsize=12, fontweight="bold", color="#DC2626")
    ax.legend(loc="upper right", fontsize=11.5)
    axes_px, xt_obj, yt_obj = _extract_axes_px(fig, ax, xticks, yticks)
    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    img_rel, px_img = _save_graph_images("vg04", bgr, "medium", 104)
    vd4 = VisualData(
        visual_type="function_graph",
        seen_summary="f(x) = x + 1 ve g(x) = -2x + 7 doğrularının K(2, 3) noktasında kesişim grafiği.",
        axes=[
            Axis(id="x_axis", name="x", label="x", scale="linear", min=-1.0, max=5.0, ticks=xt_obj, confidence=1.0),
            Axis(id="y_axis", name="y", label="y", scale="linear", min=-2.0, max=8.0, ticks=yt_obj, confidence=1.0),
        ],
        points_and_curves=[
            PointOrCurve(id="line_f", kind="curve", label="f(x)", equation_guess="x + 1", confidence=1.0),
            PointOrCurve(id="line_g", kind="curve", label="g(x)", equation_guess="-2*x + 7", confidence=1.0),
            PointOrCurve(id="pt_K", kind="intersection", label="K", x=ix4, y=iy4, confidence=1.0),
        ],
        scale_reliable=True,
        confidence=1.0,
    )
    fp4 = FormalProblem(
        kind="system",
        checkable=True,
        sympy_exprs=["y = x + 1", "y = -2*x + 7"],
        variables=["x", "y"],
        target_expr="y",
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vg04",
        "category": "graph",
        "visual_type": "function_graph",
        "subject": "math",
        "topic": "doğruların kesişimi",
        "difficulty": "medium",
        "lang": "tr",
        "image": img_rel,
        "handdrawn": False,
        "latex": r"\text{Grafikte verilen } f(x) \text{ ve } g(x) \text{ doğrularının kesişim noktasının y koordinatını (ordinatını) bulunuz.}",
        "plain_text": q4,
        "gold_visual_data": vd4.model_dump(),
        "gold_axes_px": axes_px,
        "gold_axes_px_image": px_img,
        "answer": {"value": iy4, "expr": None, "unit": "", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp4.model_dump(),
    })

    # ------------------------------------------------------------------
    # vg05: Position-time (x-t) graph -> velocity = slope (clean, TR)
    # ------------------------------------------------------------------
    v5_q = ((20 * UREG.meter) - (4 * UREG.meter)) / (4 * UREG.second)
    v5 = float(v5_q.to("m/s").magnitude)
    q5 = "Konum-zaman (x-t) grafiği verilen hareketlinin 0–4 s aralığındaki sabit hızını (m/s) bulunuz."
    fig, ax = _new_exam_figure(q5, "5")
    t5 = np.array([0.0, 4.0, 8.0])
    x5 = np.array([4.0, 20.0, 20.0])
    xticks = [0.0, 2.0, 4.0, 6.0, 8.0]
    yticks = [0.0, 4.0, 8.0, 12.0, 16.0, 20.0, 24.0]
    _style_cartesian(ax, (0, 8.5), (0, 24), xticks, yticks, "Zaman, t (s)", "Konum, x (m)")
    ax.plot(t5, x5, color="#0369A1", linewidth=2.8, zorder=4)
    ax.scatter(t5, x5, color="#DC2626", s=55, zorder=5)
    ax.vlines(4.0, 0, 20.0, colors="#64748B", linestyles="--", linewidth=1.2)
    ax.hlines(20.0, 0, 4.0, colors="#64748B", linestyles="--", linewidth=1.2)
    axes_px, xt_obj, yt_obj = _extract_axes_px(fig, ax, xticks, yticks)
    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    img_rel, _ = _save_graph_images("vg05", bgr, None, 105)
    vd5 = VisualData(
        visual_type="motion_graph",
        seen_summary="0-4 s aralığında x=4 m'den x=20 m'ye doğrusal artan, 4-8 s aralığında x=20 m'de sabit kalan konum-zaman grafiği.",
        axes=[
            Axis(id="x_axis", name="x", label="Zaman, t", unit="s", scale="linear", min=0.0, max=8.5, ticks=xt_obj, confidence=1.0),
            Axis(id="y_axis", name="y", label="Konum, x", unit="m", scale="linear", min=0.0, max=24.0, ticks=yt_obj, confidence=1.0),
        ],
        points_and_curves=[
            PointOrCurve(id="pt_t0", kind="point", label="t=0", x=0.0, y=4.0, confidence=1.0),
            PointOrCurve(id="pt_t4", kind="point", label="t=4", x=4.0, y=20.0, confidence=1.0),
            PointOrCurve(id="pt_t8", kind="point", label="t=8", x=8.0, y=20.0, confidence=1.0),
        ],
        scale_reliable=True,
        confidence=1.0,
    )
    fp5 = FormalProblem(
        kind="numeric_with_units",
        checkable=True,
        quantities={"x0": "4 m", "x1": "20 m", "dt": "4 s"},
        target_expr="(x1 - x0) / dt",
        expected_unit="m/s",
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vg05",
        "category": "graph",
        "visual_type": "motion_graph",
        "subject": "physics",
        "topic": "konum-zaman grafiğinden hız",
        "difficulty": "easy",
        "lang": "tr",
        "image": img_rel,
        "handdrawn": False,
        "latex": r"\text{Konum-zaman (}x\text{-}t\text{) grafiği verilen hareketlinin } 0\text{--}4\text{ s aralığındaki sabit hızını (m/s) bulunuz.}",
        "plain_text": q5,
        "gold_visual_data": vd5.model_dump(),
        "gold_axes_px": axes_px,
        "answer": {"value": v5, "expr": None, "unit": "m/s", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp5.model_dump(),
    })

    # ------------------------------------------------------------------
    # vg06: Velocity-time (v-t) graph -> displacement = area (BLOTTED tick label, clean, TR)
    # Only ticks 0 and 12 on y-axis so blotting "12" makes peak speed truly unreadable!
    # ------------------------------------------------------------------
    t6 = np.array([0.0, 4.0, 8.0])
    v6 = np.array([0.0, 12.0, 12.0])
    disp6 = float(np.trapezoid(v6, t6))
    q6 = "Hız-zaman (v-t) grafiği verilen hareketlinin 0–8 s aralığındaki toplam yer değiştirmesini (m) hesaplayınız."
    fig, ax = _new_exam_figure(q6, "6")
    xticks = [0.0, 4.0, 8.0]
    yticks = [0.0, 12.0]
    ax.set_xlim(0, 9.2)
    ax.set_ylim(0, 15.5)
    ax.set_xticks(xticks)
    ax.set_yticks(yticks)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.set_xlabel("Zaman, t (s)", fontsize=13, fontweight="bold", labelpad=6)
    ax.set_ylabel("Hız, v (m/s)", fontsize=13, fontweight="bold", labelpad=6)
    ax.tick_params(labelsize=12.5)
    ax.plot(t6, v6, color="#1D4ED8", linewidth=2.8, zorder=4)
    ax.fill_between(t6, v6, 0, color="#BFDBFE", alpha=0.45, zorder=2)
    ax.vlines([4.0, 8.0], 0, [12.0, 12.0], colors="#475569", linestyles="--", linewidth=1.3)
    ax.hlines(12.0, 0, 4.0, colors="#475569", linestyles="--", linewidth=1.3)
    ax.scatter([4.0, 8.0], [12.0, 12.0], color="#1E3A8A", s=45, zorder=5)
    axes_px, xt_obj, yt_obj = _extract_axes_px(fig, ax, xticks, yticks)
    # Find the exact y-tick label artist for "12" and compute blot bbox
    fig.canvas.draw()
    y_label_12 = ax.get_yticklabels()[1]
    blot_box6 = _text_bbox_px(fig, y_label_12, pad=4)
    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    img_rel, _ = _save_graph_images("vg06", bgr, None, 106, blot_bbox=blot_box6)
    vd6 = VisualData(
        visual_type="motion_graph",
        seen_summary="0-4 s aralığında düzgün hızlanıp 4-8 s aralığında sabit hızla giden hareketlinin v-t grafiği (maksimum hız etiketi lekeli).",
        axes=[
            Axis(id="x_axis", name="x", label="Zaman, t", unit="s", scale="linear", min=0.0, max=9.2, ticks=xt_obj, confidence=1.0),
            Axis(id="y_axis", name="y", label="Hız, v", unit="m/s", scale="linear", min=0.0, max=15.5, ticks=yt_obj, confidence=0.8),
        ],
        points_and_curves=[
            PointOrCurve(
                id="pt_peak_v",
                kind="point",
                label="sabit hız değeri",
                x=4.0,
                y=12.0,
                values=[ReadValue(id="y_tick_12", label="v_max", value=12.0, unit="m/s", confidence=0.0)],
                confidence=0.8,
            ),
            PointOrCurve(id="pt_end", kind="point", label="t=8", x=8.0, y=12.0, confidence=0.8),
        ],
        unreadable=[
            Unreadable(
                id="y_tick_12",
                description="Hız eksenindeki (y ekseni) maksimum hız değeri mürekkep lekesi nedeniyle okunamıyor.",
                location_hint="y ekseni üst işaret etiketi",
            )
        ],
        scale_reliable=True,
        confidence=0.6,
    )
    fp6 = FormalProblem(
        kind="numeric_with_units",
        checkable=True,
        quantities={"v_max": "12 m/s", "t1": "4 s", "t2": "8 s"},
        target_expr="0.5 * v_max * t1 + v_max * (t2 - t1)",
        expected_unit="m",
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vg06",
        "category": "graph",
        "visual_type": "motion_graph",
        "subject": "physics",
        "topic": "hız-zaman grafiğinden yer değiştirme",
        "difficulty": "medium",
        "lang": "tr",
        "image": img_rel,
        "handdrawn": False,
        "latex": r"\text{Hız-zaman (}v\text{-}t\text{) grafiği verilen hareketlinin } 0\text{--}8\text{ s aralığındaki toplam yer değiştirmesini (m) hesaplayınız.}",
        "plain_text": q6,
        "gold_visual_data": vd6.model_dump(),
        "gold_axes_px": axes_px,
        "answer": {"value": disp6, "expr": None, "unit": "m", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": ["y_tick_12"],
        "formal": fp6.model_dump(),
    })

    # ------------------------------------------------------------------
    # vg07: Velocity-time (v-t) graph -> acceleration = slope (augmented light, TR)
    # ------------------------------------------------------------------
    a7_q = ((5 * UREG("m/s")) - (20 * UREG("m/s"))) / (5 * UREG.second)
    a7 = float(a7_q.to("m/s**2").magnitude)
    q7 = "Hız-zaman (v-t) grafiği verilen aracın 0–5 s aralığındaki ivmesini (m/s²) bulunuz."
    fig, ax = _new_exam_figure(q7, "7")
    t7 = np.array([0.0, 5.0, 8.0])
    v7 = np.array([20.0, 5.0, 5.0])
    xticks = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0]
    yticks = [0.0, 5.0, 10.0, 15.0, 20.0, 25.0]
    _style_cartesian(ax, (0, 8.5), (0, 25), xticks, yticks, "Zaman, t (s)", "Hız, v (m/s)")
    ax.plot(t7, v7, color="#B91C1C", linewidth=2.8, zorder=4)
    ax.scatter(t7, v7, color="#1E293B", s=50, zorder=5)
    ax.vlines(5.0, 0, 5.0, colors="#64748B", linestyles="--", linewidth=1.2)
    axes_px, xt_obj, yt_obj = _extract_axes_px(fig, ax, xticks, yticks)
    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    img_rel, px_img = _save_graph_images("vg07", bgr, "light", 107)
    vd7 = VisualData(
        visual_type="motion_graph",
        seen_summary="0-5 s aralığında hızı 20 m/s'den 5 m/s'ye düzgün azalan, 5-8 s'de 5 m/s sabit hızla giden aracın v-t grafiği.",
        axes=[
            Axis(id="x_axis", name="x", label="Zaman, t", unit="s", scale="linear", min=0.0, max=8.5, ticks=xt_obj, confidence=1.0),
            Axis(id="y_axis", name="y", label="Hız, v", unit="m/s", scale="linear", min=0.0, max=25.0, ticks=yt_obj, confidence=1.0),
        ],
        points_and_curves=[
            PointOrCurve(id="pt_0", kind="point", label="t=0", x=0.0, y=20.0, confidence=1.0),
            PointOrCurve(id="pt_5", kind="point", label="t=5", x=5.0, y=5.0, confidence=1.0),
            PointOrCurve(id="pt_8", kind="point", label="t=8", x=8.0, y=5.0, confidence=1.0),
        ],
        scale_reliable=True,
        confidence=1.0,
    )
    fp7 = FormalProblem(
        kind="numeric_with_units",
        checkable=True,
        quantities={"v0": "20 m/s", "v1": "5 m/s", "dt": "5 s"},
        target_expr="(v1 - v0) / dt",
        expected_unit="m/s**2",
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vg07",
        "category": "graph",
        "visual_type": "motion_graph",
        "subject": "physics",
        "topic": "hız-zaman grafiğinden ivme",
        "difficulty": "easy",
        "lang": "tr",
        "image": img_rel,
        "handdrawn": False,
        "latex": r"\text{Hız-zaman (}v\text{-}t\text{) grafiği verilen aracın } 0\text{--}5\text{ s aralığındaki ivmesini (m/s}^2\text{) bulunuz.}",
        "plain_text": q7,
        "gold_visual_data": vd7.model_dump(),
        "gold_axes_px": axes_px,
        "gold_axes_px_image": px_img,
        "answer": {"value": a7, "expr": None, "unit": "m/s**2", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp7.model_dump(),
    })

    # ------------------------------------------------------------------
    # vg08: Velocity-time (v-t) signed displacement crossing zero (augmented medium, TR)
    # ------------------------------------------------------------------
    t8 = np.array([0.0, 3.0, 5.0])
    v8 = np.array([12.0, 0.0, -8.0])
    disp8 = float(np.trapezoid(v8, t8))
    q8 = "Hız-zaman (v-t) grafiği verilen hareketlinin 0–5 s aralığındaki net yer değiştirmesini (m) bulunuz."
    fig, ax = _new_exam_figure(q8, "8")
    xticks = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    yticks = [-10.0, -8.0, -4.0, 0.0, 4.0, 8.0, 12.0, 16.0]
    _style_cartesian(ax, (0, 6), (-10, 16), xticks, yticks, "Zaman, t (s)", "Hız, v (m/s)")
    ax.plot(t8, v8, color="#7C3AED", linewidth=2.8, zorder=4)
    ax.fill_between([0, 3], [12, 0], 0, color="#86EFAC", alpha=0.4, zorder=2)
    ax.fill_between([3, 5], [0, -8], 0, color="#FCA5A5", alpha=0.45, zorder=2)
    ax.scatter(t8, v8, color="#1E293B", s=50, zorder=5)
    ax.vlines(5.0, -8.0, 0.0, colors="#64748B", linestyles="--", linewidth=1.2)
    ax.hlines(-8.0, 0.0, 5.0, colors="#64748B", linestyles="--", linewidth=1.2)
    axes_px, xt_obj, yt_obj = _extract_axes_px(fig, ax, xticks, yticks)
    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    img_rel, px_img = _save_graph_images("vg08", bgr, "medium", 108)
    vd8 = VisualData(
        visual_type="motion_graph",
        seen_summary="(0, 12), (3, 0) ve (5, -8) noktalarından geçen v-t grafiği; pozitif ve negatif alanlı.",
        axes=[
            Axis(id="x_axis", name="x", label="Zaman, t", unit="s", scale="linear", min=0.0, max=6.0, ticks=xt_obj, confidence=1.0),
            Axis(id="y_axis", name="y", label="Hız, v", unit="m/s", scale="linear", min=-10.0, max=16.0, ticks=yt_obj, confidence=1.0),
        ],
        points_and_curves=[
            PointOrCurve(id="pt_0", kind="point", label="(0, 12)", x=0.0, y=12.0, confidence=1.0),
            PointOrCurve(id="pt_3", kind="point", label="(3, 0)", x=3.0, y=0.0, confidence=1.0),
            PointOrCurve(id="pt_5", kind="point", label="(5, -8)", x=5.0, y=-8.0, confidence=1.0),
        ],
        scale_reliable=True,
        confidence=1.0,
    )
    fp8 = FormalProblem(
        kind="numeric_with_units",
        checkable=True,
        quantities={"v0": "12 m/s", "t1": "3 s", "v2": "-8 m/s", "dt2": "2 s"},
        target_expr="0.5 * v0 * t1 + 0.5 * v2 * dt2",
        expected_unit="m",
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vg08",
        "category": "graph",
        "visual_type": "motion_graph",
        "subject": "physics",
        "topic": "işaretli yer değiştirme",
        "difficulty": "medium",
        "lang": "tr",
        "image": img_rel,
        "handdrawn": False,
        "latex": r"\text{Hız-zaman (}v\text{-}t\text{) grafiği verilen hareketlinin } 0\text{--}5\text{ s aralığındaki net yer değiştirmesini (m) bulunuz.}",
        "plain_text": q8,
        "gold_visual_data": vd8.model_dump(),
        "gold_axes_px": axes_px,
        "gold_axes_px_image": px_img,
        "answer": {"value": disp8, "expr": None, "unit": "m", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp8.model_dump(),
    })

    # ------------------------------------------------------------------
    # vg09: Histogram (clean, TR)
    # ------------------------------------------------------------------
    edges9 = [40.0, 50.0, 60.0, 70.0, 80.0, 90.0]
    counts9 = [4, 7, 11, 8, 5]
    ans9 = float(sum(c for e_low, c in zip(edges9[:-1], counts9) if e_low >= 60.0))
    q9 = "Bir sınıftaki öğrencilerin matematik sınavı puan dağılımı histogramla verilmiştir. 60 ve üzeri puan alan toplam öğrenci sayısını bulunuz."
    fig, ax = _new_exam_figure(q9, "9")
    centers9 = [0.5 * (edges9[i] + edges9[i + 1]) for i in range(len(counts9))]
    ax.bar(centers9, counts9, width=10.0, align="center", color="#3B82F6", edgecolor="#1E3A8A", linewidth=1.4, alpha=0.82, zorder=3)
    yticks = [0.0, 2.0, 4.0, 6.0, 8.0, 10.0, 12.0, 14.0]
    ax.set_xlim(35, 95)
    ax.set_ylim(0, 14)
    ax.set_xticks(edges9)
    ax.set_yticks(yticks)
    ax.grid(True, axis="y", linestyle="--", color="#CBD5E1", linewidth=0.8, zorder=0)
    ax.set_xlabel("Sınav Puanı", fontsize=13, fontweight="bold", labelpad=6)
    ax.set_ylabel("Öğrenci Sayısı", fontsize=13, fontweight="bold", labelpad=6)
    ax.tick_params(labelsize=11.5)
    for c_x, cnt in zip(centers9, counts9):
        ax.text(c_x, cnt + 0.35, str(cnt), ha="center", va="bottom", fontsize=11.5, fontweight="bold", color="#1E293B")
    axes_px, xt_obj, yt_obj = _extract_axes_px(fig, ax, edges9, yticks)
    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    img_rel, _ = _save_graph_images("vg09", bgr, None, 109)
    vd9 = VisualData(
        visual_type="statistics_chart",
        seen_summary="40-90 puan aralığında 5 sınıflı öğrenci sınav puanı histogramı; frekanslar 4, 7, 11, 8, 5.",
        axes=[
            Axis(id="x_axis", name="x", label="Sınav Puanı", scale="linear", min=35.0, max=95.0, ticks=xt_obj, confidence=1.0),
            Axis(id="y_axis", name="y", label="Öğrenci Sayısı", scale="linear", min=0.0, max=14.0, ticks=yt_obj, confidence=1.0),
        ],
        points_and_curves=[
            PointOrCurve(id=f"bar_{i+1}", kind="bar", label=f"{int(edges9[i])}-{int(edges9[i+1])}", x=centers9[i], y=float(cnt), confidence=1.0)
            for i, cnt in enumerate(counts9)
        ],
        scale_reliable=True,
        confidence=1.0,
    )
    fp9 = FormalProblem(
        kind="evaluate",
        checkable=True,
        target_expr="11 + 8 + 5",
        tolerance_rel=0.01,
    )
    items.append({
        "id": "vg09",
        "category": "graph",
        "visual_type": "statistics_chart",
        "subject": "math",
        "topic": "histogram okuma",
        "difficulty": "easy",
        "lang": "tr",
        "image": img_rel,
        "handdrawn": False,
        "latex": r"\text{Bir sınıftaki öğrencilerin matematik sınavı puan dağılımı histogramla verilmiştir. 60 ve üzeri puan alan toplam öğrenci sayısını bulunuz.}",
        "plain_text": q9,
        "gold_visual_data": vd9.model_dump(),
        "gold_axes_px": axes_px,
        "answer": {"value": ans9, "expr": None, "unit": "", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp9.model_dump(),
    })

    # ------------------------------------------------------------------
    # vg10: Box plot -> IQR = Q3 - Q1 (augmented light, TR)
    # Construct deterministic data with exact Q1=24, Median=32, Q3=46, min=14, max=58
    # ------------------------------------------------------------------
    data10 = np.array([14, 18, 22, 24, 26, 30, 32, 36, 42, 46, 50, 54, 58], dtype=float)
    q1_10, med_10, q3_10 = [float(v) for v in np.percentile(data10, [25, 50, 75])]
    iqr_10 = float(q3_10 - q1_10)
    q10 = "Aşağıdaki kutu grafiğinde (box plot) bir veri grubunun dağılımı verilmiştir. Veri grubunun çeyrekler açıklığını (IQR = Q3 − Q1) hesaplayınız."
    fig, ax = _new_exam_figure(q10, "10")
    xticks = [10.0, 20.0, 30.0, 40.0, 50.0, 60.0]
    yticks = [0.0, 1.0, 2.0]
    bp = ax.boxplot(
        data10,
        orientation="horizontal",
        positions=[1.0],
        widths=0.42,
        patch_artist=True,
        boxprops={"facecolor": "#DBEAFE", "edgecolor": "#1D4ED8", "linewidth": 2.0},
        medianprops={"color": "#DC2626", "linewidth": 2.5},
        whiskerprops={"color": "#1E293B", "linewidth": 1.8},
        capprops={"color": "#1E293B", "linewidth": 1.8},
    )
    ax.set_xlim(10, 64)
    ax.set_ylim(0, 2)
    ax.set_xticks(xticks)
    ax.set_xticks(np.arange(10, 65, 2), minor=True)
    ax.set_yticks(yticks)
    ax.set_yticklabels(["", "Veri", ""])
    ax.grid(True, axis="x", which="major", linestyle="-", color="#CBD5E1", linewidth=1.0)
    ax.grid(True, axis="x", which="minor", linestyle=":", color="#E2E8F0", linewidth=0.7)
    ax.set_xlabel("Değer", fontsize=13, fontweight="bold", labelpad=6)
    ax.tick_params(labelsize=11.5)
    # Mark Q1, Med, Q3 clearly above box using computed values
    for lbl, val, col in [
        (f"Min={int(data10.min())}", float(data10.min()), "#334155"),
        (f"Q1={int(q1_10)}", q1_10, "#1D4ED8"),
        (f"Ort={int(med_10)}", med_10, "#DC2626"),
        (f"Q3={int(q3_10)}", q3_10, "#1D4ED8"),
        (f"Max={int(data10.max())}", float(data10.max()), "#334155"),
    ]:
        ax.annotate(lbl, (val, 1.24 if "Q" in lbl or "Ort" in lbl else 0.72), ha="center",
                    va="bottom" if "Q" in lbl or "Ort" in lbl else "top", fontsize=10.5, fontweight="bold", color=col)
    axes_px, xt_obj, yt_obj = _extract_axes_px(fig, ax, xticks, yticks)
    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    img_rel, px_img = _save_graph_images("vg10", bgr, "light", 110)
    vd10 = VisualData(
        visual_type="statistics_chart",
        seen_summary="Min=14, Q1=24, medyan=32, Q3=46 ve Max=58 değerlerine sahip yatay kutu grafiği.",
        axes=[
            Axis(id="x_axis", name="x", label="Değer", scale="linear", min=10.0, max=64.0, ticks=xt_obj, confidence=1.0),
            Axis(id="y_axis", name="y", label="Grup", scale="linear", min=0.0, max=2.0, ticks=yt_obj, confidence=1.0),
        ],
        points_and_curves=[
            PointOrCurve(
                id="box_1",
                kind="box",
                label="Veri",
                values=[
                    ReadValue(id="min_val", label="min", value=14.0, confidence=1.0),
                    ReadValue(id="q1_val", label="Q1", value=q1_10, confidence=1.0),
                    ReadValue(id="med_val", label="median", value=med_10, confidence=1.0),
                    ReadValue(id="q3_val", label="Q3", value=q3_10, confidence=1.0),
                    ReadValue(id="max_val", label="max", value=58.0, confidence=1.0),
                ],
                confidence=1.0,
            )
        ],
        scale_reliable=True,
        confidence=1.0,
    )
    fp10 = FormalProblem(
        kind="evaluate",
        checkable=True,
        target_expr=f"{q3_10} - {q1_10}",
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vg10",
        "category": "graph",
        "visual_type": "statistics_chart",
        "subject": "math",
        "topic": "kutu grafiği ve çeyrekler açıklığı",
        "difficulty": "medium",
        "lang": "tr",
        "image": img_rel,
        "handdrawn": False,
        "latex": r"\text{Aşağıdaki kutu grafiğine göre veri grubunun çeyrekler açıklığını (}IQR = Q_3 - Q_1\text{) hesaplayınız.}",
        "plain_text": q10,
        "gold_visual_data": vd10.model_dump(),
        "gold_axes_px": axes_px,
        "gold_axes_px_image": px_img,
        "answer": {"value": iqr_10, "expr": None, "unit": "", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp10.model_dump(),
    })

    # ------------------------------------------------------------------
    # vg11: Scatter plot with OLS regression line (augmented medium, ENGLISH)
    # Construct residuals orthogonal to [1, x] so exact OLS slope = 5.0, intercept = 40.0
    # ------------------------------------------------------------------
    rng11 = np.random.default_rng(111)
    xs11 = np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0])
    raw_res = rng11.normal(0, 2.5, size=len(xs11))
    # Project out mean and linear trend so polyfit recovers exact 5.0 and 40.0
    A11 = np.column_stack([np.ones_like(xs11), xs11])
    coef_r, _, _, _ = np.linalg.lstsq(A11, raw_res, rcond=None)
    res11 = raw_res - A11 @ coef_r
    ys11 = 5.0 * xs11 + 40.0 + res11
    slope11, intercept11 = [float(c) for c in np.polyfit(xs11, ys11, 1)]
    slope11 = round(slope11, 4)
    intercept11 = round(intercept11, 4)

    q11 = "The scatter plot shows study hours (x) versus exam score (y) along with the fitted regression line passing through (2, 50) and (8, 80). Find the slope of the regression line."
    fig, ax = _new_exam_figure(q11, "11")
    xticks = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0]
    yticks = [30.0, 40.0, 50.0, 60.0, 70.0, 80.0, 90.0]
    ax.set_xlim(0, 9)
    ax.set_ylim(30, 92)
    ax.set_xticks(xticks)
    ax.set_yticks(yticks)
    ax.grid(True, linestyle="--", color="#CBD5E1", linewidth=0.8)
    ax.scatter(xs11, ys11, color="#0284C7", s=60, edgecolors="#0C4A6E", zorder=4, label="Observations")
    x_line = np.linspace(0.5, 8.5, 100)
    ax.plot(x_line, slope11 * x_line + intercept11, color="#DC2626", linewidth=2.4, zorder=3, label="Regression line")
    ax.scatter([2.0, 8.0], [50.0, 80.0], color="#991B1B", s=65, marker="D", zorder=5)
    ax.annotate("(2, 50)", (2, 50), xytext=(8, -14), textcoords="offset points", fontsize=10.5, fontweight="bold", color="#991B1B")
    ax.annotate("(8, 80)", (8, 80), xytext=(-48, 8), textcoords="offset points", fontsize=10.5, fontweight="bold", color="#991B1B")
    ax.set_xlabel("Study Hours (x)", fontsize=13, fontweight="bold", labelpad=6)
    ax.set_ylabel("Exam Score (y)", fontsize=13, fontweight="bold", labelpad=6)
    ax.tick_params(labelsize=11.5)
    ax.legend(loc="upper left", fontsize=11)
    axes_px, xt_obj, yt_obj = _extract_axes_px(fig, ax, xticks, yticks)
    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    img_rel, px_img = _save_graph_images("vg11", bgr, "medium", 111)
    vd11 = VisualData(
        visual_type="statistics_chart",
        seen_summary="Positive linear scatter plot of study hours vs exam score with regression line through (2, 50) and (8, 80).",
        axes=[
            Axis(id="x_axis", name="x", label="Study Hours", unit="hour", scale="linear", min=0.0, max=9.0, ticks=xt_obj, confidence=1.0),
            Axis(id="y_axis", name="y", label="Exam Score", scale="linear", min=30.0, max=92.0, ticks=yt_obj, confidence=1.0),
        ],
        points_and_curves=[
            PointOrCurve(id="reg_line", kind="curve", label="Regression line", equation_guess="5*x + 40", confidence=1.0),
            PointOrCurve(id="pt_a", kind="point", label="(2, 50)", x=2.0, y=50.0, confidence=1.0),
            PointOrCurve(id="pt_b", kind="point", label="(8, 80)", x=8.0, y=80.0, confidence=1.0),
        ],
        scale_reliable=True,
        confidence=1.0,
    )
    fp11 = FormalProblem(
        kind="evaluate",
        checkable=True,
        target_expr="(80 - 50) / (8 - 2)",
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vg11",
        "category": "graph",
        "visual_type": "statistics_chart",
        "subject": "math",
        "topic": "linear regression slope",
        "difficulty": "medium",
        "lang": "en",
        "image": img_rel,
        "handdrawn": False,
        "latex": r"\text{Find the slope of the fitted regression line passing through } (2, 50) \text{ and } (8, 80).",
        "plain_text": q11,
        "gold_visual_data": vd11.model_dump(),
        "gold_axes_px": axes_px,
        "gold_axes_px_image": px_img,
        "answer": {"value": slope11, "expr": None, "unit": "", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp11.model_dump(),
    })

    # ------------------------------------------------------------------
    # vg12: Semilog y-axis graph (clean, TR)
    # y = 10 * 10^(0.5 * x) => at x=0: 10, x=2: 100, x=4: 1000, x=6: 10000
    # ------------------------------------------------------------------
    expr12 = 10 * 10 ** (sp.Rational(1, 2) * x)
    ans12 = float(expr12.subs(x, 4))
    q12 = "Yarı-logaritmik eksende (y ekseni log10 ölçekli) verilen doğrusal grafiğe göre x = 4 iken y değerini bulunuz."
    fig, ax = _new_exam_figure(q12, "12")
    xs12 = np.linspace(0, 6, 200)
    ys12 = 10.0 * (10.0 ** (0.5 * xs12))
    xticks = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    yticks = [1.0, 10.0, 100.0, 1000.0, 10000.0]
    ax.set_yscale("log")
    ax.set_xlim(0, 6.4)
    ax.set_ylim(1, 20000)
    ax.set_xticks(xticks)
    ax.set_yticks(yticks)
    ax.grid(True, which="major", linestyle="--", color="#94A3B8", linewidth=0.9)
    ax.grid(True, which="minor", axis="y", linestyle=":", color="#E2E8F0", linewidth=0.6)
    ax.plot(xs12, ys12, color="#0F766E", linewidth=2.8, zorder=4, label="y = f(x)")
    ax.scatter([0, 2, 4, 6], [10, 100, 1000, 10000], color="#DC2626", s=55, zorder=5)
    ax.vlines(4.0, 1.0, 1000.0, colors="#64748B", linestyles="--", linewidth=1.3)
    ax.hlines(1000.0, 0.0, 4.0, colors="#64748B", linestyles="--", linewidth=1.3)
    ax.set_xlabel("x (doğrusal)", fontsize=13, fontweight="bold", labelpad=6)
    ax.set_ylabel("y (log10 ölçek)", fontsize=13, fontweight="bold", labelpad=6)
    ax.tick_params(labelsize=11.5)
    ax.legend(loc="upper left", fontsize=11.5)
    axes_px, xt_obj, yt_obj = _extract_axes_px(fig, ax, xticks, yticks)
    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    img_rel, _ = _save_graph_images("vg12", bgr, None, 112)
    vd12 = VisualData(
        visual_type="function_graph",
        seen_summary="y ekseni log10 ölçekli grafik; (0, 10), (2, 100), (4, 1000), (6, 10000) noktalarından geçen üstel fonksiyon.",
        axes=[
            Axis(id="x_axis", name="x", label="x", scale="linear", min=0.0, max=6.4, ticks=xt_obj, confidence=1.0),
            Axis(id="y_axis", name="y", label="y", scale="log", min=1.0, max=20000.0, ticks=yt_obj, confidence=1.0),
        ],
        points_and_curves=[
            PointOrCurve(id="curve_exp", kind="curve", label="y = f(x)", equation_guess="10 * 10**(x/2)", confidence=1.0),
            PointOrCurve(id="pt_0", kind="point", label="(0, 10)", x=0.0, y=10.0, confidence=1.0),
            PointOrCurve(id="pt_2", kind="point", label="(2, 100)", x=2.0, y=100.0, confidence=1.0),
            PointOrCurve(id="pt_4", kind="point", label="(4, 1000)", x=4.0, y=1000.0, confidence=1.0),
            PointOrCurve(id="pt_6", kind="point", label="(6, 10000)", x=6.0, y=10000.0, confidence=1.0),
        ],
        scale_reliable=True,
        confidence=1.0,
    )
    fp12 = FormalProblem(
        kind="evaluate",
        checkable=True,
        target_expr="10 * 10**(4 / 2)",
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vg12",
        "category": "graph",
        "visual_type": "function_graph",
        "subject": "math",
        "topic": "yarı-logaritmik grafik okuma",
        "difficulty": "hard",
        "lang": "tr",
        "image": img_rel,
        "handdrawn": False,
        "latex": r"\text{Yarı-logaritmik eksende (y ekseni } \log_{10} \text{ ölçekli) verilen grafiğe göre } x = 4 \text{ iken } y \text{ değerini bulunuz.}",
        "plain_text": q12,
        "gold_visual_data": vd12.model_dump(),
        "gold_axes_px": axes_px,
        "answer": {"value": ans12, "expr": None, "unit": "", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp12.model_dump(),
    })

    return items


def validate_and_write(items: list[dict[str, Any]]) -> None:
    assert len(items) == 12, f"Expected 12 graph items, got {len(items)}"
    for item in items:
        vd = VisualData.model_validate(item["gold_visual_data"])
        FormalProblem.model_validate(item["formal"])
        img_path = EVALS_DIR / item["image"]
        assert img_path.exists(), f"Missing image {img_path}"
        img = cv2.imread(str(img_path))
        assert img is not None, f"Unreadable image {img_path}"
        if item.get("gold_axes_px_image") == "clean":
            clean_path = IMAGES_DIR / f"{item['id']}_clean.png"
            assert clean_path.exists(), f"Missing clean image {clean_path}"
            ref_img = cv2.imread(str(clean_path))
        else:
            ref_img = img
        h, w = ref_img.shape[:2]
        # Verify gold_axes_px bounds & monotonicity
        xp = item["gold_axes_px"]["x"]
        yp = item["gold_axes_px"]["y"]
        assert len(xp) >= 2 and len(yp) >= 2, f"Too few ticks for {item['id']}"
        for v, px in xp:
            assert 0 <= px <= w, f"x pixel out of bounds for {item['id']}: {px} not in [0, {w}]"
        for v, py in yp:
            assert 0 <= py <= h, f"y pixel out of bounds for {item['id']}: {py} not in [0, {h}]"
        assert all(xp[i][1] < xp[i + 1][1] for i in range(len(xp) - 1)), f"x pixels not increasing for {item['id']}"
        assert all(yp[i][1] > yp[i + 1][1] for i in range(len(yp) - 1)), f"y pixels not decreasing for {item['id']}"
        # Verify expected_unreadable ids exist in gold_visual_data
        if item["expected_unreadable"]:
            u_ids = {u.id for u in vd.unreadable}
            for eid in item["expected_unreadable"]:
                assert eid in u_ids, f"expected_unreadable id {eid} missing in gold_visual_data.unreadable"

    DATASET_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(DATASET_PATH, "w", encoding="utf-8") as f:
        yaml.safe_dump(items, f, allow_unicode=True, sort_keys=False, width=120)
    print(f"[visual_graphs] Wrote {len(items)} validated items to {DATASET_PATH}")


if __name__ == "__main__":
    validate_and_write(build_items())
