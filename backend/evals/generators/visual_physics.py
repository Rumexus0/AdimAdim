"""Generate golden visual physics test set (vp01..vp12) with computed answers and validation.

Run from backend/:
    .\\.venv\\Scripts\\python -m evals.generators.visual_physics
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any

import cv2
import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as patches
import matplotlib.pyplot as plt
import numpy as np
import pint
import schemdraw
import schemdraw.elements as elm
import sympy as sp
import yaml
from PIL import Image, ImageDraw, ImageFont

# Ensure backend/ is on sys.path whether invoked via -m or direct path
BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.schemas.formal import ForceItem, FormalProblem, NetlistItem
from app.schemas.visual import (
    CircuitElement,
    GeometryElement,
    Unreadable,
    Vector,
    VisualData,
)
from evals.generators.augment import augment, blot

EVALS_DIR = BACKEND_DIR / "evals"
IMG_DIR = EVALS_DIR / "images" / "visual"
DATA_DIR = EVALS_DIR / "datasets" / "visual"
CAVEAT_FONT = EVALS_DIR / "assets" / "fonts" / "Caveat.ttf"

UREG = pint.UnitRegistry()


# ---------------------------------------------------------------------------
# Independent Modified Nodal Analysis (MNA) DC circuit solver + KCL checker
# ---------------------------------------------------------------------------

def solve_dc_mna(
    netlist: list[NetlistItem],
    ground: str = "n0",
) -> tuple[dict[str, float], dict[str, float], float]:
    """Independent MNA linear solver for DC resistor + voltage/current source circuits.

    Voltage source convention (matching visual.py): + at node_a, - at node_b.
    Branch current I(Rk) convention: positive from node_a -> node_b.
    Voltage source current I(Vk) convention: current leaving the + terminal (node_a).

    Returns:
        node_voltages: dict[node_name, volts]
        branch_currents: dict[element_name, amps]
        max_kcl_residual: max |sum of currents leaving each non-ground node|
    """
    nodes = sorted(
        {n for item in netlist for n in (item.node_a, item.node_b) if n != ground}
    )
    node_idx = {n: i for i, n in enumerate(nodes)}
    vsources = [item for item in netlist if item.kind == "V"]
    n_nodes = len(nodes)
    n_v = len(vsources)
    dim = n_nodes + n_v

    A = np.zeros((dim, dim), dtype=np.float64)
    z = np.zeros(dim, dtype=np.float64)

    for item in netlist:
        ia = node_idx.get(item.node_a)
        ib = node_idx.get(item.node_b)
        if item.kind == "R":
            g = 1.0 / float(item.value)
            if ia is not None:
                A[ia, ia] += g
            if ib is not None:
                A[ib, ib] += g
            if ia is not None and ib is not None:
                A[ia, ib] -= g
                A[ib, ia] -= g
        elif item.kind == "I":
            # Current source pushing current from node_a to node_b
            val = float(item.value)
            if ia is not None:
                z[ia] -= val
            if ib is not None:
                z[ib] += val

    # Voltage source stamps: unknown x[n_nodes + k] = current leaving node_a (+ terminal)
    # Wait: if I_src leaves node_a into the circuit, then at node_a KCL (sum leaving = 0)
    # has (-I_src) entering from source; to keep standard MNA sign, let I_v be current
    # flowing from node_a -> node_b INSIDE the source, so leaving node_a through source is +I_v.
    # Then current delivered by source (+ terminal into circuit) is -I_v.
    for k, vs in enumerate(vsources):
        row = n_nodes + k
        ia = node_idx.get(vs.node_a)
        ib = node_idx.get(vs.node_b)
        if ia is not None:
            A[ia, row] += 1.0
            A[row, ia] += 1.0
        if ib is not None:
            A[ib, row] -= 1.0
            A[row, ib] -= 1.0
        z[row] = float(vs.value)

    sol = np.linalg.solve(A, z)
    node_v: dict[str, float] = {ground: 0.0}
    for n, i in node_idx.items():
        node_v[n] = float(sol[i])

    branch_i: dict[str, float] = {}
    for item in netlist:
        if item.kind == "R":
            branch_i[item.name] = (node_v[item.node_a] - node_v[item.node_b]) / float(item.value)
        elif item.kind == "I":
            branch_i[item.name] = float(item.value)
    for k, vs in enumerate(vsources):
        # sol[n_nodes + k] flows node_a -> node_b inside source; negate for current leaving + terminal
        branch_i[vs.name] = float(-sol[n_nodes + k])

    # Independent KCL residual check at every non-ground node
    kcl_res: dict[str, float] = {n: 0.0 for n in nodes}
    for item in netlist:
        if item.kind == "R":
            i_ab = (node_v[item.node_a] - node_v[item.node_b]) / float(item.value)
            if item.node_a in kcl_res:
                kcl_res[item.node_a] += i_ab
            if item.node_b in kcl_res:
                kcl_res[item.node_b] -= i_ab
        elif item.kind == "V":
            # branch_i[V] leaves + terminal (node_a) into the rest of the circuit -> enters node_a
            i_out = branch_i[item.name]
            if item.node_a in kcl_res:
                kcl_res[item.node_a] -= i_out
            if item.node_b in kcl_res:
                kcl_res[item.node_b] += i_out
        elif item.kind == "I":
            i_ab = float(item.value)
            if item.node_a in kcl_res:
                kcl_res[item.node_a] += i_ab
            if item.node_b in kcl_res:
                kcl_res[item.node_b] -= i_ab

    max_residual = max((abs(v) for v in kcl_res.values()), default=0.0)
    return node_v, branch_i, max_residual


# ---------------------------------------------------------------------------
# Rendering helpers (textbook page header + diagram composition)
# ---------------------------------------------------------------------------

def _load_font(size: int, bold: bool = False, handdrawn: bool = False) -> ImageFont.FreeTypeFont:
    if handdrawn:
        return ImageFont.truetype(str(CAVEAT_FONT), size)
    mpl_ttf = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    candidates = (
        [
            str(mpl_ttf / "DejaVuSans-Bold.ttf"),
            "C:/Windows/Fonts/arialbd.ttf",
            "C:/Windows/Fonts/segoeuib.ttf",
        ]
        if bold
        else [
            str(mpl_ttf / "DejaVuSans.ttf"),
            "C:/Windows/Fonts/arial.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
        ]
    )
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        if not paragraph.strip():
            lines.append("")
            continue
        words = paragraph.split(" ")
        cur = ""
        for w in words:
            trial = f"{cur} {w}".strip()
            bbox = draw.textbbox((0, 0), trial, font=font)
            if bbox[2] - bbox[0] <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
    return lines


def fig_to_rgb(fig: plt.Figure) -> np.ndarray:
    """Render matplotlib Figure directly from its canvas (exact pixel match to transData)."""
    fig.canvas.draw()
    buf = np.asarray(fig.canvas.buffer_rgba())
    return buf[:, :, :3].copy()


def compose_exam_page(
    question_text: str,
    diagram_rgb: np.ndarray,
    tag: str = "Soru",
    handdrawn: bool = False,
    choices: list[str] | None = None,
    width: int = 1280,
) -> tuple[np.ndarray, tuple[int, int]]:
    """Compose a clean textbook/exam page with top question text, diagram, and optional choices.

    Returns:
        bgr_img: uint8 BGR numpy array
        (diag_offset_x, diag_offset_y): top-left pixel offset where diagram_rgb was placed
    """
    bg = (250, 248, 240) if handdrawn else (253, 253, 251)
    fg = (32, 36, 48) if handdrawn else (24, 26, 32)
    accent = (42, 72, 130) if not handdrawn else (38, 60, 110)

    margin_x = 56
    margin_top = 42
    max_text_w = width - 2 * margin_x

    tag_font = _load_font(40 if handdrawn else 28, bold=True, handdrawn=handdrawn)
    body_font = _load_font(42 if handdrawn else 28, bold=False, handdrawn=handdrawn)
    choice_font = _load_font(38 if handdrawn else 26, bold=False, handdrawn=handdrawn)

    tmp_img = Image.new("RGB", (width, 100), bg)
    tmp_draw = ImageDraw.Draw(tmp_img)

    q_lines = _wrap_text(tmp_draw, question_text, body_font, max_text_w)
    line_h = 48 if handdrawn else 38
    header_h = margin_top + (44 if handdrawn else 36) + len(q_lines) * line_h + 26

    dh, dw = diagram_rgb.shape[:2]
    # Center diagram horizontally without scaling so pixel coords stay exact!
    if dw > width - 40:
        raise ValueError(f"Diagram width {dw} exceeds page width {width - 40}")
    diag_offset_x = (width - dw) // 2
    diag_offset_y = header_h + 16

    choices_h = 0
    choice_lines_list: list[list[str]] = []
    if choices:
        for c in choices:
            cl = _wrap_text(tmp_draw, c, choice_font, max_text_w - 20)
            choice_lines_list.append(cl)
            choices_h += len(cl) * 34 + 10
        choices_h += 28

    total_h = diag_offset_y + dh + choices_h + 44
    page = Image.new("RGB", (width, total_h), bg)
    draw = ImageDraw.Draw(page)

    # Notebook lines for handdrawn item
    if handdrawn:
        for y in range(60, total_h, 46):
            draw.line([(20, y), (width - 20, y)], fill=(224, 232, 242), width=1)
        draw.line([(44, 0), (44, total_h)], fill=(235, 195, 195), width=2)

    # Top badge / header
    draw.text((margin_x, margin_top - 4), tag, font=tag_font, fill=accent)
    y = margin_top + (44 if handdrawn else 36)
    for line in q_lines:
        draw.text((margin_x, y), line, font=body_font, fill=fg)
        y += line_h

    if not handdrawn:
        draw.line([(margin_x, header_h - 6), (width - margin_x, header_h - 6)], fill=(212, 218, 226), width=2)

    # Paste diagram
    page.paste(Image.fromarray(diagram_rgb), (diag_offset_x, diag_offset_y))

    # Optional multiple choice block below diagram
    if choices:
        cy = diag_offset_y + dh + 20
        for cl in choice_lines_list:
            for line in cl:
                draw.text((margin_x + 16, cy), line, font=choice_font, fill=fg)
                cy += 34
            cy += 10

    rgb = np.asarray(page)
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    return bgr, (diag_offset_x, diag_offset_y)


def data_to_page_px(
    ax: plt.Axes,
    fig_h_px: int,
    offset_xy: tuple[int, int],
    x: float,
    y: float,
) -> tuple[int, int]:
    """Convert matplotlib data coords (x, y) to final composed image pixel coords (px, py)."""
    dx, dy = ax.transData.transform((x, y))
    return int(round(dx + offset_xy[0])), int(round((fig_h_px - dy) + offset_xy[1]))


def wobbly_line(
    ax: plt.Axes,
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    rng: np.random.Generator,
    amp: float = 0.045,
    n_pts: int = 28,
    **kwargs: Any,
) -> None:
    """Draw a slightly hand-wobbled line segment."""
    t = np.linspace(0.0, 1.0, n_pts)
    xs = x0 + (x1 - x0) * t
    ys = y0 + (y1 - y0) * t
    # Smooth low-frequency wobble that vanishes at endpoints
    env = np.sin(np.pi * t)
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / L, dx / L
    wob = (
        amp * env * np.sin(2 * np.pi * t + rng.uniform(0, 2 * np.pi))
        + 0.45 * amp * env * rng.normal(0, 1, size=n_pts)
    )
    ax.plot(xs + wob * nx, ys + wob * ny, **kwargs)


def make_diagram_fig(w_px: int = 1160, h_px: int = 580, dpi: int = 150, bg: str = "#FDFDFB") -> tuple[plt.Figure, plt.Axes]:
    fig = plt.figure(figsize=(w_px / dpi, h_px / dpi), dpi=dpi, facecolor=bg)
    ax = fig.add_axes([0.04, 0.06, 0.92, 0.88], facecolor=bg)
    return fig, ax


# ---------------------------------------------------------------------------
# Individual physics problem builders (vp01 .. vp12)
# ---------------------------------------------------------------------------

def build_vp01() -> tuple[dict[str, Any], np.ndarray]:
    """vp01: Free-body diagram with angled pulling force + opposing horizontal force."""
    m = 4.0
    f1_mag, f1_deg = 40.0, 60.0
    f2_mag, f2_deg = 8.0, 180.0

    # Compute exact answer via sympy
    m_s, f1_s, f2_s, th_s = sp.symbols("m F1 F2 theta", positive=True)
    a_expr = (f1_s * sp.cos(th_s) - f2_s) / m_s
    a_val = float(a_expr.subs({m_s: m, f1_s: f1_mag, f2_s: f2_mag, th_s: sp.rad(f1_deg)}).evalf())
    # Verify block stays on surface (F1_y < m*g for g=9.81)
    assert f1_mag * math.sin(math.radians(f1_deg)) < m * 9.81

    fig, ax = make_diagram_fig(1160, 560)
    ax.set_xlim(-5.5, 6.0)
    ax.set_ylim(-1.6, 4.4)
    ax.set_aspect("equal")
    ax.axis("off")

    # Surface + hatch
    ax.plot([-5.0, 5.5], [0, 0], color="#222", lw=2.5)
    for hx in np.linspace(-4.8, 5.2, 26):
        ax.plot([hx, hx - 0.35], [0, -0.35], color="#666", lw=1.2)
    ax.text(-4.6, -0.9, "Sürtünmesiz yatay düzlem", fontsize=13, color="#555", style="italic")

    # Block
    rect = patches.FancyBboxPatch((-1.0, 0.04), 2.0, 1.35, boxstyle="round,pad=0.02",
                                  fc="#DCE8F8", ec="#1D3557", lw=2.4)
    ax.add_patch(rect)
    ax.text(0.0, 0.72, "m = 4 kg", ha="center", va="center", fontsize=15, fontweight="bold", color="#1D3557")

    # Reference dashed horizontal line from right face center
    cx, cy = 1.0, 0.72
    ax.plot([cx, cx + 2.6], [cy, cy], ls="--", color="#777", lw=1.4)

    # F1 arrow at 60 deg
    L1 = 3.2
    rad1 = math.radians(f1_deg)
    ax.annotate("", xy=(cx + L1 * math.cos(rad1), cy + L1 * math.sin(rad1)), xytext=(cx, cy),
                arrowprops=dict(arrowstyle="-|>,head_width=0.45,head_length=0.8", lw=3.0, color="#C1121F"))
    ax.text(cx + L1 * math.cos(rad1) + 0.18, cy + L1 * math.sin(rad1) - 0.1,
            "F₁ = 40 N", fontsize=15, fontweight="bold", color="#C1121F")

    # Angle arc 60°
    arc = patches.Arc((cx, cy), 1.7, 1.7, angle=0, theta1=0, theta2=60, color="#333", lw=1.8)
    ax.add_patch(arc)
    ax.text(cx + 1.05, cy + 0.42, "60°", fontsize=13, fontweight="bold", color="#222")

    # F2 arrow at 180 deg
    ax.annotate("", xy=(-3.6, 0.72), xytext=(-1.0, 0.72),
                arrowprops=dict(arrowstyle="-|>,head_width=0.45,head_length=0.8", lw=3.0, color="#005F73"))
    ax.text(-3.7, 1.15, "F₂ = 8 N", fontsize=15, fontweight="bold", color="#005F73", ha="center")

    # +x indicator
    ax.annotate("", xy=(5.1, -0.85), xytext=(3.8, -0.85),
                arrowprops=dict(arrowstyle="->", lw=1.8, color="#444"))
    ax.text(5.2, -0.85, "+x", va="center", fontsize=13, fontweight="bold", color="#444")

    diag = fig_to_rgb(fig)
    plt.close(fig)

    q_tr = (
        "Sürtünmesiz yatay düzlem üzerinde duran m = 4 kg kütleli cisme şekildeki F₁ = 40 N "
        "(yatayla 60° açılı) ve F₂ = 8 N büyüklüğündeki kuvvetler uygulanmaktadır. "
        "Cismin yatay ivmesinin büyüklüğünü (m/s²) hesaplayınız. (cos 60° = 0,5)"
    )
    img, _ = compose_exam_page(q_tr, diag, tag="Fizik • Serbest Cisim Diyagramı")

    vdata = VisualData(
        visual_type="free_body",
        seen_summary="4 kg block on frictionless horizontal surface pulled by F1=40 N at 60 deg and F2=8 N at 180 deg",
        vectors=[
            Vector(id="f1", label="F1", magnitude=f1_mag, unit="N", direction_deg=f1_deg,
                   direction_text="60° above +x", application_point="block_right", confidence=1.0),
            Vector(id="f2", label="F2", magnitude=f2_mag, unit="N", direction_deg=f2_deg,
                   direction_text="-x (left)", application_point="block_left", confidence=1.0),
        ],
        confidence=1.0,
    )
    formal = FormalProblem(
        kind="force_balance",
        checkable=True,
        quantities={"m": "4.0 kg"},
        forces=[
            ForceItem(name="F1", magnitude="40", direction_deg=60.0),
            ForceItem(name="F2", magnitude="8", direction_deg=180.0),
        ],
        target_expr="(40*cos(pi/3) - 8)/m",
        expected_unit="m/s^2",
        tolerance_rel=0.02,
    )
    item = {
        "id": "vp01",
        "category": "physics",
        "visual_type": "free_body",
        "subject": "physics",
        "topic": "Newton hareket yasaları ve serbest cisim diyagramı",
        "difficulty": "medium",
        "lang": "tr",
        "image": "images/visual/vp01.png",
        "handdrawn": False,
        "latex": r"m = 4\text{ kg},\; F_1 = 40\text{ N}\;(60^\circ),\; F_2 = 8\text{ N}\;(180^\circ) \Rightarrow a_x = ?",
        "plain_text": q_tr,
        "gold_visual_data": vdata.model_dump(),
        "answer": {"value": round(a_val, 4), "expr": None, "unit": "m/s^2", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": formal.model_dump(),
    }
    return item, img


def build_vp02() -> tuple[dict[str, Any], np.ndarray]:
    """vp02: Free-body diagram with BLOTTED force magnitude F1 + light photo augment."""
    m = 5.0
    f1_mag, f1_deg = 35.0, 0.0
    f2_mag, f2_deg = 15.0, 180.0
    a_val = float(sp.Rational(int(f1_mag - f2_mag), int(m)))

    w_px, h_px = 1160, 520
    fig, ax = make_diagram_fig(w_px, h_px)
    ax.set_xlim(-6.0, 6.0)
    ax.set_ylim(-1.6, 3.6)
    ax.set_aspect("equal")
    ax.axis("off")

    ax.plot([-5.4, 5.4], [0, 0], color="#222", lw=2.5)
    for hx in np.linspace(-5.2, 5.2, 28):
        ax.plot([hx, hx - 0.3], [0, -0.32], color="#666", lw=1.2)
    ax.text(0.0, -0.9, "Sürtünmesiz yatay zemin", ha="center", fontsize=13, color="#555", style="italic")

    rect = patches.FancyBboxPatch((-1.1, 0.05), 2.2, 1.45, boxstyle="round,pad=0.02",
                                  fc="#E9F5DB", ec="#2D6A4F", lw=2.4)
    ax.add_patch(rect)
    ax.text(0.0, 0.78, "m = 5 kg", ha="center", va="center", fontsize=16, fontweight="bold", color="#1B4332")

    # F1 right (will be blotted!)
    ax.annotate("", xy=(4.6, 0.78), xytext=(1.1, 0.78),
                arrowprops=dict(arrowstyle="-|>,head_width=0.45,head_length=0.8", lw=3.2, color="#C1121F"))
    ax.text(2.85, 1.32, "F₁ = 35 N", ha="center", va="center", fontsize=16, fontweight="bold", color="#C1121F")

    # F2 left
    ax.annotate("", xy=(-3.8, 0.78), xytext=(-1.1, 0.78),
                arrowprops=dict(arrowstyle="-|>,head_width=0.45,head_length=0.8", lw=3.2, color="#005F73"))
    ax.text(-2.45, 1.32, "F₂ = 15 N", ha="center", va="center", fontsize=16, fontweight="bold", color="#005F73")

    # Vertical forces N and mg (shown cleanly)
    ax.annotate("", xy=(0.0, 2.85), xytext=(0.0, 1.52),
                arrowprops=dict(arrowstyle="-|>,head_width=0.35,head_length=0.65", lw=2.2, color="#495057"))
    ax.text(0.28, 2.5, "N", fontsize=14, fontweight="bold", color="#495057")

    diag = fig_to_rgb(fig)
    # Get exact pixel bounding box of "F₁ = 35 N" around data point (2.85, 1.32)
    # Specifically cover "35 N" right side of the text label
    p_l = ax.transData.transform((2.35, 1.58))
    p_r = ax.transData.transform((3.80, 1.05))
    plt.close(fig)

    q_tr = (
        "Sürtünmesiz yatay zemin üzerinde bulunan m = 5 kg kütleli cisme yatay doğrultuda "
        "şekilde gösterilen F₁ ve F₂ kuvvetleri etki etmektedir. Cismin ivmesini (m/s²) hesaplayınız."
    )
    img, off = compose_exam_page(q_tr, diag, tag="Fizik • Net Kuvvet ve İvme")

    # Blot the "35 N" magnitude value on F1 BEFORE augment()
    bx0 = int(round(p_l[0] + off[0]))
    by0 = int(round((h_px - p_l[1]) + off[1]))
    bx1 = int(round(p_r[0] + off[0]))
    by1 = int(round((h_px - p_r[1]) + off[1]))
    img = blot(img, (bx0, by0, bx1, by1), seed=202)
    img = augment(img, seed=102, strength="light")

    vdata = VisualData(
        visual_type="free_body",
        seen_summary="5 kg block on frictionless surface with F1 (35 N, blotted) right and F2 (15 N) left",
        vectors=[
            Vector(id="f1", label="F1", magnitude=f1_mag, unit="N", direction_deg=f1_deg,
                   direction_text="+x (right)", application_point="block_right", confidence=0.0),
            Vector(id="f2", label="F2", magnitude=f2_mag, unit="N", direction_deg=f2_deg,
                   direction_text="-x (left)", application_point="block_left", confidence=1.0),
        ],
        unreadable=[
            Unreadable(
                id="f1",
                description="F1 force magnitude label (35 N) is obscured by a blot",
                location_hint="above right-pointing F1 arrow",
            )
        ],
        confidence=0.6,
    )
    formal = FormalProblem(
        kind="force_balance",
        checkable=True,
        quantities={"m": "5.0 kg"},
        forces=[
            ForceItem(name="F1", magnitude="35", direction_deg=0.0),
            ForceItem(name="F2", magnitude="15", direction_deg=180.0),
        ],
        target_expr="(35 - 15)/m",
        expected_unit="m/s^2",
        tolerance_rel=0.02,
    )
    item = {
        "id": "vp02",
        "category": "physics",
        "visual_type": "free_body",
        "subject": "physics",
        "topic": "Net kuvvet ve Newton'un ikinci yasası",
        "difficulty": "easy",
        "lang": "tr",
        "image": "images/visual/vp02.png",
        "handdrawn": False,
        "latex": r"m = 5\text{ kg},\; F_1 = 35\text{ N},\; F_2 = 15\text{ N} \Rightarrow a = \frac{F_1 - F_2}{m}",
        "plain_text": q_tr,
        "gold_visual_data": vdata.model_dump(),
        "answer": {"value": round(a_val, 4), "expr": None, "unit": "m/s^2", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": ["f1"],
        "formal": formal.model_dump(),
    }
    return item, img


def build_vp03() -> tuple[dict[str, Any], np.ndarray]:
    """vp03: Frictionless inclined plane — HAND-DRAWN style (wobbly lines + Caveat + augment)."""
    m = 2.0
    g = 10.0
    theta_deg = 30.0
    theta_rad = math.radians(theta_deg)

    # Symbolic calculation
    g_s, th_s = sp.symbols("g theta", positive=True)
    a_val = float((g_s * sp.sin(th_s)).subs({g_s: g, th_s: sp.rad(theta_deg)}).evalf())
    mg_val = m * g
    n_val = m * g * math.cos(theta_rad)

    rng = np.random.default_rng(303)
    bg_hex = "#FAF8F0"
    fig, ax = make_diagram_fig(1160, 560, bg=bg_hex)
    ax.set_xlim(-0.8, 9.6)
    ax.set_ylim(-0.8, 5.2)
    ax.set_aspect("equal")
    ax.axis("off")

    # Faint notebook rules inside diagram
    for ry in np.linspace(-0.4, 4.8, 10):
        ax.plot([-0.8, 9.6], [ry, ry], color="#E0E8F2", lw=0.8, zorder=0)

    # Inclined plane triangle rising to the right at 30 deg
    x0, y0 = 0.6, 0.4
    base = 7.4
    h = base * math.tan(theta_rad)  # ~4.27
    pen = dict(color="#242938", lw=2.6, solid_capstyle="round")
    wobbly_line(ax, x0, y0, x0 + base, y0, rng, **pen)
    wobbly_line(ax, x0 + base, y0, x0 + base, y0 + h, rng, **pen)
    wobbly_line(ax, x0, y0, x0 + base, y0 + h, rng, **pen)

    # Angle arc 30°
    ts = np.linspace(0, theta_rad, 16)
    ax.plot(x0 + 1.45 * np.cos(ts), y0 + 1.45 * np.sin(ts), color="#242938", lw=2.0)

    # Block sitting on incline around s = 4.2 along slope
    s_mid = 4.2
    ux, uy = math.cos(theta_rad), math.sin(theta_rad)
    nx, ny = -uy, ux  # normal direction (120 deg)
    bw, bh = 1.4, 0.95
    # Four corners of block
    c0 = (x0 + (s_mid - bw / 2) * ux, y0 + (s_mid - bw / 2) * uy)
    c1 = (c0[0] + bw * ux, c0[1] + bw * uy)
    c2 = (c1[0] + bh * nx, c1[1] + bh * ny)
    c3 = (c0[0] + bh * nx, c0[1] + bh * ny)
    poly = patches.Polygon([c0, c1, c2, c3], fc="#EFE5CC", ec="none", alpha=0.85, zorder=2)
    ax.add_patch(poly)
    for p, q in [(c0, c1), (c1, c2), (c2, c3), (c3, c0)]:
        wobbly_line(ax, p[0], p[1], q[0], q[1], rng, amp=0.025, color="#1D3557", lw=2.5, zorder=3)

    cx = 0.25 * (c0[0] + c1[0] + c2[0] + c3[0])
    cy = 0.25 * (c0[1] + c1[1] + c2[1] + c3[1])

    # Gravity vector straight down (270 deg) starting from bottom edge center of block
    bcx = 0.5 * (c0[0] + c1[0])
    bcy = 0.5 * (c0[1] + c1[1])
    ax.annotate("", xy=(bcx, bcy - 1.85), xytext=(bcx, bcy),
                arrowprops=dict(arrowstyle="-|>,head_width=0.38,head_length=0.7", lw=2.6, color="#B22222"))
    # Normal vector (120 deg) starting from top edge center of block
    tcx = 0.5 * (c2[0] + c3[0])
    tcy = 0.5 * (c2[1] + c3[1])
    ax.annotate("", xy=(tcx + 1.45 * nx, tcy + 1.45 * ny), xytext=(tcx, tcy),
                arrowprops=dict(arrowstyle="-|>,head_width=0.38,head_length=0.7", lw=2.6, color="#1D5B79"))

    # Use Caveat font via FontProperties for hand-drawn labels
    from matplotlib.font_manager import FontProperties
    fp_big = FontProperties(fname=str(CAVEAT_FONT), size=24, weight="bold")
    fp_med = FontProperties(fname=str(CAVEAT_FONT), size=21)

    ax.text(x0 + 1.7, y0 + 0.32, "30°", fontproperties=fp_big, color="#242938")
    ax.text(cx + 0.05, cy + 0.02, "m=2 kg", ha="center", va="center", fontproperties=fp_med,
            color="#1D3557", rotation=theta_deg)
    ax.text(bcx + 0.2, bcy - 1.7, "mg", fontproperties=fp_big, color="#B22222")
    ax.text(tcx + 1.55 * nx - 0.35, tcy + 1.55 * ny + 0.05, "N", fontproperties=fp_big, color="#1D5B79")
    ax.text(x0 + 3.0, y0 - 0.55, "Sürtünmesiz eğik düzlem", fontproperties=fp_med, color="#555")

    diag = fig_to_rgb(fig)
    plt.close(fig)

    q_tr = (
        "Şekildeki 30° eğimli sürtünmesiz eğik düzlem üzerinden serbest bırakılan "
        "m = 2 kg kütleli bloğun düzlem boyunca aşağı yönlü ivmesi kaç m/s² olur? (g = 10 m/s²)"
    )
    img, _ = compose_exam_page(q_tr, diag, tag="Fizik • Eğik Düzlem (El Çizimi)", handdrawn=True)
    img = augment(img, seed=103, strength="medium")

    vdata = VisualData(
        visual_type="incline",
        seen_summary="Hand-drawn 30-degree frictionless inclined plane with 2 kg block, gravity mg down and normal N at 120 deg",
        vectors=[
            Vector(id="mg", label="mg", magnitude=round(mg_val, 3), unit="N", direction_deg=270.0,
                   direction_text="-y (downward)", application_point="block_center", confidence=1.0),
            Vector(id="N", label="N", magnitude=round(n_val, 3), unit="N", direction_deg=120.0,
                   direction_text="perpendicular to incline", application_point="block_center", confidence=1.0),
        ],
        geometry=[
            GeometryElement(id="incline_angle", kind="angle", label="theta", value=theta_deg, unit="deg", confidence=1.0)
        ],
        confidence=1.0,
    )
    formal = FormalProblem(
        kind="force_balance",
        checkable=True,
        quantities={"m": "2.0 kg", "g": "10.0 m/s^2", "theta": "30 deg"},
        forces=[
            ForceItem(name="mg", magnitude="m*g", direction_deg=270.0),
            ForceItem(name="N", magnitude="m*g*cos(pi/6)", direction_deg=120.0),
        ],
        target_expr="g*sin(pi/6)",
        expected_unit="m/s^2",
        tolerance_rel=0.02,
    )
    item = {
        "id": "vp03",
        "category": "physics",
        "visual_type": "incline",
        "subject": "physics",
        "topic": "Sürtünmesiz eğik düzlemde hareket",
        "difficulty": "easy",
        "lang": "tr",
        "image": "images/visual/vp03.png",
        "handdrawn": True,
        "latex": r"m = 2\text{ kg},\; \theta = 30^\circ,\; g = 10\text{ m/s}^2 \Rightarrow a = g\sin 30^\circ",
        "plain_text": q_tr,
        "gold_visual_data": vdata.model_dump(),
        "answer": {"value": round(a_val, 4), "expr": None, "unit": "m/s^2", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": formal.model_dump(),
    }
    return item, img


def build_vp04() -> tuple[dict[str, Any], np.ndarray]:
    """vp04: Inclined plane WITH kinetic friction, augmented light."""
    m = 4.0
    g = 10.0
    theta_deg = 30.0
    mu_k = 0.20
    theta_rad = math.radians(theta_deg)

    # Exact calculation via sympy
    g_s, mu_s, th_s = sp.symbols("g mu_k theta", positive=True)
    a_expr = g_s * (sp.sin(th_s) - mu_s * sp.cos(th_s))
    a_val = float(a_expr.subs({g_s: g, mu_s: mu_k, th_s: sp.rad(theta_deg)}).evalf())
    mg_val = m * g
    n_val = m * g * math.cos(theta_rad)
    fk_val = mu_k * n_val

    fig, ax = make_diagram_fig(1160, 560)
    ax.set_xlim(-0.8, 9.8)
    ax.set_ylim(-0.9, 5.2)
    ax.set_aspect("equal")
    ax.axis("off")

    x0, y0 = 0.6, 0.35
    base = 7.6
    h = base * math.tan(theta_rad)
    tri = patches.Polygon([(x0, y0), (x0 + base, y0), (x0 + base, y0 + h)],
                          fc="#F1F3F5", ec="#2B2D42", lw=2.5)
    ax.add_patch(tri)
    for hx in np.linspace(x0, x0 + base, 20):
        ax.plot([hx, hx - 0.25], [y0, y0 - 0.28], color="#777", lw=1.1)

    arc = patches.Arc((x0, y0), 2.5, 2.5, angle=0, theta1=0, theta2=theta_deg, color="#222", lw=1.8)
    ax.add_patch(arc)
    ax.text(x0 + 1.55, y0 + 0.34, "30°", fontsize=15, fontweight="bold", color="#222")

    # Block
    ux, uy = math.cos(theta_rad), math.sin(theta_rad)
    nx, ny = -uy, ux
    s_mid, bw, bh = 4.3, 1.5, 1.0
    c0 = (x0 + (s_mid - bw / 2) * ux, y0 + (s_mid - bw / 2) * uy)
    c1 = (c0[0] + bw * ux, c0[1] + bw * uy)
    c2 = (c1[0] + bh * nx, c1[1] + bh * ny)
    c3 = (c0[0] + bh * nx, c0[1] + bh * ny)
    ax.add_patch(patches.Polygon([c0, c1, c2, c3], fc="#FFD6A5", ec="#9C4221", lw=2.4, zorder=3))

    cx = 0.25 * (c0[0] + c1[0] + c2[0] + c3[0])
    cy = 0.25 * (c0[1] + c1[1] + c2[1] + c3[1])
    ax.text(cx, cy, "m = 4 kg", ha="center", va="center", fontsize=13, fontweight="bold",
            color="#6C2D12", rotation=theta_deg, zorder=4)

    # Arrows: mg (270°), N (120°), f_k (30° up the incline)
    ax.annotate("", xy=(cx, cy - 2.1), xytext=(cx, cy),
                arrowprops=dict(arrowstyle="-|>,head_width=0.4,head_length=0.7", lw=2.7, color="#C1121F"), zorder=5)
    ax.text(cx + 0.2, cy - 1.85, "mg", fontsize=14, fontweight="bold", color="#C1121F")

    ax.annotate("", xy=(cx + 1.75 * nx, cy + 1.75 * ny), xytext=(cx, cy),
                arrowprops=dict(arrowstyle="-|>,head_width=0.4,head_length=0.7", lw=2.7, color="#1D3557"), zorder=5)
    ax.text(cx + 1.85 * nx - 0.1, cy + 1.85 * ny + 0.1, "N", fontsize=14, fontweight="bold", color="#1D3557")

    # Friction arrow up the incline (30°)
    f_start = (c1[0] + 0.25 * bh * nx, c1[1] + 0.25 * bh * ny)
    ax.annotate("", xy=(f_start[0] + 1.55 * ux, f_start[1] + 1.55 * uy), xytext=f_start,
                arrowprops=dict(arrowstyle="-|>,head_width=0.38,head_length=0.7", lw=2.7, color="#2D6A4F"), zorder=5)
    ax.text(f_start[0] + 1.35 * ux - 0.15, f_start[1] + 1.35 * uy + 0.35, "f_s", fontsize=14, fontweight="bold", color="#2D6A4F")

    # Motion direction arrow down incline
    ax.annotate("", xy=(x0 + 1.9 * ux + 1.4 * nx, y0 + 1.9 * uy + 1.4 * ny),
                xytext=(x0 + 3.1 * ux + 1.4 * nx, y0 + 3.1 * uy + 1.4 * ny),
                arrowprops=dict(arrowstyle="-|>,head_width=0.3,head_length=0.55", lw=2.0, color="#666", ls="--"))
    ax.text(x0 + 2.3 * ux + 1.85 * nx, y0 + 2.3 * uy + 1.85 * ny, "a", fontsize=14, style="italic", fontweight="bold", color="#444")

    # Info box for mu_k
    ax.text(x0 + base - 0.4, y0 + 0.7, "μ_k = 0,20", ha="right", fontsize=15, fontweight="bold",
            color="#2D6A4F", bbox=dict(boxstyle="round,pad=0.35", fc="#E8F5E9", ec="#2D6A4F", lw=1.4))

    diag = fig_to_rgb(fig)
    plt.close(fig)

    q_tr = (
        "Kinetik sürtünme katsayısı μ_k = 0,20 olan 30° eğimli eğik düzlemde m = 4 kg kütleli "
        "cisim aşağı doğru kaymaktadır. Cismin ivmesini (m/s²) hesaplayınız. (g = 10 m/s²)"
    )
    img, _ = compose_exam_page(q_tr, diag, tag="Fizik • Sürtünmeli Eğik Düzlem")
    img = augment(img, seed=104, strength="light")

    vdata = VisualData(
        visual_type="incline",
        seen_summary="4 kg block sliding down 30-degree inclined plane with kinetic friction mu_k=0.20",
        vectors=[
            Vector(id="mg", label="mg", magnitude=round(mg_val, 3), unit="N", direction_deg=270.0,
                   direction_text="-y (downward)", application_point="block_center", confidence=1.0),
            Vector(id="N", label="N", magnitude=round(n_val, 3), unit="N", direction_deg=120.0,
                   direction_text="perpendicular to incline", application_point="block_center", confidence=1.0),
            Vector(id="fk", label="f_s", magnitude=round(fk_val, 3), unit="N", direction_deg=30.0,
                   direction_text="up the incline", application_point="block_base", confidence=1.0),
        ],
        geometry=[
            GeometryElement(id="incline_angle", kind="angle", label="theta", value=theta_deg, unit="deg", confidence=1.0)
        ],
        confidence=1.0,
    )
    formal = FormalProblem(
        kind="force_balance",
        checkable=True,
        quantities={"m": "4.0 kg", "g": "10.0 m/s^2", "mu_k": "0.20", "theta": "30 deg"},
        forces=[
            ForceItem(name="mg", magnitude="m*g", direction_deg=270.0),
            ForceItem(name="N", magnitude="m*g*cos(pi/6)", direction_deg=120.0),
            ForceItem(name="f_s", magnitude="mu_k*m*g*cos(pi/6)", direction_deg=30.0),
        ],
        target_expr="g*(sin(pi/6) - mu_k*cos(pi/6))",
        expected_unit="m/s^2",
        tolerance_rel=0.02,
    )
    item = {
        "id": "vp04",
        "category": "physics",
        "visual_type": "incline",
        "subject": "physics",
        "topic": "Sürtünmeli eğik düzlemde hareket",
        "difficulty": "hard",
        "lang": "tr",
        "image": "images/visual/vp04.png",
        "handdrawn": False,
        "latex": r"m = 4\text{ kg},\; \theta = 30^\circ,\; \mu_k = 0.20,\; g = 10\text{ m/s}^2 \Rightarrow a = g(\sin 30^\circ - \mu_k \cos 30^\circ)",
        "plain_text": q_tr,
        "gold_visual_data": vdata.model_dump(),
        "answer": {"value": round(a_val, 4), "expr": None, "unit": "m/s^2", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": formal.model_dump(),
    }
    return item, img


def build_vp05() -> tuple[dict[str, Any], np.ndarray]:
    """vp05: Lever / torque balance around fulcrum O."""
    f1, d1 = 60.0, 3.0  # left of O -> CCW torque
    f2, d2 = 20.0, 1.0  # right of O -> CW torque
    d3 = 4.0            # right of O -> CW torque from unknown F
    F_sym = sp.Symbol("F", positive=True)
    eq = sp.Eq(f1 * d1, f2 * d2 + F_sym * d3)
    f_val = float(sp.solve(eq, F_sym)[0])

    fig, ax = make_diagram_fig(1160, 520)
    ax.set_xlim(-4.6, 5.4)
    ax.set_ylim(-2.5, 2.3)
    ax.set_aspect("equal")
    ax.axis("off")

    # Beam from x=-3.5 to x=4.5
    beam = patches.Rectangle((-3.5, 0.0), 8.0, 0.24, fc="#CED4DA", ec="#212529", lw=2.2)
    ax.add_patch(beam)
    # Tick marks every 1 m
    for tx in range(-3, 5):
        ax.plot([tx, tx], [0.0, 0.24], color="#495057", lw=1.4)

    # Fulcrum triangle at x=0
    fulc = patches.Polygon([(0.0, 0.0), (-0.42, -0.85), (0.42, -0.85)], fc="#457B9D", ec="#1D3557", lw=2.2)
    ax.add_patch(fulc)
    ax.plot([-0.8, 0.8], [-0.85, -0.85], color="#222", lw=2.5)
    ax.text(0.0, -1.25, "O (Destek)", ha="center", fontsize=13, fontweight="bold", color="#1D3557")

    # Left weight F1 = 60 N at x = -3
    ax.annotate("", xy=(-3.0, -1.75), xytext=(-3.0, 0.0),
                arrowprops=dict(arrowstyle="-|>,head_width=0.4,head_length=0.7", lw=3.0, color="#C1121F"))
    ax.text(-3.0, -2.15, "F₁ = 60 N", ha="center", fontsize=15, fontweight="bold", color="#C1121F")

    # Right weight F2 = 20 N at x = +1
    ax.annotate("", xy=(1.0, -1.15), xytext=(1.0, 0.0),
                arrowprops=dict(arrowstyle="-|>,head_width=0.35,head_length=0.65", lw=2.8, color="#005F73"))
    ax.text(1.35, -1.45, "F₂ = 20 N", ha="center", fontsize=14, fontweight="bold", color="#005F73")

    # Right unknown force F at x = +4
    ax.annotate("", xy=(4.0, -1.55), xytext=(4.0, 0.0),
                arrowprops=dict(arrowstyle="-|>,head_width=0.4,head_length=0.7", lw=3.0, color="#6A040F"))
    ax.text(4.0, -1.98, "F = ?", ha="center", fontsize=16, fontweight="bold", color="#6A040F")

    # Dimension brackets above beam
    def dim_brace(xa: float, xb: float, y: float, label: str) -> None:
        ax.annotate("", xy=(xb, y), xytext=(xa, y),
                    arrowprops=dict(arrowstyle="<->", lw=1.6, color="#333"))
        ax.plot([xa, xa], [0.28, y + 0.12], ls=":", color="#666", lw=1.1)
        ax.plot([xb, xb], [0.28, y + 0.12], ls=":", color="#666", lw=1.1)
        ax.text(0.5 * (xa + xb), y + 0.18, label, ha="center", fontsize=14, fontweight="bold", color="#222")

    dim_brace(-3.0, 0.0, 0.95, "3 m")
    dim_brace(0.0, 1.0, 0.95, "1 m")
    dim_brace(0.0, 4.0, 1.65, "4 m")

    diag = fig_to_rgb(fig)
    plt.close(fig)

    q_tr = (
        "Ağırlığı ihmal edilen yatay çubuk, O destek noktası üzerinde şekildeki kuvvetlerin "
        "etkisinde yatay dengededir. Çubuğun dengede kalabilmesi için F kuvvetinin büyüklüğü "
        "kaç Newton (N) olmalıdır?"
    )
    img, _ = compose_exam_page(q_tr, diag, tag="Fizik • Tork ve Denge")

    vdata = VisualData(
        visual_type="lever",
        seen_summary="Massless horizontal lever pivoted at O with F1=60 N at -3 m, F2=20 N at +1 m, and unknown F at +4 m",
        vectors=[
            Vector(id="f1", label="F1", magnitude=f1, unit="N", direction_deg=270.0,
                   direction_text="-y (downward)", application_point="x=-3m", confidence=1.0),
            Vector(id="f2", label="F2", magnitude=f2, unit="N", direction_deg=270.0,
                   direction_text="-y (downward)", application_point="x=+1m", confidence=1.0),
            Vector(id="f3", label="F", magnitude=None, unit="N", direction_deg=270.0,
                   direction_text="-y (downward)", application_point="x=+4m", confidence=1.0),
        ],
        geometry=[
            GeometryElement(id="d1", kind="length", label="d1", value=d1, unit="m", refs=["F1", "O"], confidence=1.0),
            GeometryElement(id="d2", kind="length", label="d2", value=d2, unit="m", refs=["O", "F2"], confidence=1.0),
            GeometryElement(id="d3", kind="length", label="d3", value=d3, unit="m", refs=["O", "F"], confidence=1.0),
        ],
        confidence=1.0,
    )
    formal = FormalProblem(
        kind="solve_equation",
        checkable=True,
        sympy_exprs=["60*3 = 20*1 + F*4"],
        variables=["F"],
        target_expr="F",
        quantities={"F1": "60 N", "d1": "3 m", "F2": "20 N", "d2": "1 m", "d3": "4 m"},
        expected_unit="N",
        tolerance_rel=0.02,
    )
    item = {
        "id": "vp05",
        "category": "physics",
        "visual_type": "lever",
        "subject": "physics",
        "topic": "Tork ve dönme dengesi",
        "difficulty": "medium",
        "lang": "tr",
        "image": "images/visual/vp05.png",
        "handdrawn": False,
        "latex": r"60\cdot 3 = 20\cdot 1 + F\cdot 4 \Rightarrow F = ?",
        "plain_text": q_tr,
        "gold_visual_data": vdata.model_dump(),
        "answer": {"value": round(f_val, 4), "expr": None, "unit": "N", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": formal.model_dump(),
    }
    return item, img


# ---------------------------------------------------------------------------
# 4 DC Circuits drawn with schemdraw (vp06..vp09)
# ---------------------------------------------------------------------------

def build_vp06() -> tuple[dict[str, Any], np.ndarray]:
    """vp06: Series DC circuit (V1=24V, R1=4Ω, R2=6Ω, R3=2Ω) -> find I(R1)."""
    netlist = [
        NetlistItem(kind="V", name="V1", node_a="n1", node_b="n0", value=24.0),
        NetlistItem(kind="R", name="R1", node_a="n1", node_b="n2", value=4.0),
        NetlistItem(kind="R", name="R2", node_a="n2", node_b="n3", value=6.0),
        NetlistItem(kind="R", name="R3", node_a="n3", node_b="n0", value=2.0),
    ]
    node_v, branch_i, kcl_res = solve_dc_mna(netlist)
    assert kcl_res < 1e-10, f"KCL residual too high: {kcl_res}"
    # Independent cross-check via Ohm's law
    i_expected = 24.0 / (4.0 + 6.0 + 2.0)
    assert abs(branch_i["R1"] - i_expected) < 1e-10
    ans = branch_i["R1"]

    fig, ax = make_diagram_fig(1160, 560)
    with schemdraw.Drawing(canvas=ax, show=False) as d:
        d.config(unit=3.4, fontsize=15, lw=2.2)
        d += elm.SourceV().up().label("V₁ = 24 V", loc="top")
        d += elm.Dot().label("n₁", loc="top", ofst=0.15)
        d += elm.Resistor().right().label("R₁ = 4 Ω", loc="top")
        d += elm.Dot().label("n₂", loc="top", ofst=0.15)
        d += elm.Resistor().right().label("R₂ = 6 Ω", loc="top")
        d += elm.Dot().label("n₃", loc="top", ofst=0.15)
        d += elm.Resistor().down().label("R₃ = 2 Ω", loc="right")
        d += elm.Line().left(6.8)
        d += elm.Ground()
        d.draw(show=False)
    ax.set_aspect("equal")
    ax.axis("off")

    diag = fig_to_rgb(fig)
    plt.close(fig)

    q_tr = (
        "Şekildeki seri DC elektrik devresinde R₁ direncinden geçen elektrik akımının "
        "şiddetini (A) hesaplayınız."
    )
    img, _ = compose_exam_page(q_tr, diag, tag="Fizik • Seri DC Devresi")

    vdata = VisualData(
        visual_type="circuit",
        seen_summary="Series DC circuit with V1=24 V and R1=4 ohm, R2=6 ohm, R3=2 ohm",
        circuit=[
            CircuitElement(id="v1", kind="voltage_source", label="V1", value=24.0, unit="V", node_a="n1", node_b="n0", confidence=1.0),
            CircuitElement(id="r1", kind="resistor", label="R1", value=4.0, unit="ohm", node_a="n1", node_b="n2", confidence=1.0),
            CircuitElement(id="r2", kind="resistor", label="R2", value=6.0, unit="ohm", node_a="n2", node_b="n3", confidence=1.0),
            CircuitElement(id="r3", kind="resistor", label="R3", value=2.0, unit="ohm", node_a="n3", node_b="n0", confidence=1.0),
        ],
        confidence=1.0,
    )
    formal = FormalProblem(
        kind="circuit_dc",
        checkable=True,
        netlist=netlist,
        circuit_target="I(R1)",
        expected_unit="A",
        tolerance_rel=0.02,
    )
    item = {
        "id": "vp06",
        "category": "physics",
        "visual_type": "circuit",
        "subject": "physics",
        "topic": "Seri bağlı DC direnç devresi",
        "difficulty": "easy",
        "lang": "tr",
        "image": "images/visual/vp06.png",
        "handdrawn": False,
        "latex": r"V_1 = 24\text{ V},\; R_1 = 4\,\Omega,\; R_2 = 6\,\Omega,\; R_3 = 2\,\Omega \Rightarrow I(R_1) = ?",
        "plain_text": q_tr,
        "gold_visual_data": vdata.model_dump(),
        "answer": {"value": round(ans, 4), "expr": None, "unit": "A", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": formal.model_dump(),
    }
    return item, img


def build_vp07() -> tuple[dict[str, Any], np.ndarray]:
    """vp07: Parallel DC circuit (V1=18V, R1=6Ω || R2=9Ω || R3=18Ω) -> find total current I(V1), augmented light."""
    netlist = [
        NetlistItem(kind="V", name="V1", node_a="n1", node_b="n0", value=18.0),
        NetlistItem(kind="R", name="R1", node_a="n1", node_b="n0", value=6.0),
        NetlistItem(kind="R", name="R2", node_a="n1", node_b="n0", value=9.0),
        NetlistItem(kind="R", name="R3", node_a="n1", node_b="n0", value=18.0),
    ]
    node_v, branch_i, kcl_res = solve_dc_mna(netlist)
    assert kcl_res < 1e-10, f"KCL residual too high: {kcl_res}"
    i_expected = 18.0 / 6.0 + 18.0 / 9.0 + 18.0 / 18.0
    assert abs(branch_i["V1"] - i_expected) < 1e-10
    ans = branch_i["V1"]

    fig, ax = make_diagram_fig(1160, 560)
    with schemdraw.Drawing(canvas=ax, show=False) as d:
        d.config(unit=3.2, fontsize=15, lw=2.2)
        d += elm.SourceV().up().label("V₁ = 18 V", loc="top")
        d += elm.Line().right(2.6)
        d += elm.Dot().label("n₁", loc="top", ofst=0.15)
        d.push()
        d += elm.Resistor().down().label("R₁ = 6 Ω", loc="bottom")
        d += elm.Dot()
        d.pop()
        d += elm.Line().right(2.8)
        d += elm.Dot()
        d.push()
        d += elm.Resistor().down().label("R₂ = 9 Ω", loc="bottom")
        d += elm.Dot()
        d.pop()
        d += elm.Line().right(2.8)
        d += elm.Resistor().down().label("R₃ = 18 Ω", loc="bottom")
        d += elm.Line().left(8.2)
        d += elm.Ground()
        d.draw(show=False)
    ax.set_aspect("equal")
    ax.axis("off")

    diag = fig_to_rgb(fig)
    plt.close(fig)

    q_tr = (
        "Şekildeki paralel DC devresinde V₁ üretecinden çekilen toplam akımı (A) bulunuz."
    )
    img, _ = compose_exam_page(q_tr, diag, tag="Fizik • Paralel DC Devresi")
    img = augment(img, seed=107, strength="light")

    vdata = VisualData(
        visual_type="circuit",
        seen_summary="Parallel DC circuit with V1=18 V across R1=6 ohm, R2=9 ohm, and R3=18 ohm",
        circuit=[
            CircuitElement(id="v1", kind="voltage_source", label="V1", value=18.0, unit="V", node_a="n1", node_b="n0", confidence=1.0),
            CircuitElement(id="r1", kind="resistor", label="R1", value=6.0, unit="ohm", node_a="n1", node_b="n0", confidence=1.0),
            CircuitElement(id="r2", kind="resistor", label="R2", value=9.0, unit="ohm", node_a="n1", node_b="n0", confidence=1.0),
            CircuitElement(id="r3", kind="resistor", label="R3", value=18.0, unit="ohm", node_a="n1", node_b="n0", confidence=1.0),
        ],
        confidence=1.0,
    )
    formal = FormalProblem(
        kind="circuit_dc",
        checkable=True,
        netlist=netlist,
        circuit_target="I(V1)",
        expected_unit="A",
        tolerance_rel=0.02,
    )
    item = {
        "id": "vp07",
        "category": "physics",
        "visual_type": "circuit",
        "subject": "physics",
        "topic": "Paralel bağlı DC direnç devresi",
        "difficulty": "medium",
        "lang": "tr",
        "image": "images/visual/vp07.png",
        "handdrawn": False,
        "latex": r"V_1 = 18\text{ V},\; R_1 = 6\,\Omega \parallel R_2 = 9\,\Omega \parallel R_3 = 18\,\Omega \Rightarrow I(V_1) = ?",
        "plain_text": q_tr,
        "gold_visual_data": vdata.model_dump(),
        "answer": {"value": round(ans, 4), "expr": None, "unit": "A", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": formal.model_dump(),
    }
    return item, img


def build_vp08() -> tuple[dict[str, Any], np.ndarray]:
    """vp08: Mixed series-parallel DC circuit (V1=30V, R1=4Ω + R2=12Ω||R3=6Ω), R3 BLOTTED."""
    netlist = [
        NetlistItem(kind="V", name="V1", node_a="n1", node_b="n0", value=30.0),
        NetlistItem(kind="R", name="R1", node_a="n1", node_b="n2", value=4.0),
        NetlistItem(kind="R", name="R2", node_a="n2", node_b="n0", value=12.0),
        NetlistItem(kind="R", name="R3", node_a="n2", node_b="n0", value=6.0),
    ]
    node_v, branch_i, kcl_res = solve_dc_mna(netlist)
    assert kcl_res < 1e-10, f"KCL residual too high: {kcl_res}"
    r_par = (12.0 * 6.0) / (12.0 + 6.0)
    i_tot = 30.0 / (4.0 + r_par)
    v_n2 = i_tot * r_par
    i_r2 = v_n2 / 12.0
    assert abs(branch_i["R2"] - i_r2) < 1e-10
    ans = branch_i["R2"]

    w_px, h_px = 1160, 560
    fig, ax = make_diagram_fig(w_px, h_px)
    with schemdraw.Drawing(canvas=ax, show=False) as d:
        d.config(unit=3.3, fontsize=15, lw=2.2)
        d += elm.SourceV().up().label("V₁ = 30 V", loc="top")
        d += elm.Dot().label("n₁", loc="top", ofst=0.15)
        d += elm.Resistor().right().label("R₁ = 4 Ω", loc="top")
        d += elm.Dot().label("n₂", loc="top", ofst=0.15)
        d.push()
        d += elm.Resistor().down().label("R₂ = 12 Ω", loc="bottom")
        d += elm.Dot()
        d.pop()
        d += elm.Line().right(3.2)
        r3_elm = elm.Resistor().down().label("R₃ = 6 Ω", loc="bottom")
        d += r3_elm
        d += elm.Line().left(6.5)
        d += elm.Ground()
        d.draw(show=False)
    ax.set_aspect("equal")
    ax.axis("off")

    diag = fig_to_rgb(fig)
    # Locate the "R₃ = 6 Ω" text object created by schemdraw on ax to get its exact pixel bbox!
    r3_bbox_px: tuple[int, int, int, int] | None = None
    renderer = fig.canvas.get_renderer()
    for txt in ax.texts:
        if "6 Ω" in txt.get_text():
            bb = txt.get_window_extent(renderer=renderer)
            # Cover primarily the value part ("= 6 Ω") or entire label cleanly
            r3_bbox_px = (
                int(round(bb.x0 + 0.32 * (bb.x1 - bb.x0))),
                int(round(h_px - bb.y1)),
                int(round(bb.x1 + 4)),
                int(round(h_px - bb.y0)),
            )
            break
    assert r3_bbox_px is not None, "Could not locate R3 label bbox for blotting"
    plt.close(fig)

    q_tr = (
        "Şekildeki seri-paralel DC devresinde R₂ direncinden geçen akımı (A) hesaplayınız."
    )
    img, off = compose_exam_page(q_tr, diag, tag="Fizik • Karışık DC Devresi")
    bx0, by0, bx1, by1 = r3_bbox_px
    img = blot(img, (bx0 + off[0], by0 + off[1], bx1 + off[0], by1 + off[1]), seed=208)

    vdata = VisualData(
        visual_type="circuit",
        seen_summary="Mixed DC circuit: V1=30 V, R1=4 ohm in series with parallel R2=12 ohm and R3 (6 ohm, blotted)",
        circuit=[
            CircuitElement(id="v1", kind="voltage_source", label="V1", value=30.0, unit="V", node_a="n1", node_b="n0", confidence=1.0),
            CircuitElement(id="r1", kind="resistor", label="R1", value=4.0, unit="ohm", node_a="n1", node_b="n2", confidence=1.0),
            CircuitElement(id="r2", kind="resistor", label="R2", value=12.0, unit="ohm", node_a="n2", node_b="n0", confidence=1.0),
            CircuitElement(id="r3", kind="resistor", label="R3", value=6.0, unit="ohm", node_a="n2", node_b="n0", confidence=0.0),
        ],
        unreadable=[
            Unreadable(
                id="r3",
                description="Resistance value of R3 (6 ohm) is covered by an ink blot",
                location_hint="rightmost vertical resistor label",
            )
        ],
        confidence=0.65,
    )
    formal = FormalProblem(
        kind="circuit_dc",
        checkable=True,
        netlist=netlist,
        circuit_target="I(R2)",
        expected_unit="A",
        tolerance_rel=0.02,
    )
    item = {
        "id": "vp08",
        "category": "physics",
        "visual_type": "circuit",
        "subject": "physics",
        "topic": "Seri-paralel DC devresi",
        "difficulty": "medium",
        "lang": "tr",
        "image": "images/visual/vp08.png",
        "handdrawn": False,
        "latex": r"V_1 = 30\text{ V},\; R_1 = 4\,\Omega,\; R_2 = 12\,\Omega,\; R_3 = 6\,\Omega \Rightarrow I(R_2) = ?",
        "plain_text": q_tr,
        "gold_visual_data": vdata.model_dump(),
        "answer": {"value": round(ans, 4), "expr": None, "unit": "A", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": ["r3"],
        "formal": formal.model_dump(),
    }
    return item, img


def build_vp09() -> tuple[dict[str, Any], np.ndarray]:
    """vp09: Two-source Kirchhoff DC circuit (English item, augmented medium)."""
    netlist = [
        NetlistItem(kind="V", name="V1", node_a="n1", node_b="n0", value=24.0),
        NetlistItem(kind="R", name="R1", node_a="n1", node_b="n2", value=3.0),
        NetlistItem(kind="R", name="R3", node_a="n2", node_b="n0", value=2.0),
        NetlistItem(kind="R", name="R2", node_a="n2", node_b="n3", value=6.0),
        NetlistItem(kind="V", name="V2", node_a="n3", node_b="n0", value=12.0),
    ]
    node_v, branch_i, kcl_res = solve_dc_mna(netlist)
    assert kcl_res < 1e-10, f"KCL residual too high: {kcl_res}"

    # Independent cross-check via mesh analysis (clockwise I1 in left loop, CCW I2 in right loop)
    # Loop 1: (R1 + R3)*I1 + R3*I2 = V1 -> 5*I1 + 2*I2 = 24
    # Loop 2: R3*I1 + (R2 + R3)*I2 = V2 -> 2*I1 + 8*I2 = 12
    mesh_sol = np.linalg.solve(np.array([[5.0, 2.0], [2.0, 8.0]]), np.array([24.0, 12.0]))
    i_r3_mesh = float(mesh_sol[0] + mesh_sol[1])
    assert abs(branch_i["R3"] - i_r3_mesh) < 1e-10
    ans = branch_i["R3"]

    fig, ax = make_diagram_fig(1160, 560)
    with schemdraw.Drawing(canvas=ax, show=False) as d:
        d.config(unit=3.4, fontsize=15, lw=2.2)
        d += elm.SourceV().up().label("V₁ = 24 V", loc="top")
        d += elm.Dot().label("n₁", loc="top", ofst=0.15)
        d += elm.Resistor().right().label("R₁ = 3 Ω", loc="top")
        d += elm.Dot().label("n₂", loc="top", ofst=0.15)
        d.push()
        d += elm.Resistor().down().label("R₃ = 2 Ω", loc="bottom")
        d += elm.Dot()
        d.pop()
        d += elm.Resistor().right().label("R₂ = 6 Ω", loc="top")
        d += elm.Dot().label("n₃", loc="top", ofst=0.15)
        d += elm.SourceV().down().reverse().label("V₂ = 12 V", loc="bottom")
        d += elm.Line().left(6.8)
        d += elm.Ground()
        d.draw(show=False)
    ax.set_aspect("equal")
    ax.axis("off")

    diag = fig_to_rgb(fig)
    plt.close(fig)

    q_en = (
        "Using Kirchhoff's laws or nodal analysis, determine the current (in A) flowing "
        "downward through the middle resistor R₃ in the two-source DC circuit shown."
    )
    img, _ = compose_exam_page(q_en, diag, tag="Physics • Two-Source DC Circuit (Kirchhoff)")
    img = augment(img, seed=109, strength="medium")

    vdata = VisualData(
        visual_type="circuit",
        seen_summary="Two-source DC circuit: V1=24 V (+ at n1), R1=3 ohm (n1-n2), R3=2 ohm (n2-n0), R2=6 ohm (n2-n3), V2=12 V (+ at n3)",
        circuit=[
            CircuitElement(id="v1", kind="voltage_source", label="V1", value=24.0, unit="V", node_a="n1", node_b="n0", confidence=1.0),
            CircuitElement(id="r1", kind="resistor", label="R1", value=3.0, unit="ohm", node_a="n1", node_b="n2", confidence=1.0),
            CircuitElement(id="r3", kind="resistor", label="R3", value=2.0, unit="ohm", node_a="n2", node_b="n0", confidence=1.0),
            CircuitElement(id="r2", kind="resistor", label="R2", value=6.0, unit="ohm", node_a="n2", node_b="n3", confidence=1.0),
            CircuitElement(id="v2", kind="voltage_source", label="V2", value=12.0, unit="V", node_a="n3", node_b="n0", confidence=1.0),
        ],
        confidence=1.0,
    )
    formal = FormalProblem(
        kind="circuit_dc",
        checkable=True,
        netlist=netlist,
        circuit_target="I(R3)",
        expected_unit="A",
        tolerance_rel=0.02,
    )
    item = {
        "id": "vp09",
        "category": "physics",
        "visual_type": "circuit",
        "subject": "physics",
        "topic": "Kirchhoff circuit laws (two-source DC network)",
        "difficulty": "hard",
        "lang": "en",
        "image": "images/visual/vp09.png",
        "handdrawn": False,
        "latex": r"V_1=24\text{ V},\; V_2=12\text{ V},\; R_1=3\,\Omega,\; R_2=6\,\Omega,\; R_3=2\,\Omega \Rightarrow I(R_3)=?",
        "plain_text": q_en,
        "gold_visual_data": vdata.model_dump(),
        "answer": {"value": round(ans, 4), "expr": None, "unit": "A", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": formal.model_dump(),
    }
    return item, img


# ---------------------------------------------------------------------------
# Optics Ray Diagrams (vp10, vp11) & Magnetic Field Right-Hand Rule (vp12)
# ---------------------------------------------------------------------------

def build_vp10() -> tuple[dict[str, Any], np.ndarray]:
    """vp10: Converging thin lens ray diagram -> find image distance d_i."""
    f = 12.0
    do = 36.0
    ho = 6.0
    di_sym = sp.Symbol("d_i", positive=True)
    di_val = float(sp.solve(sp.Eq(1 / sp.Rational(12), 1 / sp.Rational(36) + 1 / di_sym), di_sym)[0])
    hi_val = -ho * (di_val / do)

    fig, ax = make_diagram_fig(1160, 540)
    ax.set_xlim(-44, 28)
    ax.set_ylim(-11, 13)
    ax.set_aspect("equal")
    ax.axis("off")

    # Optical axis
    ax.plot([-42, 26], [0, 0], color="#333", lw=1.6, ls="-.")
    ax.text(24.5, 0.7, "Asal eksen", ha="right", fontsize=11, color="#555")

    # Converging thin lens at x=0
    ax.annotate("", xy=(0, 9.8), xytext=(0, -9.8),
                arrowprops=dict(arrowstyle="<->,head_width=0.45,head_length=0.7", lw=2.8, color="#1D3557"))
    lens_ellipse = patches.Ellipse((0, 0), 2.0, 18.8, fc="#D8EEF8", ec="#1D3557", alpha=0.45, lw=1.6)
    ax.add_patch(lens_ellipse)

    # Focal points F and F'
    for fx, lbl in [(-f, "F"), (f, "F'")]:
        ax.plot(fx, 0, "o", color="#1D3557", ms=7)
        ax.text(fx, -1.9, lbl, ha="center", fontsize=14, fontweight="bold", color="#1D3557")

    # Object arrow at x = -do
    ax.annotate("", xy=(-do, ho), xytext=(-do, 0),
                arrowprops=dict(arrowstyle="-|>,head_width=0.38,head_length=0.65", lw=3.0, color="#2D6A4F"))
    ax.text(-do, ho + 1.0, "Cisim", ha="center", fontsize=13, fontweight="bold", color="#2D6A4F")

    # Image arrow at x = +di (inverted)
    ax.annotate("", xy=(di_val, hi_val), xytext=(di_val, 0),
                arrowprops=dict(arrowstyle="-|>,head_width=0.35,head_length=0.6", lw=3.0, color="#9D0208"))
    ax.text(di_val + 4.8, hi_val - 2.2, "Görüntü", ha="center", fontsize=13, fontweight="bold", color="#9D0208")

    # Principal Ray 1: parallel to axis -> through F' -> to image tip
    ax.plot([-do, 0, di_val + 4], [ho, ho, ho - (ho / f) * (di_val + 4)], color="#E63946", lw=1.9)
    # Principal Ray 2: through optical center (0, 0) undeviated
    ax.plot([-do, di_val + 4], [ho, hi_val * ((di_val + 4) / di_val)], color="#F4A261", lw=1.9)
    # Principal Ray 3: through F (-12,0) -> hits lens at y=hi_val -> emerges parallel
    ax.plot([-do, 0, di_val + 4], [ho, hi_val, hi_val], color="#2A9D8F", lw=1.8, ls="--")

    # Dimension arrows
    ax.annotate("", xy=(0, -6.5), xytext=(-do, -6.5), arrowprops=dict(arrowstyle="<->", lw=1.5, color="#333"))
    ax.text(-do / 2, -8.3, "d_o = 36 cm", ha="center", fontsize=13, fontweight="bold", color="#222")

    ax.annotate("", xy=(f, -3.6), xytext=(0, -3.6), arrowprops=dict(arrowstyle="<->", lw=1.4, color="#1D3557"))
    ax.text(f / 2, -5.2, "f = 12 cm", ha="center", fontsize=12, fontweight="bold", color="#1D3557")

    ax.annotate("", xy=(di_val, -7.2), xytext=(0, -7.2), arrowprops=dict(arrowstyle="<->", lw=1.5, color="#9D0208"))
    ax.text(di_val / 2, -9.1, "d_i = ?", ha="center", fontsize=14, fontweight="bold", color="#9D0208")

    diag = fig_to_rgb(fig)
    plt.close(fig)

    q_tr = (
        "Odak uzaklığı f = 12 cm olan ince kenarlı merceğin önüne d_o = 36 cm uzaklıkta "
        "bir cisim yerleştirilmiştir. Şekildeki ışın diyagramına göre oluşan gerçek görüntünün "
        "merceğe uzaklığı d_i kaç cm'dir?"
    )
    img, _ = compose_exam_page(q_tr, diag, tag="Fizik • İnce Kenarlı Mercek")

    vdata = VisualData(
        visual_type="optics",
        seen_summary="Converging thin lens f=12 cm with object at d_o=36 cm forming real inverted image at d_i=?",
        geometry=[
            GeometryElement(id="f", kind="length", label="f", value=f, unit="cm", confidence=1.0),
            GeometryElement(id="d_o", kind="length", label="d_o", value=do, unit="cm", confidence=1.0),
            GeometryElement(id="d_i", kind="length", label="d_i", value=None, unit="cm", confidence=1.0),
        ],
        confidence=1.0,
    )
    formal = FormalProblem(
        kind="solve_equation",
        checkable=True,
        sympy_exprs=["1/12 = 1/36 + 1/d_i"],
        variables=["d_i"],
        target_expr="d_i",
        quantities={"f": "12 cm", "d_o": "36 cm"},
        expected_unit="cm",
        tolerance_rel=0.02,
    )
    item = {
        "id": "vp10",
        "category": "physics",
        "visual_type": "optics",
        "subject": "physics",
        "topic": "İnce kenarlı mercek ve ışın diyagramı",
        "difficulty": "medium",
        "lang": "tr",
        "image": "images/visual/vp10.png",
        "handdrawn": False,
        "latex": r"\frac{1}{f} = \frac{1}{d_o} + \frac{1}{d_i},\; f = 12\text{ cm},\; d_o = 36\text{ cm} \Rightarrow d_i = ?",
        "plain_text": q_tr,
        "gold_visual_data": vdata.model_dump(),
        "answer": {"value": round(di_val, 4), "expr": None, "unit": "cm", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": formal.model_dump(),
    }
    return item, img


def build_vp11() -> tuple[dict[str, Any], np.ndarray]:
    """vp11: Concave mirror ray diagram (f=15 cm, d_o=20 cm) -> find magnification magnitude |m|, augmented light."""
    f = 15.0
    do = 20.0
    ho = 5.0
    di_sym = sp.Symbol("d_i", positive=True)
    di_val = float(sp.solve(sp.Eq(1 / sp.Rational(15), 1 / sp.Rational(20) + 1 / di_sym), di_sym)[0])
    mag_abs = abs(-di_val / do)
    hi_val = -ho * (di_val / do)

    fig, ax = make_diagram_fig(1160, 560)
    ax.set_xlim(-68, 12)
    ax.set_ylim(-20, 14)
    ax.set_aspect("equal")
    ax.axis("off")

    # Optical axis
    ax.plot([-66, 8], [0, 0], color="#333", lw=1.6, ls="-.")

    # Concave mirror arc centered at (-R, 0) = (-30, 0) with radius 30, spanning angles -26..+26 deg
    R = 2 * f
    angs = np.linspace(math.radians(-26), math.radians(26), 80)
    mx = -R + R * np.cos(angs)
    my = R * np.sin(angs)
    ax.plot(mx, my, color="#1D3557", lw=3.6)
    # Reflective backing hatch
    for a_h in np.linspace(math.radians(-24), math.radians(24), 14):
        px = -R + R * math.cos(a_h)
        py = R * math.sin(a_h)
        ax.plot([px, px + 2.2], [py, py + 1.0], color="#777", lw=1.2)
    ax.text(3.5, 9.5, "Çukur\nAyna", ha="center", fontsize=12, fontweight="bold", color="#1D3557")

    # Focal point F (-15) and Center C (-30)
    for xpt, lbl in [(-f, "F"), (-R, "M")]:
        ax.plot(xpt, 0, "o", color="#1D3557", ms=7)
        ax.text(xpt, -2.5, lbl, ha="center", fontsize=14, fontweight="bold", color="#1D3557")

    # Object at x = -do = -20
    ax.annotate("", xy=(-do, ho), xytext=(-do, 0),
                arrowprops=dict(arrowstyle="-|>,head_width=0.38,head_length=0.65", lw=3.0, color="#2D6A4F"))
    ax.text(-do, ho + 1.5, "Cisim", ha="center", fontsize=13, fontweight="bold", color="#2D6A4F")

    # Magnified inverted image at x = -di = -60
    ax.annotate("", xy=(-di_val, hi_val), xytext=(-di_val, 0),
                arrowprops=dict(arrowstyle="-|>,head_width=0.4,head_length=0.7", lw=3.0, color="#9D0208"))
    ax.text(-di_val, hi_val - 2.6, "Görüntü", ha="center", fontsize=13, fontweight="bold", color="#9D0208")

    # Ray 1: parallel from object tip to mirror at y=ho -> reflects through F (-15, 0) to (-60, -15)
    xm1 = -R + math.sqrt(R**2 - ho**2)
    ax.plot([-do, xm1], [ho, ho], color="#E63946", lw=1.9)
    ax.plot([xm1, -di_val], [ho, hi_val], color="#E63946", lw=1.9)

    # Ray 2: from object tip to vertex (0, 0) -> reflects symmetrically to (-60, -15)
    ax.plot([-do, 0], [ho, 0], color="#F4A261", lw=1.9)
    ax.plot([0, -di_val], [0, hi_val], color="#F4A261", lw=1.9)

    # Dimension lines
    ax.annotate("", xy=(0, 9.2), xytext=(-f, 9.2), arrowprops=dict(arrowstyle="<->", lw=1.5, color="#1D3557"))
    ax.text(-f / 2, 10.6, "f = 15 cm", ha="center", fontsize=13, fontweight="bold", color="#1D3557")

    ax.annotate("", xy=(0, -6.0), xytext=(-do, -6.0), arrowprops=dict(arrowstyle="<->", lw=1.5, color="#2D6A4F"))
    ax.text(-do / 2, -8.3, "d_o = 20 cm", ha="center", fontsize=13, fontweight="bold", color="#2D6A4F")

    diag = fig_to_rgb(fig)
    plt.close(fig)

    q_tr = (
        "Odak uzaklığı f = 15 cm olan çukur aynanın önüne d_o = 20 cm uzaklıkta bir cisim "
        "yerleştirilmiştir. Oluşan görüntünün boyca büyütme oranının büyüklüğünü (|m|) hesaplayınız."
    )
    img, _ = compose_exam_page(q_tr, diag, tag="Fizik • Çukur Ayna ve Büyütme")
    img = augment(img, seed=111, strength="light")

    vdata = VisualData(
        visual_type="optics",
        seen_summary="Concave mirror f=15 cm with object at d_o=20 cm forming real magnified inverted image",
        geometry=[
            GeometryElement(id="f", kind="length", label="f", value=f, unit="cm", confidence=1.0),
            GeometryElement(id="d_o", kind="length", label="d_o", value=do, unit="cm", confidence=1.0),
        ],
        confidence=1.0,
    )
    formal = FormalProblem(
        kind="evaluate",
        checkable=True,
        quantities={"f": "15 cm", "d_o": "20 cm"},
        target_expr="abs(-1/(1/f - 1/d_o) / d_o)",
        expected_unit="",
        tolerance_rel=0.02,
    )
    item = {
        "id": "vp11",
        "category": "physics",
        "visual_type": "optics",
        "subject": "physics",
        "topic": "Çukur ayna ışın diyagramı ve büyütme oranı",
        "difficulty": "hard",
        "lang": "tr",
        "image": "images/visual/vp11.png",
        "handdrawn": False,
        "latex": r"f = 15\text{ cm},\; d_o = 20\text{ cm} \Rightarrow |m| = \left|-\frac{d_i}{d_o}\right|",
        "plain_text": q_tr,
        "gold_visual_data": vdata.model_dump(),
        "answer": {"value": round(mag_abs, 4), "expr": None, "unit": "", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": formal.model_dump(),
    }
    return item, img


def build_vp12() -> tuple[dict[str, Any], np.ndarray]:
    """vp12: Magnetic field drawing (right-hand rule F = q(v x B)) -> multiple choice."""
    q_sign = +1.0
    v_vec = np.array([1.0, 0.0, 0.0])   # +x (right)
    b_vec = np.array([0.0, 0.0, -1.0])  # -z (into page)
    f_vec = q_sign * np.cross(v_vec, b_vec)  # [0, +1, 0] -> +y (upward)
    assert np.allclose(f_vec, [0.0, 1.0, 0.0])

    fig, ax = make_diagram_fig(1160, 500)
    ax.set_xlim(-1.0, 11.0)
    ax.set_ylim(-0.6, 4.8)
    ax.set_aspect("equal")
    ax.axis("off")

    # Magnetic field region box
    box = patches.FancyBboxPatch((2.6, 0.3), 7.2, 3.8, boxstyle="round,pad=0.12",
                                 fc="#EDF2FB", ec="#457B9D", lw=2.2, ls="--")
    ax.add_patch(box)

    # Grid of '×' (into page) symbols
    for gx in np.linspace(3.4, 9.0, 6):
        for gy in np.linspace(0.95, 3.45, 4):
            ax.plot(gx, gy, marker="x", ms=12, mew=2.3, color="#1D3557")

    ax.text(6.2, 4.35, "Düzgün Manyetik Alan  B  (⊗ sayfa düzleminden içeri)",
            ha="center", fontsize=14, fontweight="bold", color="#1D3557")

    # Moving positive charge +q entering from left
    qx, qy = 1.1, 2.2
    circ = patches.Circle((qx, qy), 0.42, fc="#E63946", ec="#780000", lw=2.2, zorder=4)
    ax.add_patch(circ)
    ax.text(qx, qy, "+q", ha="center", va="center", fontsize=15, fontweight="bold", color="white", zorder=5)

    # Velocity vector v (+x)
    ax.annotate("", xy=(3.55, qy), xytext=(qx + 0.45, qy),
                arrowprops=dict(arrowstyle="-|>,head_width=0.45,head_length=0.8", lw=3.2, color="#D62828"), zorder=5)
    ax.text(2.05, qy + 0.48, "v", ha="center", fontsize=17, fontweight="bold", style="italic", color="#D62828")

    # Coordinate axes legend at bottom-left
    ox, oy = 0.2, 0.4
    ax.annotate("", xy=(ox + 1.0, oy), xytext=(ox, oy), arrowprops=dict(arrowstyle="->", lw=1.8, color="#333"))
    ax.annotate("", xy=(ox, oy + 1.0), xytext=(ox, oy), arrowprops=dict(arrowstyle="->", lw=1.8, color="#333"))
    ax.text(ox + 1.12, oy, "+x", va="center", fontsize=12, fontweight="bold", color="#333")
    ax.text(ox, oy + 1.15, "+y", ha="center", fontsize=12, fontweight="bold", color="#333")

    diag = fig_to_rgb(fig)
    plt.close(fig)

    q_tr = (
        "Pozitif (+q) yüklü bir parçacık, +x yönünde v hızıyla sayfa düzleminden içeri doğru "
        "(⊗, -z yönünde) yönelmiş düzgün B manyetik alanına girmektedir. Parçacığa alana girdiği "
        "anda etki eden manyetik kuvvetin yönü aşağıdakilerden hangisidir?"
    )
    choices = [
        "A) +y yönünde (yukarı)",
        "B) -y yönünde (aşağı)",
        "C) +x yönünde (sağa)",
        "D) Sayfa düzleminden dışarı (+z yönünde)",
    ]
    img, _ = compose_exam_page(q_tr, diag, tag="Fizik • Manyetik Kuvvet (Sağ El Kuralı)", choices=choices)
    img = augment(img, seed=112, strength="light")

    vdata = VisualData(
        visual_type="magnetic_field",
        seen_summary="Positive charge +q moving in +x direction enters uniform magnetic field B directed into the page (-z)",
        vectors=[
            Vector(id="v", label="v", magnitude=None, unit="m/s", direction_deg=0.0,
                   direction_text="+x (right)", application_point="charge_+q", confidence=1.0),
            Vector(id="B", label="B", magnitude=None, unit="T", direction_deg=None,
                   direction_text="-z (into page)", application_point="field_region", confidence=1.0),
        ],
        confidence=1.0,
    )
    formal = FormalProblem(
        kind="none",
        checkable=False,
        note="Right-hand rule: F = q*(v x B) = (+1)*((1,0,0) x (0,0,-1)) = (0,+1,0) -> +y (choice A)",
    )
    item = {
        "id": "vp12",
        "category": "physics",
        "visual_type": "magnetic_field",
        "subject": "physics",
        "topic": "Manyetik kuvvet ve sağ el kuralı",
        "difficulty": "easy",
        "lang": "tr",
        "image": "images/visual/vp12.png",
        "handdrawn": False,
        "latex": r"\vec{F} = q(\vec{v} \times \vec{B}),\; q>0,\; \vec{v} \parallel +\hat{x},\; \vec{B} \parallel -\hat{z}",
        "plain_text": q_tr + " " + " ".join(choices),
        "gold_visual_data": vdata.model_dump(),
        "answer": {"value": None, "expr": None, "unit": "", "choice": "A", "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": formal.model_dump(),
    }
    return item, img


# ---------------------------------------------------------------------------
# Main runner + strict validation
# ---------------------------------------------------------------------------

def generate_all() -> list[dict[str, Any]]:
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    builders = [
        build_vp01,
        build_vp02,
        build_vp03,
        build_vp04,
        build_vp05,
        build_vp06,
        build_vp07,
        build_vp08,
        build_vp09,
        build_vp10,
        build_vp11,
        build_vp12,
    ]

    items: list[dict[str, Any]] = []
    for builder in builders:
        item, bgr_img = builder()
        # Validate schemas strictly
        VisualData.model_validate(item["gold_visual_data"])
        FormalProblem.model_validate(item["formal"])
        # Validate pint unit if non-empty
        unit = item["answer"]["unit"]
        if unit:
            UREG.parse_units(unit)
        # Validate expected_unreadable IDs exist in gold_visual_data
        vd = VisualData.model_validate(item["gold_visual_data"])
        all_ids = (
            {v.id for v in vd.vectors}
            | {c.id for c in vd.circuit}
            | {g.id for g in vd.geometry}
            | {a.id for a in vd.axes}
            | {p.id for p in vd.points_and_curves}
        )
        for uid in item["expected_unreadable"]:
            assert uid in all_ids, f"{item['id']}: unreadable id '{uid}' not found in gold_visual_data"

        out_path = EVALS_DIR / item["image"]
        ok = cv2.imwrite(str(out_path), bgr_img)
        assert ok, f"Failed to save {out_path}"
        items.append(item)

    yaml_path = DATA_DIR / "physics.yaml"
    with open(yaml_path, "w", encoding="utf-8") as f:
        yaml.safe_dump(items, f, allow_unicode=True, sort_keys=False)

    print(f"Generated {len(items)} visual physics items -> {yaml_path}")
    for it in items:
        ans = it["answer"]
        val_str = f"{ans['value']} {ans['unit']}".strip() if ans["value"] is not None else f"choice={ans['choice']}"
        print(f"  {it['id']}: {it['visual_type']:15s} | ans={val_str:14s} | unreadable={it['expected_unreadable']}")
    return items


if __name__ == "__main__":
    generate_all()
