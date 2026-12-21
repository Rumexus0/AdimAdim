"""Generator for visual/table_multipart golden dataset (vt01..vt12).

Run from backend/:
    .\\.venv\\Scripts\\python -m evals.generators.visual_tables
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
import numpy as np
import pint
import sympy as sp
import yaml

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.schemas.formal import FormalPart, FormalProblem  # noqa: E402
from app.schemas.visual import (  # noqa: E402
    DataTable,
    PointOrCurve,
    ReadValue,
    Unreadable,
    VisualData,
)
from evals.generators.augment import augment, blot  # noqa: E402

EVALS_DIR = BACKEND_DIR / "evals"
DATASET_PATH = EVALS_DIR / "datasets" / "visual" / "table_multipart.yaml"
IMAGES_DIR = EVALS_DIR / "images" / "visual"

UREG = pint.UnitRegistry()

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "mathtext.fontset": "dejavusans",
})


def _fig_to_bgr(fig: plt.Figure) -> np.ndarray:
    fig.canvas.draw()
    w, h = fig.canvas.get_width_height()
    rgba = np.frombuffer(fig.canvas.buffer_rgba(), dtype=np.uint8).reshape(h, w, 4)
    return cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGR)


def _text_bbox_px(fig: plt.Figure, artist: Any, pad: int = 4) -> tuple[int, int, int, int]:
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


def _render_table_card(
    q_num: str,
    stem: str,
    table_title: str,
    headers: list[str],
    rows: list[list[str]],
    sub_lines: list[str] | None = None,
    choices: list[str] | None = None,
    figsize: tuple[float, float] = (10.5, 8.4),
    dpi: int = 120,
    blot_cell: tuple[int, int] | None = None,
) -> tuple[np.ndarray, tuple[int, int, int, int] | None]:
    """Render an exam-style card with stem, styled table, and sub-parts or MCQ choices."""
    fig = plt.figure(figsize=figsize, dpi=dpi, facecolor="#FDFDFB")

    # Header stem
    wrapped_stem = textwrap.fill(stem, width=78)
    stem_lines = wrapped_stem.count("\n") + 1
    fig.text(0.055, 0.945, f"{q_num}.", fontsize=15, fontweight="bold", color="#1A365D", va="top", ha="left")
    fig.text(0.105, 0.945, wrapped_stem, fontsize=13.5, color="#1A1A1A", va="top", ha="left", linespacing=1.36)

    # Table title
    title_y = 0.925 - 0.042 * stem_lines - 0.02
    fig.text(0.5, title_y, table_title, fontsize=12.5, fontweight="bold", color="#1E3A8A", ha="center", va="top")

    # Determine table axes rectangle
    n_rows_total = len(rows) + 1
    tbl_h = min(0.42, max(0.24, 0.072 * n_rows_total))
    tbl_top = title_y - 0.035
    tbl_bottom = tbl_top - tbl_h
    ax_tbl = fig.add_axes([0.07, tbl_bottom, 0.86, tbl_h])
    ax_tbl.axis("off")

    tbl = ax_tbl.table(
        cellText=rows,
        colLabels=headers,
        loc="center",
        cellLoc="center",
        colLoc="center",
        bbox=[0.0, 0.0, 1.0, 1.0],
    )
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(12.0)

    n_cols = len(headers)
    for col_idx in range(n_cols):
        cell = tbl[(0, col_idx)]
        cell.set_facecolor("#1E3A5F")
        cell.set_edgecolor("#CBD5E1")
        cell.set_linewidth(1.1)
        cell.get_text().set_color("#FFFFFF")
        cell.get_text().set_fontweight("bold")
    for row_idx in range(len(rows)):
        bg = "#F8FAFC" if row_idx % 2 == 1 else "#FFFFFF"
        for col_idx in range(n_cols):
            cell = tbl[(row_idx + 1, col_idx)]
            cell.set_facecolor(bg)
            cell.set_edgecolor("#CBD5E1")
            cell.set_linewidth(1.0)
            cell.get_text().set_color("#111827")
            if col_idx == 0:
                cell.get_text().set_fontweight("bold")

    # Lower section: multi-part questions or MCQ choices
    y_cursor = tbl_bottom - 0.045
    if sub_lines:
        for line in sub_lines:
            w_line = textwrap.fill(line, width=82, subsequent_indent="    ")
            n_l = w_line.count("\n") + 1
            fig.text(0.07, y_cursor, w_line, fontsize=12.8, color="#111827", va="top", ha="left", linespacing=1.35)
            y_cursor -= 0.040 * n_l + 0.018

    if choices:
        # Layout choices neatly (2 rows or 1 row if short)
        if max(len(c) for c in choices) <= 18:
            xs = np.linspace(0.09, 0.86, len(choices))
            for cx, ch in zip(xs, choices):
                fig.text(float(cx), y_cursor - 0.01, ch, fontsize=13.0, fontweight="bold", color="#1E293B", va="top", ha="left")
        else:
            # 2 columns
            for idx, ch in enumerate(choices):
                col = idx % 2
                row = idx // 2
                cx = 0.09 if col == 0 else 0.53
                cy = y_cursor - 0.01 - row * 0.062
                fig.text(cx, cy, ch, fontsize=12.8, fontweight="bold", color="#1E293B", va="top", ha="left")

    blot_bbox: tuple[int, int, int, int] | None = None
    if blot_cell is not None:
        r_idx, c_idx = blot_cell
        # matplotlib table row 0 is header, so data row r_idx is table row r_idx + 1
        target_text = tbl[(r_idx + 1, c_idx)].get_text()
        blot_bbox = _text_bbox_px(fig, target_text, pad=4)

    bgr = _fig_to_bgr(fig)
    plt.close(fig)
    return bgr, blot_bbox


def _save_table_image(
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

    # ------------------------------------------------------------------
    # vt01: Physics Hooke's law measurement table, multi-part (a)(b)(c) (clean, TR)
    # ------------------------------------------------------------------
    g_val = 10.0 * UREG("m/s**2")
    masses_1 = [0.2, 0.4, 0.6, 0.8]
    exts_cm_1 = [4.0, 8.0, 12.0, 16.0]
    ks_1 = [float(((m * UREG.kg * g_val) / (dx * UREG.cm)).to("N/m").magnitude) for m, dx in zip(masses_1, exts_cm_1)]
    k1 = float(np.mean(ks_1))
    dx1_b = float(((1.5 * UREG.kg * g_val) / (k1 * UREG("N/m"))).to("m").magnitude)
    e1_c = float((0.5 * (k1 * UREG("N/m")) * (dx1_b * UREG.m) ** 2).to("J").magnitude)

    stem1 = "Bir yayın ucuna asılan kütleler (m) ve yayın uzama miktarları (Δx) aşağıdaki deney tablosunda verilmiştir (g = 10 m/s²)."
    headers1 = ["Deney", "Kütle, m (kg)", "Uzama, Δx (cm)"]
    rows1 = [[str(i + 1), f"{m:.1f}", f"{dx:.1f}"] for i, (m, dx) in enumerate(zip(masses_1, exts_cm_1))]
    parts_txt1 = [
        "(a) Tablodaki verilere göre yay sabitini k (N/m) hesaplayınız.",
        "(b) (a) şıkkında bulduğunuz k değerini kullanarak yaya 1,5 kg kütle asıldığında uzama miktarını (m) bulunuz.",
        "(c) (b) şıkkındaki uzama durumunda yayda depolanan esneklik potansiyel enerjisini (J) hesaplayınız.",
    ]
    bgr, _ = _render_table_card("1", stem1, "Tablo 1: Yay Uzama Ölçümleri", headers1, rows1, sub_lines=parts_txt1)
    img1 = _save_table_image("vt01", bgr, None, 301)
    vd1 = VisualData(
        visual_type="table",
        seen_summary="Kütle (0.2–0.8 kg) ve yay uzama (4.0–16.0 cm) deney ölçüm tablosu.",
        tables=[DataTable(id="table_1", title="Tablo 1: Yay Uzama Ölçümleri", headers=headers1, rows=rows1, units=[None, "kg", "cm"], confidence=1.0)],
        scale_reliable=True,
        confidence=1.0,
    )
    fp1 = FormalProblem(
        kind="numeric_with_units",
        checkable=True,
        quantities={"g": "10 m/s**2", "m1": "0.2 kg", "dx1": "4 cm", "m_new": "1.5 kg"},
        parts=[
            FormalPart(label="a", kind="numeric_with_units", target_expr="m1 * g / dx1", expected_unit="N/m"),
            FormalPart(label="b", kind="numeric_with_units", target_expr="m_new * g / 50", expected_unit="m"),
            FormalPart(label="c", kind="numeric_with_units", target_expr="0.5 * 50 * 0.3**2", expected_unit="J"),
        ],
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vt01",
        "category": "table_multipart",
        "visual_type": "table",
        "subject": "physics",
        "topic": "Hooke yasası ve yay enerjisi",
        "difficulty": "medium",
        "lang": "tr",
        "image": img1,
        "handdrawn": False,
        "latex": r"\text{Yay ölçüm tablosuna göre: (a) } k\text{ (N/m), (b) } m=1{,}5\text{ kg için } \Delta x\text{ (m), (c) } E_p\text{ (J) bulunuz.}",
        "plain_text": stem1 + " " + " ".join(parts_txt1),
        "gold_visual_data": vd1.model_dump(),
        "answer": {
            "value": None,
            "expr": None,
            "unit": "",
            "choice": None,
            "parts": [
                {"label": "a", "value": k1, "unit": "N/m"},
                {"label": "b", "value": dx1_b, "unit": "m"},
                {"label": "c", "value": e1_c, "unit": "J"},
            ],
        },
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp1.model_dump(),
    })

    # ------------------------------------------------------------------
    # vt02: Chemistry solution molarity & neutralization, multi-part (a)(b) (augmented light, TR)
    # ------------------------------------------------------------------
    m_naoh = 16.0 * UREG.g
    M_naoh = 40.0 * UREG("g/mol")
    V_naoh = 0.5 * UREG.L
    conc_naoh = float(((m_naoh / M_naoh) / V_naoh).to("mol/L").magnitude)
    mol_hcl = float(((conc_naoh * UREG("mol/L")) * (250.0 * UREG.mL)).to("mol").magnitude)

    stem2 = "Laboratuvarda hazırlanan üç sulu çözeltiye ait kütle, mol kütlesi ve hacim değerleri tabloda verilmiştir."
    headers2 = ["Çözelti", "Çözünen Kütlesi (g)", "Mol Kütlesi (g/mol)", "Çözelti Hacmi (L)"]
    rows2 = [
        ["NaOH", "16.0", "40.0", "0.5"],
        ["KOH", "28.0", "56.0", "1.0"],
        ["HCl", "7.3", "36.5", "0.4"],
    ]
    parts_txt2 = [
        "(a) NaOH çözeltisinin molar derişimini (mol/L) hesaplayınız.",
        "(b) (a) şıkkında bulduğunuz derişimdeki NaOH çözeltisinden 250 mL alınıp tamamen nötralleştirilmek istenirse kaç mol HCl gerekir?",
    ]
    bgr, _ = _render_table_card("2", stem2, "Tablo 2: Sulu Çözeltiler", headers2, rows2, sub_lines=parts_txt2)
    img2 = _save_table_image("vt02", bgr, "light", 302)
    vd2 = VisualData(
        visual_type="table",
        seen_summary="NaOH, KOH ve HCl çözeltilerinin kütle, mol kütlesi ve hacim değerlerini içeren karşılaştırma tablosu.",
        tables=[DataTable(id="table_1", title="Tablo 2: Sulu Çözeltiler", headers=headers2, rows=rows2, units=[None, "g", "g/mol", "L"], confidence=1.0)],
        scale_reliable=True,
        confidence=1.0,
    )
    fp2 = FormalProblem(
        kind="stoichiometry",
        checkable=True,
        quantities={"m_NaOH": "16.0 g", "M_NaOH": "40.0 g/mol", "V_NaOH": "0.5 L", "V_sample": "0.25 L"},
        parts=[
            FormalPart(label="a", kind="numeric_with_units", target_expr="(m_NaOH / M_NaOH) / V_NaOH", expected_unit="mol/L"),
            FormalPart(label="b", kind="numeric_with_units", target_expr="0.8 * 0.25", expected_unit="mol"),
        ],
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vt02",
        "category": "table_multipart",
        "visual_type": "table",
        "subject": "chemistry",
        "topic": "molarite ve nötralleşme",
        "difficulty": "medium",
        "lang": "tr",
        "image": img2,
        "handdrawn": False,
        "latex": r"\text{Tablodaki NaOH çözeltisi için: (a) molar derişimi (mol/L), (b) } 250\text{ mL örneği nötralleştirmek için gereken HCl mol sayısını bulunuz.}",
        "plain_text": stem2 + " " + " ".join(parts_txt2),
        "gold_visual_data": vd2.model_dump(),
        "answer": {
            "value": None,
            "expr": None,
            "unit": "",
            "choice": None,
            "parts": [
                {"label": "a", "value": conc_naoh, "unit": "mol/L"},
                {"label": "b", "value": mol_hcl, "unit": "mol"},
            ],
        },
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp2.model_dump(),
    })

    # ------------------------------------------------------------------
    # vt03: Math frequency table, multi-part (a)(b)(c) (clean, TR)
    # ------------------------------------------------------------------
    pages3 = np.array([10, 20, 30, 40, 50], dtype=float)
    freqs3 = np.array([3, 5, 6, 4, 2], dtype=float)
    total3 = float(np.sum(freqs3))
    mean3 = float(np.sum(pages3 * freqs3) / total3)
    pct_above3 = float(np.sum(freqs3[pages3 > mean3]) / total3 * 100.0)

    stem3 = "Bir sınıftaki öğrencilerin günde okudukları sayfa sayılarının dağılımı aşağıdaki sıklık tablosunda verilmiştir."
    headers3 = ["Günlük Sayfa Sayısı", "Öğrenci Sayısı"]
    rows3 = [[str(int(p)), str(int(f))] for p, f in zip(pages3, freqs3)]
    parts_txt3 = [
        "(a) Sınıftaki toplam öğrenci sayısını bulunuz.",
        "(b) (a) şıkkındaki sonucu kullanarak günlük okunan sayfa sayısının aritmetik ortalamasını bulunuz.",
        "(c) Ortalamanın üzerinde sayfa okuyan öğrencilerin sınıfın yüzde kaçını (%) oluşturduğunu hesaplayınız.",
    ]
    bgr, _ = _render_table_card("3", stem3, "Tablo 3: Günlük Kitap Okuma Dağılımı", headers3, rows3, sub_lines=parts_txt3)
    img3 = _save_table_image("vt03", bgr, None, 303)
    vd3 = VisualData(
        visual_type="table",
        seen_summary="Günlük sayfa sayısı (10–50) ve öğrenci frekanslarını (3, 5, 6, 4, 2) içeren tablo.",
        tables=[DataTable(id="table_1", title="Tablo 3: Günlük Kitap Okuma Dağılımı", headers=headers3, rows=rows3, units=[None, None], confidence=1.0)],
        scale_reliable=True,
        confidence=1.0,
    )
    fp3 = FormalProblem(
        kind="evaluate",
        checkable=True,
        parts=[
            FormalPart(label="a", kind="evaluate", target_expr="3 + 5 + 6 + 4 + 2"),
            FormalPart(label="b", kind="evaluate", target_expr="(10*3 + 20*5 + 30*6 + 40*4 + 50*2) / 20"),
            FormalPart(label="c", kind="evaluate", target_expr="(6 + 4 + 2) / 20 * 100", expected_unit="percent"),
        ],
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vt03",
        "category": "table_multipart",
        "visual_type": "table",
        "subject": "math",
        "topic": "sıklık tablosu ve aritmetik ortalama",
        "difficulty": "easy",
        "lang": "tr",
        "image": img3,
        "handdrawn": False,
        "latex": r"\text{Sıklık tablosuna göre: (a) toplam öğrenci sayısı, (b) aritmetik ortalama, (c) ortalama üstü yüzdeyi bulunuz.}",
        "plain_text": stem3 + " " + " ".join(parts_txt3),
        "gold_visual_data": vd3.model_dump(),
        "answer": {
            "value": None,
            "expr": None,
            "unit": "",
            "choice": None,
            "parts": [
                {"label": "a", "value": total3, "unit": ""},
                {"label": "b", "value": mean3, "unit": ""},
                {"label": "c", "value": pct_above3, "unit": "percent"},
            ],
        },
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp3.model_dump(),
    })

    # ------------------------------------------------------------------
    # vt04: Physics resistor comparison table, MCQ (augmented medium, TR)
    # ------------------------------------------------------------------
    res_data4 = [("R₁", 12.0, 3.0), ("R₂", 18.0, 2.0), ("R₃", 24.0, 4.0), ("R₄", 15.0, 5.0)]
    r_vals4 = [(name, v / i, v * i) for name, v, i in res_data4]
    max_r_item = max(r_vals4, key=lambda t: t[1])
    power4 = float(max_r_item[2])
    assert max_r_item[0] == "R₂"

    stem4 = "Dört farklı direncin uçları arasındaki gerilim (V) ve üzerlerinden geçen akım (I) değerleri tabloda verilmiştir. En büyük dirence sahip eleman ve harcadığı elektriksel güç kaç W'tır?"
    headers4 = ["Direnç", "Gerilim, V (V)", "Akım, I (A)"]
    rows4 = [[n, f"{v:.0f}", f"{i:.0f}"] for n, v, i in res_data4]
    choices4 = ["A) R₁, 36 W", "B) R₂, 36 W", "C) R₃, 96 W", "D) R₂, 18 W", "E) R₄, 75 W"]
    bgr, _ = _render_table_card("4", stem4, "Tablo 4: Direnç Ölçüm Değerleri", headers4, rows4, choices=choices4)
    img4 = _save_table_image("vt04", bgr, "medium", 304)
    vd4 = VisualData(
        visual_type="table",
        seen_summary="R1–R4 dirençlerinin gerilim (V) ve akım (A) değerlerini gösteren ölçüm tablosu ve A–E şıkları.",
        tables=[DataTable(id="table_1", title="Tablo 4: Direnç Ölçüm Değerleri", headers=headers4, rows=rows4, units=[None, "V", "A"], confidence=1.0)],
        scale_reliable=True,
        confidence=1.0,
    )
    fp4 = FormalProblem(
        kind="numeric_with_units",
        checkable=True,
        quantities={"V2": "18 V", "I2": "2 A"},
        target_expr="V2 * I2",
        expected_unit="W",
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vt04",
        "category": "table_multipart",
        "visual_type": "table",
        "subject": "physics",
        "topic": "Ohm yasası ve elektriksel güç",
        "difficulty": "easy",
        "lang": "tr",
        "image": img4,
        "handdrawn": False,
        "latex": r"\text{Tablodaki verilere göre en büyük direnç hangisidir ve elektriksel gücü kaç W'tır?}",
        "plain_text": stem4 + " " + " ".join(choices4),
        "gold_visual_data": vd4.model_dump(),
        "answer": {"value": power4, "expr": None, "unit": "W", "choice": "B", "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp4.model_dump(),
    })

    # ------------------------------------------------------------------
    # vt05: Chemistry/Calorimetry table, multi-part (a)(b) (BLOTTED cell_r1_c3, clean, TR)
    # ------------------------------------------------------------------
    q_al = float((500.0 * UREG.g * 0.9 * UREG("J/(g*delta_degC)") * 40.0 * UREG.delta_degC).to("J").magnitude)
    q_cu = float((400.0 * UREG.g * 0.4 * UREG("J/(g*delta_degC)") * 50.0 * UREG.delta_degC).to("J").magnitude)
    q_sum_kj = float(((q_al + q_cu) * UREG.J).to("kJ").magnitude)

    stem5 = "Üç farklı maddenin kütlesi (m), öz ısısı (c) ve sıcaklık değişimi (ΔT) aşağıdaki ısıtma deneyinde ölçülmüştür."
    headers5 = ["Madde", "Kütle, m (g)", "Öz Isı, c (J/g·°C)", "ΔT (°C)"]
    rows5 = [
        ["Su", "200", "4.2", "25"],
        ["Alüminyum", "500", "0.9", "40"],
        ["Bakır", "400", "0.4", "50"],
    ]
    parts_txt5 = [
        "(a) Alüminyum örneğinin aldığı ısı enerjisini (Q = m·c·ΔT) Joule (J) cinsinden hesaplayınız.",
        "(b) (a) şıkkında bulduğunuz ısıyı kilojoule (kJ) cinsine çevirip Bakır örneğinin aldığı ısı ile toplayınız (kJ).",
    ]
    bgr, blot_box5 = _render_table_card("5", stem5, "Tablo 5: Kalorimetri Ölçümleri", headers5, rows5, sub_lines=parts_txt5, blot_cell=(1, 3))
    img5 = _save_table_image("vt05", bgr, None, 305, blot_bbox=blot_box5)
    vd5 = VisualData(
        visual_type="table",
        seen_summary="Su, Alüminyum ve Bakır için kütle, öz ısı ve ΔT tablosu; Alüminyum satırındaki ΔT hücresi lekeli.",
        tables=[DataTable(id="table_1", title="Tablo 5: Kalorimetri Ölçümleri", headers=headers5, rows=rows5, units=[None, "g", "J/(g*delta_degC)", "delta_degC"], confidence=0.8)],
        points_and_curves=[
            PointOrCurve(
                id="cell_group_al",
                kind="point",
                label="Alüminyum ΔT",
                values=[ReadValue(id="cell_r1_c3", label="Alüminyum ΔT", value=40.0, unit="delta_degC", confidence=0.0)],
                confidence=0.5,
            )
        ],
        unreadable=[
            Unreadable(
                id="cell_r1_c3",
                description="Alüminyum satırındaki sıcaklık değişimi (ΔT) hücresi mürekkep lekesi nedeniyle okunamıyor.",
                location_hint="Tablo 2. satır (Alüminyum), 4. sütun (ΔT)",
            )
        ],
        scale_reliable=True,
        confidence=0.65,
    )
    fp5 = FormalProblem(
        kind="numeric_with_units",
        checkable=True,
        quantities={"m_Al": "500 g", "c_Al": "0.9 J/(g*delta_degC)", "dT_Al": "40 delta_degC",
                    "m_Cu": "400 g", "c_Cu": "0.4 J/(g*delta_degC)", "dT_Cu": "50 delta_degC"},
        parts=[
            FormalPart(label="a", kind="numeric_with_units", target_expr="m_Al * c_Al * dT_Al", expected_unit="J"),
            FormalPart(label="b", kind="numeric_with_units", target_expr="(18000 + m_Cu * c_Cu * dT_Cu) / 1000", expected_unit="kJ"),
        ],
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vt05",
        "category": "table_multipart",
        "visual_type": "table",
        "subject": "chemistry",
        "topic": "öz ısı ve kalorimetri",
        "difficulty": "medium",
        "lang": "tr",
        "image": img5,
        "handdrawn": False,
        "latex": r"\text{Tablodaki verilere göre: (a) Alüminyumun aldığı ısı (J), (b) Alüminyum ve Bakırın aldığı toplam ısı (kJ) nedir?}",
        "plain_text": stem5 + " " + " ".join(parts_txt5),
        "gold_visual_data": vd5.model_dump(),
        "answer": {
            "value": None,
            "expr": None,
            "unit": "",
            "choice": None,
            "parts": [
                {"label": "a", "value": q_al, "unit": "J"},
                {"label": "b", "value": q_sum_kj, "unit": "kJ"},
            ],
        },
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": ["cell_r1_c3"],
        "formal": fp5.model_dump(),
    })

    # ------------------------------------------------------------------
    # vt06: Math linear function table, MCQ (augmented light, TR)
    # f(x) = 3x - 2 => f(10) = 28
    # ------------------------------------------------------------------
    xs6 = np.array([-1, 1, 3, 5], dtype=float)
    ys6 = 3.0 * xs6 - 2.0
    m6, b6 = np.polyfit(xs6, ys6, 1)
    ans6 = float(round(m6 * 10.0 + b6, 6))

    stem6 = "Aşağıdaki tabloda doğrusal bir f(x) fonksiyonunun bazı x değerlerine karşılık gelen görüntüleri verilmiştir. Buna göre f(10) değeri kaçtır?"
    headers6 = ["x", "-1", "1", "3", "5"]
    rows6 = [["f(x)", "-5", "1", "7", "13"]]
    choices6 = ["A) 25", "B) 26", "C) 28", "D) 30", "E) 32"]
    bgr, _ = _render_table_card("6", stem6, "Tablo 6: Doğrusal Fonksiyon Değerleri", headers6, rows6, choices=choices6)
    img6 = _save_table_image("vt06", bgr, "light", 306)
    vd6 = VisualData(
        visual_type="table",
        seen_summary="x = -1, 1, 3, 5 için f(x) = -5, 1, 7, 13 değerlerini içeren tablo ve A–E şıkları.",
        tables=[DataTable(id="table_1", title="Tablo 6: Doğrusal Fonksiyon Değerleri", headers=headers6, rows=rows6, units=[None, None, None, None, None], confidence=1.0)],
        scale_reliable=True,
        confidence=1.0,
    )
    fp6 = FormalProblem(
        kind="evaluate",
        checkable=True,
        target_expr="3 * 10 - 2",
        tolerance_rel=0.01,
    )
    items.append({
        "id": "vt06",
        "category": "table_multipart",
        "visual_type": "table",
        "subject": "math",
        "topic": "tablodan doğrusal fonksiyon bulma",
        "difficulty": "easy",
        "lang": "tr",
        "image": img6,
        "handdrawn": False,
        "latex": r"\text{Tabloda değerleri verilen doğrusal } f(x) \text{ fonksiyonu için } f(10) \text{ kaçtır?}",
        "plain_text": stem6 + " " + " ".join(choices6),
        "gold_visual_data": vd6.model_dump(),
        "answer": {"value": ans6, "expr": None, "unit": "", "choice": "C", "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp6.model_dump(),
    })

    # ------------------------------------------------------------------
    # vt07: Chemistry atomic particles comparison table, MCQ (clean, TR)
    # ------------------------------------------------------------------
    particles7 = [
        ("X", 11, 12, 10),
        ("Y", 12, 12, 12),
        ("Z", 17, 18, 18),
        ("T", 11, 13, 11),
    ]
    mass_nums7 = {name: p + n for name, p, n, _ in particles7}
    max_mass_p = max(mass_nums7, key=mass_nums7.get)
    isotopes_x = [name for name, p, n, _ in particles7 if name != "X" and p == 11 and n != 12]
    assert max_mass_p == "Z" and isotopes_x == ["T"]

    stem7 = "Tabloda X, Y, Z ve T taneciklerinin proton, nötron ve elektron sayıları verilmiştir. Kütle numarası en büyük olan tanecik ile X'in izotopu olan tanecik sırasıyla hangileridir?"
    headers7 = ["Tanecik", "Proton (p⁺)", "Nötron (n⁰)", "Elektron (e⁻)"]
    rows7 = [[nm, str(p), str(n), str(e)] for nm, p, n, e in particles7]
    choices7 = ["A) Z ve Y", "B) Z ve T", "C) Y ve T", "D) T ve X", "E) Z ve X"]
    bgr, _ = _render_table_card("7", stem7, "Tablo 7: Atomaltı Tanecik Sayıları", headers7, rows7, choices=choices7)
    img7 = _save_table_image("vt07", bgr, None, 307)
    vd7 = VisualData(
        visual_type="table",
        seen_summary="X, Y, Z, T taneciklerinin proton, nötron ve elektron sayıları tablosu ve A–E şıkları.",
        tables=[DataTable(id="table_1", title="Tablo 7: Atomaltı Tanecik Sayıları", headers=headers7, rows=rows7, units=[None, None, None, None], confidence=1.0)],
        scale_reliable=True,
        confidence=1.0,
    )
    fp7 = FormalProblem(
        kind="evaluate",
        checkable=True,
        target_expr="17 + 18",
        note="Kütle numarası en büyük Z (A=35), X ile aynı proton sayısına (p=11) sahip izotop T -> B şıkkı.",
        tolerance_rel=0.01,
    )
    items.append({
        "id": "vt07",
        "category": "table_multipart",
        "visual_type": "table",
        "subject": "chemistry",
        "topic": "kütle numarası ve izotop kavramı",
        "difficulty": "easy",
        "lang": "tr",
        "image": img7,
        "handdrawn": False,
        "latex": r"\text{Tablodaki taneciklere göre kütle numarası en büyük olan tanecik ile X'in izotopu sırasıyla hangileridir?}",
        "plain_text": stem7 + " " + " ".join(choices7),
        "gold_visual_data": vd7.model_dump(),
        "answer": {"value": None, "expr": None, "unit": "", "choice": "B", "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp7.model_dump(),
    })

    # ------------------------------------------------------------------
    # vt08: Physics kinematics measurement table, multi-part (a)(b)(c) (augmented medium, TR)
    # t = [0, 2, 4, 6], v = [4, 10, 16, 22] => a = 3 m/s^2, v(10) = 34 m/s, x(0..10) = 190 m
    # ------------------------------------------------------------------
    t8 = np.array([0.0, 2.0, 4.0, 6.0])
    v8 = np.array([4.0, 10.0, 16.0, 22.0])
    a8 = float(np.polyfit(t8, v8, 1)[0])
    v8_10 = float(v8[0] + a8 * 10.0)
    dist8 = float(v8[0] * 10.0 + 0.5 * a8 * (10.0 ** 2))

    stem8 = "Doğrusal bir yolda sabit ivmeyle hızlanan bir aracın belirli anlardaki hız ölçümleri aşağıdaki tabloda verilmiştir."
    headers8 = ["Zaman, t (s)", "0", "2", "4", "6"]
    rows8 = [["Hız, v (m/s)", "4", "10", "16", "22"]]
    parts_txt8 = [
        "(a) Aracın sabit ivmesini a (m/s²) hesaplayınız.",
        "(b) (a) şıkkında bulduğunuz ivmeyi kullanarak aracın t = 10 s anındaki hızını (m/s) bulunuz.",
        "(c) Aracın 0–10 s zaman aralığında aldığı toplam yolu (m) hesaplayınız.",
    ]
    bgr, _ = _render_table_card("8", stem8, "Tablo 8: Hareketli Hız Ölçümleri", headers8, rows8, sub_lines=parts_txt8)
    img8 = _save_table_image("vt08", bgr, "medium", 308)
    vd8 = VisualData(
        visual_type="table",
        seen_summary="t = 0, 2, 4, 6 s anlarında v = 4, 10, 16, 22 m/s hız değerlerini gösteren hareket tablosu.",
        tables=[DataTable(id="table_1", title="Tablo 8: Hareketli Hız Ölçümleri", headers=headers8, rows=rows8, units=["s", None, None, None, None], confidence=1.0)],
        scale_reliable=True,
        confidence=1.0,
    )
    fp8 = FormalProblem(
        kind="numeric_with_units",
        checkable=True,
        quantities={"v0": "4 m/s", "v1": "10 m/s", "dt": "2 s", "t_end": "10 s"},
        parts=[
            FormalPart(label="a", kind="numeric_with_units", target_expr="(v1 - v0) / dt", expected_unit="m/s**2"),
            FormalPart(label="b", kind="numeric_with_units", target_expr="v0 + 3 * t_end", expected_unit="m/s"),
            FormalPart(label="c", kind="numeric_with_units", target_expr="v0 * t_end + 0.5 * 3 * t_end**2", expected_unit="m"),
        ],
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vt08",
        "category": "table_multipart",
        "visual_type": "table",
        "subject": "physics",
        "topic": "düzgün hızlanan doğrusal hareket",
        "difficulty": "medium",
        "lang": "tr",
        "image": img8,
        "handdrawn": False,
        "latex": r"\text{Hız ölçüm tablosuna göre: (a) ivme } a\text{ (m/s}^2\text{), (b) } v(10)\text{ (m/s), (c) } 0\text{--}10\text{ s toplam yol (m) nedir?}",
        "plain_text": stem8 + " " + " ".join(parts_txt8),
        "gold_visual_data": vd8.model_dump(),
        "answer": {
            "value": None,
            "expr": None,
            "unit": "",
            "choice": None,
            "parts": [
                {"label": "a", "value": a8, "unit": "m/s**2"},
                {"label": "b", "value": v8_10, "unit": "m/s"},
                {"label": "c", "value": dist8, "unit": "m"},
            ],
        },
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp8.model_dump(),
    })

    # ------------------------------------------------------------------
    # vt09: Math comparison pricing table, multi-part (a)(b) (clean, TR)
    # ------------------------------------------------------------------
    prices9 = np.array([45.0, 18.0, 12.0])
    ayse9 = np.array([4.0, 5.0, 3.0])
    berk9 = np.array([2.0, 8.0, 4.0])
    tot_ayse = float(np.dot(prices9, ayse9))
    diff9 = float(tot_ayse - np.dot(prices9, berk9))

    stem9 = "Bir kırtasiyedeki ürünlerin birim fiyatları ile Ayşe ve Berk'in aldıkları adetler aşağıdaki tabloda verilmiştir."
    headers9 = ["Ürün", "Birim Fiyat (TL)", "Ayşe (Adet)", "Berk (Adet)"]
    rows9 = [
        ["Defter", "45", "4", "2"],
        ["Kalem", "18", "5", "8"],
        ["Silgi", "12", "3", "4"],
    ]
    parts_txt9 = [
        "(a) Ayşe'nin kırtasiyeye ödediği toplam tutarı (TL) hesaplayınız.",
        "(b) (a) şıkkındaki sonucu kullanarak Ayşe'nin Berk'ten kaç TL fazla ödediğini bulunuz.",
    ]
    bgr, _ = _render_table_card("9", stem9, "Tablo 9: Kırtasiye Alışveriş Listesi", headers9, rows9, sub_lines=parts_txt9)
    img9 = _save_table_image("vt09", bgr, None, 309)
    vd9 = VisualData(
        visual_type="table",
        seen_summary="Defter (45 TL), Kalem (18 TL), Silgi (12 TL) birim fiyatları ile Ayşe ve Berk'in aldığı adetler tablosu.",
        tables=[DataTable(id="table_1", title="Tablo 9: Kırtasiye Alışveriş Listesi", headers=headers9, rows=rows9, units=[None, "TL", None, None], confidence=1.0)],
        scale_reliable=True,
        confidence=1.0,
    )
    fp9 = FormalProblem(
        kind="evaluate",
        checkable=True,
        parts=[
            FormalPart(label="a", kind="evaluate", target_expr="45*4 + 18*5 + 12*3"),
            FormalPart(label="b", kind="evaluate", target_expr="306 - (45*2 + 18*8 + 12*4)"),
        ],
        tolerance_rel=0.01,
    )
    items.append({
        "id": "vt09",
        "category": "table_multipart",
        "visual_type": "table",
        "subject": "math",
        "topic": "karşılaştırma tablosu ve problem çözme",
        "difficulty": "easy",
        "lang": "tr",
        "image": img9,
        "handdrawn": False,
        "latex": r"\text{Alışveriş tablosuna göre: (a) Ayşe'nin toplam harcaması (TL), (b) Ayşe ile Berk'in harcama farkı (TL) kaçtır?}",
        "plain_text": stem9 + " " + " ".join(parts_txt9),
        "gold_visual_data": vd9.model_dump(),
        "answer": {
            "value": None,
            "expr": None,
            "unit": "",
            "choice": None,
            "parts": [
                {"label": "a", "value": tot_ayse, "unit": ""},
                {"label": "b", "value": diff9, "unit": ""},
            ],
        },
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp9.model_dump(),
    })

    # ------------------------------------------------------------------
    # vt10: Chemistry HCl solutions pH table, multi-part (a)(b)(c) (augmented light, TR)
    # ------------------------------------------------------------------
    sols10 = [("Çözelti 1", 0.2, 0.02), ("Çözelti 2", 0.5, 0.005), ("Çözelti 3", 1.0, 0.001)]
    c1_10 = sols10[0][2] / sols10[0][1]
    c2_10 = sols10[1][2] / sols10[1][1]
    ph1_10 = float(-math.log10(c1_10))
    ph2_10 = float(-math.log10(c2_10))
    dph_10 = float(abs(ph2_10 - ph1_10))

    stem10 = "25 °C sıcaklıkta hazırlanan üç kuvvetli HCl (hidroklorik asit) çözeltisinin hacmi ve çözünen HCl mol sayısı tabloda verilmiştir."
    headers10 = ["Çözelti", "Hacim, V (L)", "Mol Sayısı, n(HCl) (mol)"]
    rows10 = [[nm, f"{v:.1f}", f"{n:.3f}"] for nm, v, n in sols10]
    parts_txt10 = [
        "(a) Çözelti 2'nin hidrojen iyonu derişimini [H⁺] (mol/L) hesaplayınız.",
        "(b) (a) şıkkında bulduğunuz [H⁺] değerini kullanarak Çözelti 2'nin pH değerini bulunuz.",
        "(c) Çözelti 1 ve Çözelti 2'nin pH değerleri arasındaki farkı (|pH₂ − pH₁|) hesaplayınız.",
    ]
    bgr, _ = _render_table_card("10", stem10, "Tablo 10: HCl Çözeltileri", headers10, rows10, sub_lines=parts_txt10)
    img10 = _save_table_image("vt10", bgr, "light", 310)
    vd10 = VisualData(
        visual_type="table",
        seen_summary="Üç HCl çözeltisinin hacim (L) ve mol sayısı (mol) verilerini içeren tablo.",
        tables=[DataTable(id="table_1", title="Tablo 10: HCl Çözeltileri", headers=headers10, rows=rows10, units=[None, "L", "mol"], confidence=1.0)],
        scale_reliable=True,
        confidence=1.0,
    )
    fp10 = FormalProblem(
        kind="ph",
        checkable=True,
        quantities={"V1": "0.2 L", "n1": "0.02 mol", "V2": "0.5 L", "n2": "0.005 mol"},
        parts=[
            FormalPart(label="a", kind="numeric_with_units", target_expr="n2 / V2", expected_unit="mol/L"),
            FormalPart(label="b", kind="ph", target_expr="-log(0.01, 10)"),
            FormalPart(label="c", kind="evaluate", target_expr="abs(2 - (-log(0.02/0.2, 10)))"),
        ],
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vt10",
        "category": "table_multipart",
        "visual_type": "table",
        "subject": "chemistry",
        "topic": "kuvvetli asitlerde pH hesabı",
        "difficulty": "hard",
        "lang": "tr",
        "image": img10,
        "handdrawn": False,
        "latex": r"\text{HCl çözelti tablosuna göre: (a) Çözelti 2 için } [\text{H}^+]\text{ (mol/L), (b) }\text{pH}_2\text{, (c) }|\text{pH}_2 - \text{pH}_1|\text{ nedir?}",
        "plain_text": stem10 + " " + " ".join(parts_txt10),
        "gold_visual_data": vd10.model_dump(),
        "answer": {
            "value": None,
            "expr": None,
            "unit": "",
            "choice": None,
            "parts": [
                {"label": "a", "value": float(c2_10), "unit": "mol/L"},
                {"label": "b", "value": ph2_10, "unit": ""},
                {"label": "c", "value": dph_10, "unit": ""},
            ],
        },
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp10.model_dump(),
    })

    # ------------------------------------------------------------------
    # vt11: Physics metal density measurement table, multi-part (a)(b) (clean, ENGLISH)
    # ------------------------------------------------------------------
    rho_a = float(((54.0 * UREG.g) / (20.0 * UREG("cm**3"))).to("g/cm**3").magnitude)
    mass_new = float(((rho_a * UREG("g/cm**3")) * (120.0 * UREG("cm**3"))).to("g").magnitude)

    stem11 = "A student measured the mass and volume of three solid metal blocks in the laboratory. The results are shown in the table below."
    headers11 = ["Block", "Mass, m (g)", "Volume, V (cm³)"]
    rows11 = [
        ["Block A", "54.0", "20.0"],
        ["Block B", "135.0", "50.0"],
        ["Block C", "156.0", "20.0"],
    ]
    parts_txt11 = [
        "(a) Calculate the density of Block A in g/cm³.",
        "(b) Using your result from (a), find the mass (in g) of a 120 cm³ solid block made of the same metal as Block A.",
    ]
    bgr, _ = _render_table_card("11", stem11, "Table 11: Metal Block Measurements", headers11, rows11, sub_lines=parts_txt11)
    img11 = _save_table_image("vt11", bgr, None, 311)
    vd11 = VisualData(
        visual_type="table",
        seen_summary="Measurement table listing mass (g) and volume (cm^3) for metal Blocks A, B, and C.",
        tables=[DataTable(id="table_1", title="Table 11: Metal Block Measurements", headers=headers11, rows=rows11, units=[None, "g", "cm**3"], confidence=1.0)],
        scale_reliable=True,
        confidence=1.0,
    )
    fp11 = FormalProblem(
        kind="numeric_with_units",
        checkable=True,
        quantities={"m_A": "54.0 g", "V_A": "20.0 cm**3", "V_new": "120 cm**3"},
        parts=[
            FormalPart(label="a", kind="numeric_with_units", target_expr="m_A / V_A", expected_unit="g/cm**3"),
            FormalPart(label="b", kind="numeric_with_units", target_expr="2.7 * V_new", expected_unit="g"),
        ],
        tolerance_rel=0.02,
    )
    items.append({
        "id": "vt11",
        "category": "table_multipart",
        "visual_type": "table",
        "subject": "physics",
        "topic": "density and mass calculation",
        "difficulty": "easy",
        "lang": "en",
        "image": img11,
        "handdrawn": False,
        "latex": r"\text{From the metal block table: (a) find the density of Block A (g/cm}^3\text{), (b) find the mass (g) of a } 120\text{ cm}^3\text{ block of the same metal.}",
        "plain_text": stem11 + " " + " ".join(parts_txt11),
        "gold_visual_data": vd11.model_dump(),
        "answer": {
            "value": None,
            "expr": None,
            "unit": "",
            "choice": None,
            "parts": [
                {"label": "a", "value": rho_a, "unit": "g/cm**3"},
                {"label": "b", "value": mass_new, "unit": "g"},
            ],
        },
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp11.model_dump(),
    })

    # ------------------------------------------------------------------
    # vt12: Math conditional probability two-way table, MCQ (augmented medium, TR)
    # P(Kız | Spor) = 10 / (10 + 14) = 5/12
    # ------------------------------------------------------------------
    prob12 = sp.Rational(10, 10 + 14)
    prob12_f = float(prob12)

    stem12 = "Bir okuldaki öğrencilerin seçtikleri kulüplere ve cinsiyete göre dağılımı tabloda verilmiştir. Rastgele seçilen bir öğrencinin Spor kulübünde olduğu bilindiğine göre kız öğrenci olma olasılığı kaçtır?"
    headers12 = ["Cinsiyet", "Müzik", "Spor", "Satranç"]
    rows12 = [
        ["Kız", "12", "10", "8"],
        ["Erkek", "6", "14", "10"],
    ]
    choices12 = ["A) 1/6", "B) 1/3", "C) 5/12", "D) 7/12", "E) 1/2"]
    bgr, _ = _render_table_card("12", stem12, "Tablo 12: Öğrenci Kulüp Dağılımı", headers12, rows12, choices=choices12)
    img12 = _save_table_image("vt12", bgr, "medium", 312)
    vd12 = VisualData(
        visual_type="table",
        seen_summary="Kız/Erkek ve Müzik/Spor/Satranç çapraz olasılık tablosu ile A–E şıkları.",
        tables=[DataTable(id="table_1", title="Tablo 12: Öğrenci Kulüp Dağılımı", headers=headers12, rows=rows12, units=[None, None, None, None], confidence=1.0)],
        scale_reliable=True,
        confidence=1.0,
    )
    fp12 = FormalProblem(
        kind="probability",
        checkable=True,
        target_expr="10 / (10 + 14)",
        tolerance_rel=0.01,
    )
    items.append({
        "id": "vt12",
        "category": "table_multipart",
        "visual_type": "table",
        "subject": "math",
        "topic": "koşullu olasılık tablosu",
        "difficulty": "medium",
        "lang": "tr",
        "image": img12,
        "handdrawn": False,
        "latex": r"\text{Tablodan rastgele seçilen öğrencinin Spor kulübünde olduğu bilindiğine göre kız olma olasılığı kaçtır?}",
        "plain_text": stem12 + " " + " ".join(choices12),
        "gold_visual_data": vd12.model_dump(),
        "answer": {"value": round(prob12_f, 6), "expr": str(prob12), "unit": "", "choice": "C", "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": fp12.model_dump(),
    })

    return items


def validate_and_write(items: list[dict[str, Any]]) -> None:
    assert len(items) == 12, f"Expected 12 table items, got {len(items)}"
    mcq_cnt = sum(1 for it in items if it["answer"]["choice"] is not None)
    multipart_cnt = sum(1 for it in items if len(it["answer"]["parts"]) >= 2)
    subjects = {it["subject"] for it in items}
    assert mcq_cnt >= 3, f"Need >=3 MCQ items, got {mcq_cnt}"
    assert multipart_cnt >= 5, f"Need multi-part items, got {multipart_cnt}"
    assert {"math", "physics", "chemistry"}.issubset(subjects), f"Missing subjects: {subjects}"

    for item in items:
        vd = VisualData.model_validate(item["gold_visual_data"])
        FormalProblem.model_validate(item["formal"])
        assert len(vd.tables) >= 1, f"Missing DataTable in {item['id']}"
        img_path = EVALS_DIR / item["image"]
        assert img_path.exists(), f"Missing image {img_path}"
        img = cv2.imread(str(img_path))
        assert img is not None, f"Unreadable image {img_path}"
        if item["expected_unreadable"]:
            u_ids = {u.id for u in vd.unreadable}
            for eid in item["expected_unreadable"]:
                assert eid in u_ids, f"Blotted id {eid} missing in {item['id']}"

    DATASET_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(DATASET_PATH, "w", encoding="utf-8") as f:
        yaml.safe_dump(items, f, allow_unicode=True, sort_keys=False, width=120)
    print(f"[visual_tables] Wrote {len(items)} validated items to {DATASET_PATH} (mcq={mcq_cnt}, multipart={multipart_cnt})")


if __name__ == "__main__":
    validate_and_write(build_items())
