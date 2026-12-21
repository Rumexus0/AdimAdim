"""Generate golden visual chemistry test set (vc01..vc12) with RDKit/NumPy computed answers and validation.

Run from backend/:
    .\\.venv\\Scripts\\python -m evals.generators.visual_chemistry
"""
from __future__ import annotations

import io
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
import yaml
from PIL import Image, ImageDraw, ImageFont
from rdkit import Chem
from rdkit.Chem import AllChem, Descriptors, Draw, rdMolDescriptors

# Ensure backend/ is on sys.path whether invoked via -m or direct path
BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.schemas.formal import FormalProblem
from app.schemas.visual import (
    Axis,
    ChemStructure,
    DataTable,
    PointOrCurve,
    RDKitInfo,
    Tick,
    Unreadable,
    VisualData,
)
from evals.generators.augment import augment, blot

EVALS_DIR = BACKEND_DIR / "evals"
IMG_DIR = EVALS_DIR / "images" / "visual"
DATA_DIR = EVALS_DIR / "datasets" / "visual"

UREG = pint.UnitRegistry()
PTABLE = Chem.GetPeriodicTable()


# ---------------------------------------------------------------------------
# Rendering & RDKit helpers
# ---------------------------------------------------------------------------

def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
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
    fig.canvas.draw()
    buf = np.asarray(fig.canvas.buffer_rgba())
    return buf[:, :, :3].copy()


def compose_exam_page(
    question_text: str,
    diagram_rgb: np.ndarray,
    tag: str = "Kimya",
    choices: list[str] | None = None,
    width: int = 1280,
) -> tuple[np.ndarray, tuple[int, int]]:
    bg = (253, 253, 251)
    fg = (24, 26, 32)
    accent = (22, 101, 88)

    margin_x = 56
    margin_top = 42
    max_text_w = width - 2 * margin_x

    tag_font = _load_font(28, bold=True)
    body_font = _load_font(28, bold=False)
    choice_font = _load_font(26, bold=False)

    tmp_img = Image.new("RGB", (width, 100), bg)
    tmp_draw = ImageDraw.Draw(tmp_img)

    q_lines = _wrap_text(tmp_draw, question_text, body_font, max_text_w)
    line_h = 38
    header_h = margin_top + 36 + len(q_lines) * line_h + 24

    dh, dw = diagram_rgb.shape[:2]
    if dw > width - 40:
        raise ValueError(f"Diagram width {dw} exceeds page width {width - 40}")
    diag_offset_x = (width - dw) // 2
    diag_offset_y = header_h + 14

    choices_h = 0
    choice_lines_list: list[list[str]] = []
    if choices:
        for c in choices:
            cl = _wrap_text(tmp_draw, c, choice_font, max_text_w - 20)
            choice_lines_list.append(cl)
            choices_h += len(cl) * 34 + 10
        choices_h += 24

    total_h = diag_offset_y + dh + choices_h + 42
    page = Image.new("RGB", (width, total_h), bg)
    draw = ImageDraw.Draw(page)

    draw.text((margin_x, margin_top - 4), tag, font=tag_font, fill=accent)
    y = margin_top + 36
    for line in q_lines:
        draw.text((margin_x, y), line, font=body_font, fill=fg)
        y += line_h

    draw.line([(margin_x, header_h - 6), (width - margin_x, header_h - 6)], fill=(210, 222, 218), width=2)
    page.paste(Image.fromarray(diagram_rgb), (diag_offset_x, diag_offset_y))

    if choices:
        cy = diag_offset_y + dh + 18
        for cl in choice_lines_list:
            for line in cl:
                draw.text((margin_x + 16, cy), line, font=choice_font, fill=fg)
                cy += 34
            cy += 10

    rgb = np.asarray(page)
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    return bgr, (diag_offset_x, diag_offset_y)


def rdkit_info_for_smiles(smiles: str) -> tuple[Chem.Mol, RDKitInfo, str, float]:
    mol = Chem.MolFromSmiles(smiles)
    assert mol is not None, f"Invalid SMILES: {smiles}"
    formula = rdMolDescriptors.CalcMolFormula(mol)
    mw = float(Descriptors.MolWt(mol))
    fc = int(Chem.GetFormalCharge(mol))
    info = RDKitInfo(
        valid=True,
        formula=formula,
        mol_weight=round(mw, 3),
        formal_charge=fc,
        matches_claimed=True,
    )
    return mol, info, formula, mw


def render_rdkit_skeletal(
    smiles: str,
    width: int = 920,
    height: int = 480,
    explicit_h: bool = False,
    draw_lone_pairs: bool = False,
    bw: bool = False,
) -> tuple[np.ndarray, dict[int, tuple[float, float]], Chem.Mol]:
    """Render a molecule using RDKit MolDraw2DCairo and optionally overlay lone-pair dots.

    Returns:
        rgb_img: uint8 RGB array (height, width, 3)
        atom_coords: dict[atom_idx, (x_px, y_px)]
        mol_drawn: RDKit Mol (with Hs if explicit_h)
    """
    mol = Chem.MolFromSmiles(smiles)
    assert mol is not None
    if explicit_h:
        mol = Chem.AddHs(mol)
    AllChem.Compute2DCoords(mol)

    d2d = Draw.MolDraw2DCairo(width, height)
    opts = d2d.drawOptions()
    opts.bondLineWidth = 3.0
    opts.minFontSize = 24
    opts.maxFontSize = 32
    opts.padding = 0.14
    opts.setBackgroundColour((253 / 255.0, 253 / 255.0, 251 / 255.0, 1.0))
    if bw:
        opts.useBWAtomPalette()
    if explicit_h:
        opts.explicitMethyl = True
        # Show explicit carbon labels for clean textbook Lewis diagrams
        for a in mol.GetAtoms():
            if a.GetAtomicNum() == 6:
                opts.atomLabels[a.GetIdx()] = "C"

    d2d.DrawMolecule(mol)
    d2d.FinishDrawing()

    png_bytes = d2d.GetDrawingText()
    pil_img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    atom_coords: dict[int, tuple[float, float]] = {}
    for a in mol.GetAtoms():
        pt = d2d.GetDrawCoords(a.GetIdx())
        atom_coords[a.GetIdx()] = (float(pt.x), float(pt.y))

    if draw_lone_pairs:
        draw = ImageDraw.Draw(pil_img)
        for a in mol.GetAtoms():
            lp = count_atom_lone_pairs(a)
            if lp <= 0:
                continue
            ax_px, ay_px = atom_coords[a.GetIdx()]
            # Compute unit vectors toward bonded neighbors
            nb_angles: list[float] = []
            for nb in a.GetNeighbors():
                nx_px, ny_px = atom_coords[nb.GetIdx()]
                nb_angles.append(math.atan2(ny_px - ay_px, nx_px - ax_px))
            # Pick open angular directions away from bonded neighbors
            if len(nb_angles) == 1:
                away = nb_angles[0] + math.pi
                if lp == 1:
                    lp_angles = [away]
                elif lp == 2:
                    lp_angles = [away - 0.72, away + 0.72]
                else:
                    lp_angles = [away - 1.05, away, away + 1.05]
            else:
                # Average neighbor vector; place lone pairs opposite to it
                sx = sum(math.cos(t) for t in nb_angles)
                sy = sum(math.sin(t) for t in nb_angles)
                away = math.atan2(-sy, -sx) if math.hypot(sx, sy) > 1e-4 else -math.pi / 2
                if lp == 1:
                    lp_angles = [away]
                else:
                    lp_angles = [away - 0.58, away + 0.58]

            dist = 27.0
            sep = 6.5
            r_dot = 4.2
            for ang in lp_angles:
                cx = ax_px + dist * math.cos(ang)
                cy = ay_px + dist * math.sin(ang)
                tx, ty = -math.sin(ang), math.cos(ang)
                for sign in (-1.0, 1.0):
                    dx = cx + sign * sep * tx
                    dy = cy + sign * sep * ty
                    draw.ellipse((dx - r_dot, dy - r_dot, dx + r_dot, dy + r_dot), fill=(190, 24, 38))

    return np.asarray(pil_img), atom_coords, mol


def count_atom_lone_pairs(atom: Chem.Atom) -> int:
    """Compute lone pairs on an atom in an explicit-H RDKit molecule."""
    ve = PTABLE.GetNOuterElecs(atom.GetAtomicNum())
    fc = atom.GetFormalCharge()
    bond_order_sum = int(round(sum(b.GetBondTypeAsDouble() for b in atom.GetBonds())))
    nonbonding_e = ve - fc - bond_order_sum
    assert nonbonding_e >= 0 and nonbonding_e % 2 == 0, f"Unexpected electron count on {atom.GetSymbol()}: {nonbonding_e}"
    return nonbonding_e // 2


def count_molecule_lone_and_bonding_pairs(smiles: str) -> tuple[int, int]:
    """Return (total_lone_pairs, total_bonding_electron_pairs) via RDKit."""
    mol = Chem.AddHs(Chem.MolFromSmiles(smiles))
    lone_pairs = sum(count_atom_lone_pairs(a) for a in mol.GetAtoms())
    bonding_pairs = sum(int(round(b.GetBondTypeAsDouble())) for b in mol.GetBonds())
    return lone_pairs, bonding_pairs


def format_formula_subscripts(formula: str) -> str:
    sub_map = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
    return formula.translate(sub_map)


# ---------------------------------------------------------------------------
# Individual chemistry problem builders (vc01 .. vc12)
# ---------------------------------------------------------------------------

def build_vc01() -> tuple[dict[str, Any], np.ndarray, np.ndarray | None]:
    """vc01: Paracetamol skeletal structure (RDKit) -> compute molar mass (g/mol)."""
    smiles = "CC(=O)Nc1ccc(O)cc1"
    _, rinfo, formula, mw = rdkit_info_for_smiles(smiles)

    diag_rgb, _, _ = render_rdkit_skeletal(smiles, width=980, height=500)
    q_tr = (
        "İskelet (çizgi-bağ) formülü şekilde verilen organik bileşiğin (parasetamol) "
        "mol kütlesini (g/mol) hesaplayınız. "
        "(Atom kütleleri: H = 1,008; C = 12,011; N = 14,007; O = 15,999 g/mol)"
    )
    img, _ = compose_exam_page(q_tr, diag_rgb, tag="Kimya • İskelet Yapı ve Mol Kütlesi")

    vdata = VisualData(
        visual_type="molecular_structure",
        seen_summary=f"Skeletal structure of paracetamol ({formula}, SMILES={smiles})",
        chemistry_structures=[
            ChemStructure(
                id="mol_1",
                name="Paracetamol",
                smiles=smiles,
                formula_claimed=formula,
                rdkit=rinfo,
                confidence=1.0,
            )
        ],
        confidence=1.0,
    )
    formal = FormalProblem(
        kind="numeric_with_units",
        checkable=True,
        quantities={"C": "12.011 g/mol", "H": "1.008 g/mol", "N": "14.007 g/mol", "O": "15.999 g/mol"},
        target_expr="8*12.011 + 9*1.008 + 1*14.007 + 2*15.999",
        expected_unit="g/mol",
        tolerance_rel=0.02,
    )
    item = {
        "id": "vc01",
        "category": "chemistry",
        "visual_type": "molecular_structure",
        "subject": "chemistry",
        "topic": "Organik iskelet formülünden mol kütlesi hesabı",
        "difficulty": "medium",
        "lang": "tr",
        "image": "images/visual/vc01.png",
        "handdrawn": False,
        "latex": r"\text{C}_8\text{H}_9\text{NO}_2 \Rightarrow M = ?",
        "plain_text": q_tr,
        "gold_visual_data": vdata.model_dump(),
        "answer": {"value": round(mw, 3), "expr": None, "unit": "g/mol", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": formal.model_dump(),
    }
    return item, img, None


def build_vc02() -> tuple[dict[str, Any], np.ndarray, np.ndarray | None]:
    """vc02: Aspirin skeletal structure (RDKit) -> identify molecular formula, augmented light."""
    smiles = "CC(=O)Oc1ccccc1C(=O)O"
    _, rinfo, formula, mw = rdkit_info_for_smiles(smiles)
    assert formula == "C9H8O4"

    diag_rgb, _, _ = render_rdkit_skeletal(smiles, width=980, height=480)
    q_tr = (
        "Şekilde iskelet formülü verilen asetilsalisilik asit (aspirin) molekülünün "
        "kapalı (molekül) formülü aşağıdakilerden hangisidir?"
    )
    choices = [
        f"A) {format_formula_subscripts(formula)}",
        "B) C₈H₈O₄",
        "C) C₉H₁₀O₃",
        "D) C₈H₆O₄",
    ]
    img, _ = compose_exam_page(q_tr, diag_rgb, tag="Kimya • Molekül Formülü", choices=choices)
    img = augment(img, seed=302, strength="light")

    vdata = VisualData(
        visual_type="molecular_structure",
        seen_summary=f"Skeletal structure of aspirin ({formula}, MW={mw:.2f} g/mol)",
        chemistry_structures=[
            ChemStructure(
                id="mol_1",
                name="Aspirin",
                smiles=smiles,
                formula_claimed=formula,
                rdkit=rinfo,
                confidence=1.0,
            )
        ],
        confidence=1.0,
    )
    formal = FormalProblem(
        kind="none",
        checkable=False,
        note=f"RDKit CalcMolFormula('{smiles}') = {formula} (choice A)",
    )
    item = {
        "id": "vc02",
        "category": "chemistry",
        "visual_type": "molecular_structure",
        "subject": "chemistry",
        "topic": "İskelet formülünden kapalı molekül formülü bulma",
        "difficulty": "easy",
        "lang": "tr",
        "image": "images/visual/vc02.png",
        "handdrawn": False,
        "latex": r"\text{Aspirin (SMILES: }\texttt{CC(=O)Oc1ccccc1C(=O)O}\text{)} \Rightarrow \text{C}_9\text{H}_8\text{O}_4",
        "plain_text": q_tr + " " + " ".join(choices),
        "gold_visual_data": vdata.model_dump(),
        "answer": {"value": None, "expr": None, "unit": "", "choice": "A", "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": formal.model_dump(),
    }
    return item, img, None


def build_vc03() -> tuple[dict[str, Any], np.ndarray, np.ndarray | None]:
    """vc03: Formic acid Lewis structure (RDKit + lone pairs) -> count total lone pairs."""
    smiles = "O=CO"
    _, rinfo, formula, mw = rdkit_info_for_smiles(smiles)
    lone_pairs, bonding_pairs = count_molecule_lone_and_bonding_pairs(smiles)
    assert lone_pairs == 4 and bonding_pairs == 5

    diag_rgb, _, _ = render_rdkit_skeletal(smiles, width=900, height=480, explicit_h=True, draw_lone_pairs=True)
    q_tr = (
        "Şekildeki formik asit (HCOOH) molekülünün Lewis nokta yapısında toplam kaç adet "
        "ortaklanmamış elektron çifti (yalnız çift) vardır?"
    )
    img, _ = compose_exam_page(q_tr, diag_rgb, tag="Kimya • Lewis Yapısı ve Yalnız Çiftler")

    vdata = VisualData(
        visual_type="lewis",
        seen_summary=f"Lewis structure of formic acid ({formula}) with explicit H atoms and {lone_pairs} lone pairs shown on O atoms",
        chemistry_structures=[
            ChemStructure(
                id="mol_1",
                name="Formic acid",
                smiles=smiles,
                formula_claimed=formula,
                atoms_note="2 lone pairs on carbonyl O, 2 lone pairs on hydroxyl O",
                rdkit=rinfo,
                confidence=1.0,
            )
        ],
        confidence=1.0,
    )
    formal = FormalProblem(
        kind="evaluate",
        checkable=True,
        target_expr="2 + 2",
        expected_unit="",
        note="Total lone pairs on the two oxygen atoms in HCOOH",
    )
    item = {
        "id": "vc03",
        "category": "chemistry",
        "visual_type": "lewis",
        "subject": "chemistry",
        "topic": "Lewis yapısı ve ortaklanmamış elektron çiftleri",
        "difficulty": "easy",
        "lang": "tr",
        "image": "images/visual/vc03.png",
        "handdrawn": False,
        "latex": r"\text{HCOOH Lewis yapısındaki yalnız elektron çifti sayısı} = ?",
        "plain_text": q_tr,
        "gold_visual_data": vdata.model_dump(),
        "answer": {"value": float(lone_pairs), "expr": None, "unit": "", "choice": None, "parts": []},
        "tolerance_rel": 0.01,
        "tolerance_abs": 0.0,
        "expected_unreadable": [],
        "formal": formal.model_dump(),
    }
    return item, img, None


def build_vc04() -> tuple[dict[str, Any], np.ndarray, np.ndarray | None]:
    """vc04: Urea Lewis structure (RDKit + lone pairs) -> count bonding electron pairs, augmented light."""
    smiles = "NC(=O)N"
    _, rinfo, formula, mw = rdkit_info_for_smiles(smiles)
    lone_pairs, bonding_pairs = count_molecule_lone_and_bonding_pairs(smiles)
    assert lone_pairs == 4 and bonding_pairs == 8

    diag_rgb, _, _ = render_rdkit_skeletal(smiles, width=940, height=500, explicit_h=True, draw_lone_pairs=True)
    q_tr = (
        "Şekildeki üre molekülünün Lewis yapısında toplam kaç adet ortaklanmış (bağlayıcı) "
        "elektron çifti bulunmaktadır?"
    )
    img, _ = compose_exam_page(q_tr, diag_rgb, tag="Kimya • Lewis Yapısı ve Bağ Sayısı")
    img = augment(img, seed=304, strength="light")

    vdata = VisualData(
        visual_type="lewis",
        seen_summary=f"Lewis structure of urea ({formula}) with explicit H atoms, lone pairs on O and N, and {bonding_pairs} bonding electron pairs",
        chemistry_structures=[
            ChemStructure(
                id="mol_1",
                name="Urea",
                smiles=smiles,
                formula_claimed=formula,
                atoms_note="1 C=O double bond (2 pairs), 2 C-N single bonds, 4 N-H single bonds",
                rdkit=rinfo,
                confidence=1.0,
            )
        ],
        confidence=1.0,
    )
    formal = FormalProblem(
        kind="evaluate",
        checkable=True,
        target_expr="2 + 2 + 4",
        expected_unit="",
        note="Total shared (bonding) electron pairs in urea NC(=O)N",
    )
    item = {
        "id": "vc04",
        "category": "chemistry",
        "visual_type": "lewis",
        "subject": "chemistry",
        "topic": "Lewis yapısı ve bağlayıcı elektron çifti sayısı",
        "difficulty": "medium",
        "lang": "tr",
        "image": "images/visual/vc04.png",
        "handdrawn": False,
        "latex": r"\text{CO(NH}_2\text{)}_2\text{ Lewis yapısındaki bağlayıcı elektron çifti sayısı} = ?",
        "plain_text": q_tr,
        "gold_visual_data": vdata.model_dump(),
        "answer": {"value": float(bonding_pairs), "expr": None, "unit": "", "choice": None, "parts": []},
        "tolerance_rel": 0.01,
        "tolerance_abs": 0.0,
        "expected_unreadable": [],
        "formal": formal.model_dump(),
    }
    return item, img, None


def build_vc05() -> tuple[dict[str, Any], np.ndarray, np.ndarray | None]:
    """vc05: Structural isomer comparison (RDKit) -> identify structural isomer of butan-1-ol."""
    ref_smiles = "CCCCO"
    candidates = [
        ("A", "Butanone", "CCC(=O)C"),
        ("B", "Butan-2-ol", "CC(O)CC"),
        ("C", "Pentan-1-ol", "CCCCCO"),
        ("D", "Propan-1-ol", "CCCO"),
    ]
    ref_mol, ref_rinfo, ref_formula, _ = rdkit_info_for_smiles(ref_smiles)
    ref_canon = Chem.MolToSmiles(ref_mol, canonical=True)

    isomer_choices: list[str] = []
    chem_structs = [
        ChemStructure(
            id="ref",
            name="Butan-1-ol",
            smiles=ref_smiles,
            formula_claimed=ref_formula,
            rdkit=ref_rinfo,
            confidence=1.0,
        )
    ]

    # Build a crisp PIL composite: top reference panel + 2x2 candidate grid
    canvas_w, canvas_h = 1140, 620
    canvas = Image.new("RGB", (canvas_w, canvas_h), (253, 253, 251))
    draw = ImageDraw.Draw(canvas)
    lbl_font = _load_font(24, bold=True)

    # Reference box centered at top
    ref_img, _, _ = render_rdkit_skeletal(ref_smiles, width=440, height=190)
    rx = (canvas_w - 440) // 2
    draw.rounded_rectangle([rx - 14, 10, rx + 454, 232], radius=12, outline=(22, 101, 88), width=3, fill=(246, 252, 250))
    draw.text((rx + 8, 16), "Referans Molekül", font=lbl_font, fill=(22, 101, 88))
    canvas.paste(Image.fromarray(ref_img), (rx, 40))

    # 2x2 grid for A, B, C, D
    box_w, box_h = 520, 170
    positions = [(32, 254), (588, 254), (32, 438), (588, 438)]
    for (letter, name, smi), (px, py) in zip(candidates, positions):
        cmol, cinfo, cform, _ = rdkit_info_for_smiles(smi)
        ccanon = Chem.MolToSmiles(cmol, canonical=True)
        if cform == ref_formula and ccanon != ref_canon:
            isomer_choices.append(letter)
        chem_structs.append(
            ChemStructure(
                id=f"choice_{letter}",
                name=name,
                smiles=smi,
                formula_claimed=cform,
                rdkit=cinfo,
                confidence=1.0,
            )
        )
        cimg, _, _ = render_rdkit_skeletal(smi, width=420, height=145)
        draw.rounded_rectangle([px, py, px + box_w, py + box_h], radius=10, outline=(180, 188, 196), width=2, fill=(255, 255, 255))
        draw.text((px + 16, py + 12), f"{letter})", font=lbl_font, fill=(30, 40, 60))
        canvas.paste(Image.fromarray(cimg), (px + 72, py + 14))

    assert isomer_choices == ["B"], f"Expected unique structural isomer B, got {isomer_choices}"

    q_tr = (
        "Yukarıda iskelet formülü verilen referans molekülün yapı izomeri aşağıdakilerden "
        "hangisidir? (A, B, C veya D)"
    )
    img, _ = compose_exam_page(q_tr, np.asarray(canvas), tag="Kimya • Yapı İzomerisi")

    vdata = VisualData(
        visual_type="molecular_structure",
        seen_summary=f"Structural isomer comparison: reference {ref_smiles} ({ref_formula}) vs four candidates A-D; only B ({candidates[1][2]}) is an isomer",
        chemistry_structures=chem_structs,
        confidence=1.0,
    )
    formal = FormalProblem(
        kind="none",
        checkable=False,
        note=f"RDKit formula match ({ref_formula}) and distinct canonical SMILES: choice B (CC(O)CC)",
    )
    item = {
        "id": "vc05",
        "category": "chemistry",
        "visual_type": "molecular_structure",
        "subject": "chemistry",
        "topic": "Organik bileşiklerde yapı izomerisi",
        "difficulty": "medium",
        "lang": "tr",
        "image": "images/visual/vc05.png",
        "handdrawn": False,
        "latex": r"\text{Referans: }\texttt{CCCCO}\;(\text{C}_4\text{H}_{10}\text{O}) \Rightarrow \text{izomer: B}",
        "plain_text": q_tr,
        "gold_visual_data": vdata.model_dump(),
        "answer": {"value": None, "expr": None, "unit": "", "choice": isomer_choices[0], "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": formal.model_dump(),
    }
    return item, img, None


def build_vc06() -> tuple[dict[str, Any], np.ndarray, np.ndarray | None]:
    """vc06: Orbital box diagram ([Ar] 4s2 3d6, Fe) -> count unpaired electrons, augmented light."""
    def fill_subshell_hund(n_orbitals: int, n_electrons: int) -> list[list[int]]:
        boxes: list[list[int]] = [[] for _ in range(n_orbitals)]
        rem = n_electrons
        for i in range(n_orbitals):
            if rem > 0:
                boxes[i].append(+1)
                rem -= 1
        for i in range(n_orbitals):
            if rem > 0:
                boxes[i].append(-1)
                rem -= 1
        return boxes

    boxes_4s = fill_subshell_hund(1, 2)
    boxes_3d = fill_subshell_hund(5, 6)
    unpaired = sum(1 for b in (boxes_4s + boxes_3d) if len(b) == 1)
    assert unpaired == 4

    fig = plt.figure(figsize=(1140 / 150, 440 / 150), dpi=150, facecolor="#FDFDFB")
    ax = fig.add_axes([0.04, 0.08, 0.92, 0.84], facecolor="#FDFDFB")
    ax.set_xlim(-0.5, 11.5)
    ax.set_ylim(-1.2, 2.8)
    ax.set_aspect("equal")
    ax.axis("off")

    # [Ar] core box
    ax.text(0.8, 0.9, "[Ar]", ha="center", va="center", fontsize=24, fontweight="bold",
            color="#1D3557", bbox=dict(boxstyle="round,pad=0.45", fc="#E8F1F8", ec="#1D3557", lw=2.0))

    def draw_orbital_group(x_start: float, boxes: list[list[int]], label: str) -> None:
        bw = 1.25
        for idx, spins in enumerate(boxes):
            bx = x_start + idx * bw
            rect = patches.Rectangle((bx, 0.25), bw, 1.3, fc="#FFFFFF", ec="#222", lw=2.3)
            ax.add_patch(rect)
            if +1 in spins:
                ax.annotate("", xy=(bx + 0.42, 1.4), xytext=(bx + 0.42, 0.4),
                            arrowprops=dict(arrowstyle="-|>,head_width=0.25,head_length=0.45", lw=2.4, color="#C1121F"))
            if -1 in spins:
                ax.annotate("", xy=(bx + 0.83, 0.4), xytext=(bx + 0.83, 1.4),
                            arrowprops=dict(arrowstyle="-|>,head_width=0.25,head_length=0.45", lw=2.4, color="#1D3557"))
        cx = x_start + 0.5 * len(boxes) * bw
        ax.text(cx, -0.35, label, ha="center", va="center", fontsize=19, fontweight="bold", color="#222")

    draw_orbital_group(2.3, boxes_4s, "4s")
    draw_orbital_group(4.5, boxes_3d, "3d")
    ax.text(5.7, 2.25, "Temel Hal Değerlik Orbital Şeması (Nötr X Atomu)", ha="center",
            fontsize=15, fontweight="bold", color="#2B2D42")

    diag = fig_to_rgb(fig)
    plt.close(fig)

    q_tr = (
        "Nötr bir X atomunun temel hal elektron dizilimine ait değerlik orbital şeması "
        "şekilde verilmiştir. Buna göre X atomunun kaç adet eşleşmemiş (tek) elektronu vardır?"
    )
    img, _ = compose_exam_page(q_tr, diag, tag="Kimya • Orbital Şeması ve Hund Kuralı")
    img = augment(img, seed=306, strength="light")

    vdata = VisualData(
        visual_type="orbital_diagram",
        seen_summary="Orbital box diagram for neutral Fe ([Ar] 4s2 3d6): 4s has 1 paired box, 3d has 1 paired box and 4 singly occupied boxes",
        tables=[
            DataTable(
                id="orbitals",
                title="Valence orbitals",
                headers=["subshell", "boxes", "electrons", "unpaired"],
                rows=[["4s", "1", "2", "0"], ["3d", "5", "6", "4"]],
                confidence=1.0,
            )
        ],
        confidence=1.0,
    )
    formal = FormalProblem(
        kind="evaluate",
        checkable=True,
        target_expr="5 - (6 - 5)",
        expected_unit="",
        note="Hund's rule for 3d^6 yields 4 unpaired electrons",
    )
    item = {
        "id": "vc06",
        "category": "chemistry",
        "visual_type": "orbital_diagram",
        "subject": "chemistry",
        "topic": "Elektron dizilimi ve orbital şeması (Hund kuralı)",
        "difficulty": "medium",
        "lang": "tr",
        "image": "images/visual/vc06.png",
        "handdrawn": False,
        "latex": r"[\text{Ar}]\,4s^2\,3d^6 \Rightarrow \text{eşleşmemiş elektron sayısı} = ?",
        "plain_text": q_tr,
        "gold_visual_data": vdata.model_dump(),
        "answer": {"value": float(unpaired), "expr": None, "unit": "", "choice": None, "parts": []},
        "tolerance_rel": 0.01,
        "tolerance_abs": 0.0,
        "expected_unreadable": [],
        "formal": formal.model_dump(),
    }
    return item, img, None


def build_vc07() -> tuple[dict[str, Any], np.ndarray, np.ndarray | None]:
    """vc07: SN2 reaction mechanism curved-arrow diagram (English item, clean)."""
    _, r_sub, f_sub, _ = rdkit_info_for_smiles("CBr")
    _, r_prod, f_prod, _ = rdkit_info_for_smiles("CO")

    fig = plt.figure(figsize=(1160 / 150, 440 / 150), dpi=150, facecolor="#FDFDFB")
    ax = fig.add_axes([0.02, 0.05, 0.96, 0.90], facecolor="#FDFDFB")
    ax.set_xlim(0.0, 14.0)
    ax.set_ylim(-1.8, 3.0)
    ax.set_aspect("equal")
    ax.axis("off")

    # Nucleophile HO^- on the left
    ax.text(1.4, 0.6, "HO", ha="center", va="center", fontsize=22, fontweight="bold", color="#1D3557")
    ax.text(2.05, 1.05, "−", ha="center", va="center", fontsize=18, fontweight="bold", color="#1D3557")
    # Lone pair dots on O (right side of HO)
    ax.plot([2.05, 2.05], [0.45, 0.72], "o", ms=5.5, color="#C1121F")

    # Substrate H3C - Br in the middle-left
    cx, cy = 4.6, 0.6
    ax.text(cx, cy, "C", ha="center", va="center", fontsize=23, fontweight="bold", color="#222")
    # Three H atoms around C
    h_positions = [(cx - 0.55, cy + 1.15), (cx - 0.85, cy - 0.85), (cx + 0.15, cy - 1.1)]
    for hx, hy in h_positions:
        ax.plot([cx + 0.25 * (hx - cx), hx - 0.22 * (hx - cx)],
                [cy + 0.25 * (hy - cy), hy - 0.22 * (hy - cy)], color="#333", lw=2.2)
        ax.text(hx, hy, "H", ha="center", va="center", fontsize=16, fontweight="bold", color="#444")

    # C - Br bond
    brx, bry = 6.65, 0.6
    ax.plot([cx + 0.35, brx - 0.45], [cy, bry], color="#222", lw=2.8)
    ax.text(brx, bry, "Br", ha="center", va="center", fontsize=22, fontweight="bold", color="#7F4F24")
    ax.text(cx + 0.05, cy + 0.55, "δ+", fontsize=12, fontweight="bold", color="#E63946")
    ax.text(brx, bry + 0.55, "δ−", fontsize=12, fontweight="bold", color="#1D3557")

    # Curved arrow 1: backside attack from HO^- lone pair to C
    arr1 = patches.FancyArrowPatch(
        (2.2, 0.82), (cx - 0.25, cy + 0.28),
        connectionstyle="arc3,rad=-0.42",
        arrowstyle="-|>,head_width=5,head_length=8",
        lw=2.5, color="#C1121F",
    )
    ax.add_patch(arr1)

    # Curved arrow 2: C-Br bond electrons departing onto Br
    arr2 = patches.FancyArrowPatch(
        (5.55, 0.72), (brx - 0.05, bry + 0.36),
        connectionstyle="arc3,rad=-0.45",
        arrowstyle="-|>,head_width=5,head_length=8",
        lw=2.5, color="#C1121F",
    )
    ax.add_patch(arr2)

    # Reaction arrow
    ax.annotate("", xy=(9.3, 0.6), xytext=(7.6, 0.6),
                arrowprops=dict(arrowstyle="-|>,head_width=0.4,head_length=0.75", lw=2.6, color="#222"))
    ax.text(8.45, 1.05, "1 step", ha="center", fontsize=12, style="italic", color="#555")

    # Products: HO - CH3 + Br^-
    px, py = 10.9, 0.6
    ax.text(9.85, py, "HO", ha="center", va="center", fontsize=20, fontweight="bold", color="#1D3557")
    ax.plot([10.35, px - 0.28], [py, py], color="#222", lw=2.6)
    ax.text(px, py, "C", ha="center", va="center", fontsize=22, fontweight="bold", color="#222")
    # Inverted umbrella H positions (pointing right)
    for hx, hy in [(px + 0.55, py + 1.15), (px + 0.85, py - 0.85), (px - 0.15, py - 1.1)]:
        ax.plot([px + 0.25 * (hx - px), hx - 0.22 * (hx - px)],
                [py + 0.25 * (hy - py), hy - 0.22 * (hy - py)], color="#333", lw=2.2)
        ax.text(hx, hy, "H", ha="center", va="center", fontsize=15, fontweight="bold", color="#444")

    ax.text(12.2, py, "+", ha="center", va="center", fontsize=20, fontweight="bold", color="#333")
    ax.text(13.05, py, "Br⁻", ha="center", va="center", fontsize=22, fontweight="bold", color="#7F4F24")

    ax.text(4.3, 2.35, "Backside nucleophilic attack (180°)", ha="center", fontsize=13, color="#C1121F", fontweight="bold")

    diag = fig_to_rgb(fig)
    plt.close(fig)

    q_en = (
        "The curved-arrow diagram illustrates a concerted one-step nucleophilic substitution "
        "between hydroxide ion (HO⁻) and bromomethane (CH₃Br). Which statement correctly "
        "describes this reaction mechanism?"
    )
    choices = [
        "A) Bimolecular SN2 mechanism proceeding with inversion of configuration",
        "B) Unimolecular SN1 mechanism proceeding via a planar carbocation intermediate",
        "C) Free-radical substitution initiated by homolytic C–Br bond cleavage",
        "D) E2 elimination forming an alkene and water",
    ]
    img, _ = compose_exam_page(q_en, diag, tag="Chemistry • Reaction Mechanism", choices=choices)

    vdata = VisualData(
        visual_type="mechanism",
        seen_summary="Concerted one-step SN2 backside attack of HO- on CH3Br displacing Br- to give HOCH3 + Br-",
        chemistry_structures=[
            ChemStructure(id="reactant", name="Bromomethane", smiles="CBr", formula_claimed=f_sub, rdkit=r_sub, confidence=1.0),
            ChemStructure(id="product", name="Methanol", smiles="CO", formula_claimed=f_prod, rdkit=r_prod, confidence=1.0),
        ],
        confidence=1.0,
    )
    formal = FormalProblem(
        kind="none",
        checkable=False,
        note="Concerted backside nucleophilic attack with simultaneous leaving group departure is SN2 (choice A)",
    )
    item = {
        "id": "vc07",
        "category": "chemistry",
        "visual_type": "mechanism",
        "subject": "chemistry",
        "topic": "Nucleophilic substitution mechanism (SN2)",
        "difficulty": "medium",
        "lang": "en",
        "image": "images/visual/vc07.png",
        "handdrawn": False,
        "latex": r"\text{HO}^- + \text{CH}_3\text{Br} \xrightarrow{\text{S}_\text{N}2} \text{CH}_3\text{OH} + \text{Br}^-",
        "plain_text": q_en + " " + " ".join(choices),
        "gold_visual_data": vdata.model_dump(),
        "answer": {"value": None, "expr": None, "unit": "", "choice": "A", "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": formal.model_dump(),
    }
    return item, img, None


def build_vc08() -> tuple[dict[str, Any], np.ndarray, np.ndarray | None]:
    """vc08: Periodic table fragment (electronegativity trend), augmented medium."""
    # Pauling electronegativities for highlighted elements: X=Na, Y=Mg, Z=S, T=F
    en_values = {"X": 0.93, "Y": 1.31, "Z": 2.58, "T": 3.98}
    best_elem = max(en_values, key=lambda k: en_values[k])
    choice_map = {"X": "A", "Y": "B", "Z": "C", "T": "D"}
    ans_choice = choice_map[best_elem]
    assert ans_choice == "D"

    groups = ["1A", "2A", "3A", "4A", "5A", "6A", "7A"]
    row_p2 = ["Li", "Be", "B", "C", "N", "O", "T"]
    row_p3 = ["X", "Y", "Al", "Si", "P", "Z", "Cl"]
    highlighted = {"X", "Y", "Z", "T"}

    fig = plt.figure(figsize=(1120 / 150, 440 / 150), dpi=150, facecolor="#FDFDFB")
    ax = fig.add_axes([0.04, 0.06, 0.92, 0.88], facecolor="#FDFDFB")
    ax.set_xlim(-1.4, 7.4)
    ax.set_ylim(-0.4, 3.0)
    ax.set_aspect("equal")
    ax.axis("off")

    # Group headers
    for c, g in enumerate(groups):
        ax.text(c + 0.5, 2.35, g, ha="center", va="center", fontsize=15, fontweight="bold", color="#1D3557")

    # Period labels
    ax.text(-0.65, 1.5, "2. Periyot", ha="center", va="center", fontsize=13, fontweight="bold", color="#444")
    ax.text(-0.65, 0.5, "3. Periyot", ha="center", va="center", fontsize=13, fontweight="bold", color="#444")

    for r_idx, row in enumerate([row_p2, row_p3]):
        y = 1.0 if r_idx == 0 else 0.0
        for c, sym in enumerate(row):
            is_hi = sym in highlighted
            fc = "#FFE8CC" if is_hi else "#F4F6F8"
            ec = "#D9480F" if is_hi else "#6C757D"
            lw = 2.8 if is_hi else 1.5
            rect = patches.Rectangle((c + 0.04, y + 0.04), 0.92, 0.92, fc=fc, ec=ec, lw=lw)
            ax.add_patch(rect)
            ax.text(c + 0.5, y + 0.5, sym, ha="center", va="center",
                    fontsize=20 if is_hi else 17,
                    fontweight="bold" if is_hi else "normal",
                    color="#A61E07" if is_hi else "#333")

    diag = fig_to_rgb(fig)
    plt.close(fig)

    q_tr = (
        "Periyodik sistemin 2. ve 3. periyotlarından alınan kesitte yerleri gösterilen "
        "X, Y, Z ve T elementlerinden hangisinin elektronegatifliği en yüksektir?"
    )
    choices = ["A) X", "B) Y", "C) Z", "D) T"]
    img, _ = compose_exam_page(q_tr, diag, tag="Kimya • Periyodik Özellikler", choices=choices)
    img = augment(img, seed=308, strength="medium")

    vdata = VisualData(
        visual_type="periodic_table",
        seen_summary="Periodic table fragment (Periods 2-3, Groups 1A-7A) highlighting X (3,1A), Y (3,2A), Z (3,6A), T (2,7A)",
        tables=[
            DataTable(
                id="pt_fragment",
                title="Periods 2-3, Groups 1A-7A",
                headers=["Period"] + groups,
                rows=[["2"] + row_p2, ["3"] + row_p3],
                confidence=1.0,
            )
        ],
        confidence=1.0,
    )
    formal = FormalProblem(
        kind="none",
        checkable=False,
        note="Electronegativity increases left->right across a period and bottom->top up a group: T (F, 3.98) > Z (S, 2.58) > Y (Mg, 1.31) > X (Na, 0.93)",
    )
    item = {
        "id": "vc08",
        "category": "chemistry",
        "visual_type": "periodic_table",
        "subject": "chemistry",
        "topic": "Periyodik tablo ve elektronegatiflik eğilimi",
        "difficulty": "easy",
        "lang": "tr",
        "image": "images/visual/vc08.png",
        "handdrawn": False,
        "latex": r"\chi(\text{T}) > \chi(\text{Z}) > \chi(\text{Y}) > \chi(\text{X})",
        "plain_text": q_tr + " " + " ".join(choices),
        "gold_visual_data": vdata.model_dump(),
        "answer": {"value": None, "expr": None, "unit": "", "choice": ans_choice, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": formal.model_dump(),
    }
    return item, img, None


# ---------------------------------------------------------------------------
# Graph-like chemistry items with exact gold_axes_px (vc09, vc10, vc11)
# ---------------------------------------------------------------------------

def build_vc09() -> tuple[dict[str, Any], np.ndarray, np.ndarray | None]:
    """vc09: Titration curve (25 mL HCl + 0.100 M NaOH, V_eq=30 mL -> C_a=0.120 mol/L).
    Augmented light + vc09_clean.png + gold_axes_px_image: clean.
    """
    Va_mL = 25.0
    Cb = 0.100
    Veq_mL = 30.0
    Ca = (Cb * Veq_mL) / Va_mL  # 0.120 mol/L
    Kw = 1e-14

    # Exact charge-balance titration curve: [H+]^2 + delta*[H+] - Kw = 0
    # where delta = (Cb*Vb - Ca*Va) / (Va + Vb)
    Vb = np.linspace(0.0, 50.0, 1200)
    delta = (Cb * Vb - Ca * Va_mL) / (Va_mL + Vb)
    h_plus = 0.5 * (-delta + np.sqrt(delta**2 + 4.0 * Kw))
    ph = -np.log10(h_plus)

    # Check equivalence point pH
    h_eq = 0.5 * (0.0 + math.sqrt(4.0 * Kw))
    ph_eq = -math.log10(h_eq)
    assert abs(ph_eq - 7.0) < 1e-9

    w_px, h_px, dpi = 1140, 620, 150
    fig = plt.figure(figsize=(w_px / dpi, h_px / dpi), dpi=dpi, facecolor="#FDFDFB")
    ax = fig.add_axes([0.11, 0.14, 0.84, 0.78], facecolor="#FFFFFF")

    ax.plot(Vb, ph, color="#1D3557", lw=2.8, label="Titrasyon eğrisi")
    ax.plot([Veq_mL], [ph_eq], "o", ms=8.5, color="#C1121F", zorder=5)
    ax.plot([Veq_mL, Veq_mL], [0.0, ph_eq], ls="--", color="#C1121F", lw=1.6)
    ax.plot([0.0, Veq_mL], [ph_eq, ph_eq], ls="--", color="#C1121F", lw=1.6)
    ax.annotate("Eşdeğerlik noktası\n(pH = 7)", xy=(Veq_mL, ph_eq), xytext=(Veq_mL + 4.0, 5.2),
                fontsize=12, fontweight="bold", color="#C1121F",
                arrowprops=dict(arrowstyle="->", color="#C1121F", lw=1.6))

    x_ticks = [0.0, 10.0, 20.0, 30.0, 40.0, 50.0]
    y_ticks = [0.0, 2.0, 4.0, 6.0, 8.0, 10.0, 12.0, 14.0]
    ax.set_xlim(0.0, 50.0)
    ax.set_ylim(0.0, 14.0)
    ax.set_xticks(x_ticks)
    ax.set_yticks(y_ticks)
    ax.tick_params(labelsize=12)
    ax.set_xlabel("Eklenen 0,100 M NaOH Hacmi (mL)", fontsize=13, fontweight="bold")
    ax.set_ylabel("pH", fontsize=13, fontweight="bold")
    ax.set_title("25,0 mL HCl Çözeltisinin NaOH ile Titrasyon Eğrisi", fontsize=14, fontweight="bold", pad=10)
    ax.grid(True, linestyle=":", linewidth=0.9, alpha=0.75)

    diag = fig_to_rgb(fig)

    q_tr = (
        "25,0 mL hacmindeki derişimi bilinmeyen kuvvetli asit (HCl) çözeltisi, 0,100 M NaOH "
        "çözeltisi ile titre edilmektedir. Şekildeki titrasyon eğrisinden eşdeğerlik hacmini "
        "okuyarak başlangıçtaki HCl çözeltisinin molar derişimini (mol/L) hesaplayınız."
    )
    clean_img, off = compose_exam_page(q_tr, diag, tag="Kimya • Asit-Baz Titrasyon Eğrisi")

    # Exact pixel coordinates in clean_img
    x_pairs = []
    for xv in x_ticks:
        dx, _ = ax.transData.transform((xv, 0.0))
        x_pairs.append([float(xv), round(float(dx + off[0]), 2)])
    y_pairs = []
    for yv in y_ticks:
        _, dy = ax.transData.transform((0.0, yv))
        y_pairs.append([float(yv), round(float((h_px - dy) + off[1]), 2)])
    plt.close(fig)

    aug_img = augment(clean_img, seed=309, strength="light")

    vdata = VisualData(
        visual_type="titration_curve",
        seen_summary="Strong acid-strong base titration curve of 25.0 mL HCl with 0.100 M NaOH; equivalence point at V=30.0 mL, pH=7.0",
        axes=[
            Axis(id="x_axis", name="x", label="Eklenen 0,100 M NaOH Hacmi", unit="mL", min=0.0, max=50.0,
                 ticks=[Tick(value=v, pixel=px) for v, px in x_pairs], confidence=1.0),
            Axis(id="y_axis", name="y", label="pH", unit="", min=0.0, max=14.0,
                 ticks=[Tick(value=v, pixel=px) for v, px in y_pairs], confidence=1.0),
        ],
        points_and_curves=[
            PointOrCurve(id="eq_point", kind="point", label="equivalence_point", x=Veq_mL, y=7.0, confidence=1.0)
        ],
        scale_reliable=True,
        confidence=1.0,
    )
    formal = FormalProblem(
        kind="stoichiometry",
        checkable=True,
        quantities={"V_a": "25.0 mL", "C_b": "0.100 mol/L", "V_eq": "30.0 mL"},
        target_expr="C_b * V_eq / V_a",
        expected_unit="mol/L",
        tolerance_rel=0.02,
    )
    item = {
        "id": "vc09",
        "category": "chemistry",
        "visual_type": "titration_curve",
        "subject": "chemistry",
        "topic": "Kuvvetli asit-baz titrasyon eğrisi ve derişim hesabı",
        "difficulty": "hard",
        "lang": "tr",
        "image": "images/visual/vc09.png",
        "handdrawn": False,
        "latex": r"C_a V_a = C_b V_{\text{eş}} \Rightarrow C_a = \frac{0.100 \cdot 30.0}{25.0}",
        "plain_text": q_tr,
        "gold_visual_data": vdata.model_dump(),
        "gold_axes_px": {"x": x_pairs, "y": y_pairs},
        "gold_axes_px_image": "clean",
        "answer": {"value": round(Ca, 4), "expr": None, "unit": "mol/L", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": formal.model_dump(),
    }
    return item, aug_img, clean_img


def _smooth_energy_curve(e_r: float, e_ts: float, e_p: float) -> tuple[np.ndarray, np.ndarray]:
    """Generate a smooth textbook potential energy vs reaction coordinate curve on x in [0, 10]."""
    x1 = np.linspace(0.5, 2.5, 80)
    y1 = np.full_like(x1, e_r)

    x2 = np.linspace(2.5, 5.0, 120)
    t2 = (x2 - 2.5) / 2.5
    y2 = e_r + (e_ts - e_r) * 0.5 * (1.0 - np.cos(np.pi * t2))

    x3 = np.linspace(5.0, 7.5, 120)
    t3 = (x3 - 5.0) / 2.5
    y3 = e_p + (e_ts - e_p) * 0.5 * (1.0 + np.cos(np.pi * t3))

    x4 = np.linspace(7.5, 9.5, 80)
    y4 = np.full_like(x4, e_p)

    return np.concatenate([x1, x2, x3, x4]), np.concatenate([y1, y2, y3, y4])


def build_vc10() -> tuple[dict[str, Any], np.ndarray, np.ndarray | None]:
    """vc10: Exothermic reaction energy diagram (E_r=80, E_ts=210, E_p=30 kJ/mol).
    BLOTTED products y-axis tick label '30' (id='products'). Clean image (no augment).
    """
    e_r, e_ts, e_p = 80.0, 210.0, 30.0
    delta_h = e_p - e_r  # -50.0 kJ/mol

    xs, ys = _smooth_energy_curve(e_r, e_ts, e_p)
    w_px, h_px, dpi = 1140, 600, 150
    fig = plt.figure(figsize=(w_px / dpi, h_px / dpi), dpi=dpi, facecolor="#FDFDFB")
    ax = fig.add_axes([0.13, 0.14, 0.82, 0.78], facecolor="#FFFFFF")

    ax.plot(xs, ys, color="#1D3557", lw=3.0)
    # Dashed horizontal guide lines to y-axis
    ax.plot([0.0, 2.5], [e_r, e_r], ls="--", color="#555", lw=1.4)
    ax.plot([0.0, 5.0], [e_ts, e_ts], ls="--", color="#555", lw=1.4)
    ax.plot([0.0, 7.5], [e_p, e_p], ls="--", color="#555", lw=1.4)

    ax.text(1.5, e_r + 10, "Girenler", ha="center", fontsize=13, fontweight="bold", color="#2D6A4F")
    ax.text(5.0, e_ts + 10, "Aktifleşmiş Kompleks", ha="center", fontsize=13, fontweight="bold", color="#9D0208")
    ax.text(8.5, e_p + 10, "Ürünler", ha="center", fontsize=13, fontweight="bold", color="#1D3557")

    x_ticks = [0.0, 2.5, 5.0, 7.5, 10.0]
    y_ticks = [0.0, e_p, e_r, e_ts]
    ax.set_xlim(0.0, 10.0)
    ax.set_ylim(0.0, 245.0)
    ax.set_xticks(x_ticks)
    ax.set_xticklabels(["0", "2,5", "5,0", "7,5", "10"])
    ax.set_yticks(y_ticks)
    ax.tick_params(labelsize=13)
    ax.set_xlabel("Tepkime Koordinatı", fontsize=13, fontweight="bold")
    ax.set_ylabel("Potansiyel Enerji (kJ/mol)", fontsize=13, fontweight="bold")
    ax.set_title("Potansiyel Enerji – Tepkime Koordinatı Diyagramı", fontsize=14, fontweight="bold", pad=10)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    diag = fig_to_rgb(fig)

    # Locate the y-axis tick label "30" bbox cleanly before closing fig
    renderer = fig.canvas.get_renderer()
    blot_bbox_diag: tuple[int, int, int, int] | None = None
    for lbl in ax.get_yticklabels():
        if lbl.get_text().strip() in {"30", "30.0"}:
            bb = lbl.get_window_extent(renderer=renderer)
            blot_bbox_diag = (
                int(round(bb.x0 - 4)),
                int(round(h_px - bb.y1 - 4)),
                int(round(bb.x1 + 4)),
                int(round(h_px - bb.y0 + 4)),
            )
            break
    assert blot_bbox_diag is not None, "Could not locate y-tick '30' label for blotting"

    q_tr = (
        "Şekildeki potansiyel enerji – tepkime koordinatı diyagramına göre tepkimenin "
        "entalpi değişimi (ΔH) kaç kJ/mol'dür?"
    )
    img, off = compose_exam_page(q_tr, diag, tag="Kimya • Tepkime Entalpisi (ΔH)")

    x_pairs = []
    for xv in x_ticks:
        dx, _ = ax.transData.transform((xv, 0.0))
        x_pairs.append([float(xv), round(float(dx + off[0]), 2)])
    y_pairs = []
    for yv in y_ticks:
        _, dy = ax.transData.transform((0.0, yv))
        y_pairs.append([float(yv), round(float((h_px - dy) + off[1]), 2)])
    plt.close(fig)

    # Blot the "30" tick label on the y-axis
    bx0, by0, bx1, by1 = blot_bbox_diag
    img = blot(img, (bx0 + off[0], by0 + off[1], bx1 + off[0], by1 + off[1]), seed=410)

    vdata = VisualData(
        visual_type="energy_diagram",
        seen_summary="Exothermic potential energy diagram: reactants=80 kJ/mol, transition state=210 kJ/mol, products=30 kJ/mol (y-tick 30 blotted)",
        axes=[
            Axis(id="x_axis", name="x", label="Tepkime Koordinatı", unit="", min=0.0, max=10.0,
                 ticks=[Tick(value=v, pixel=px) for v, px in x_pairs], confidence=1.0),
            Axis(id="y_axis", name="y", label="Potansiyel Enerji", unit="kJ/mol", min=0.0, max=245.0,
                 ticks=[Tick(value=v, pixel=px) for v, px in y_pairs], confidence=0.7),
        ],
        points_and_curves=[
            PointOrCurve(id="reactants", kind="point", label="Girenler", x=1.5, y=e_r, confidence=1.0),
            PointOrCurve(id="transition_state", kind="point", label="Aktifleşmiş Kompleks", x=5.0, y=e_ts, confidence=1.0),
            PointOrCurve(id="products", kind="point", label="Ürünler", x=8.5, y=e_p, confidence=0.0),
        ],
        unreadable=[
            Unreadable(
                id="products",
                description="Products energy level tick label (30 kJ/mol) on y-axis is blotted",
                location_hint="y-axis label for products plateau",
            )
        ],
        scale_reliable=True,
        confidence=0.65,
    )
    formal = FormalProblem(
        kind="numeric_with_units",
        checkable=True,
        quantities={"E_r": "80 kJ/mol", "E_p": "30 kJ/mol", "E_ts": "210 kJ/mol"},
        target_expr="E_p - E_r",
        expected_unit="kJ/mol",
        tolerance_rel=0.02,
    )
    item = {
        "id": "vc10",
        "category": "chemistry",
        "visual_type": "energy_diagram",
        "subject": "chemistry",
        "topic": "Potansiyel enerji diyagramı ve tepkime entalpisi",
        "difficulty": "medium",
        "lang": "tr",
        "image": "images/visual/vc10.png",
        "handdrawn": False,
        "latex": r"\Delta H = E_{\text{ürün}} - E_{\text{giren}} = 30 - 80 = -50\text{ kJ/mol}",
        "plain_text": q_tr,
        "gold_visual_data": vdata.model_dump(),
        "gold_axes_px": {"x": x_pairs, "y": y_pairs},
        "answer": {"value": round(delta_h, 3), "expr": None, "unit": "kJ/mol", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": ["products"],
        "formal": formal.model_dump(),
    }
    return item, img, None


def build_vc11() -> tuple[dict[str, Any], np.ndarray, np.ndarray | None]:
    """vc11: Endothermic reaction energy diagram (E_r=40, E_ts=185, E_p=115 kJ/mol) -> find Ea.
    Augmented medium + vc11_clean.png + gold_axes_px_image: clean.
    """
    e_r, e_ts, e_p = 40.0, 185.0, 115.0
    ea_fwd = e_ts - e_r  # 145.0 kJ/mol

    xs, ys = _smooth_energy_curve(e_r, e_ts, e_p)
    w_px, h_px, dpi = 1140, 600, 150
    fig = plt.figure(figsize=(w_px / dpi, h_px / dpi), dpi=dpi, facecolor="#FDFDFB")
    ax = fig.add_axes([0.13, 0.14, 0.82, 0.78], facecolor="#FFFFFF")

    ax.plot(xs, ys, color="#005F73", lw=3.0)
    ax.plot([0.0, 2.5], [e_r, e_r], ls="--", color="#555", lw=1.4)
    ax.plot([0.0, 5.0], [e_ts, e_ts], ls="--", color="#555", lw=1.4)
    ax.plot([0.0, 7.5], [e_p, e_p], ls="--", color="#555", lw=1.4)

    # Double-headed Ea indicator arrow
    ax.annotate("", xy=(3.0, e_ts), xytext=(3.0, e_r),
                arrowprops=dict(arrowstyle="<->,head_width=0.35,head_length=0.55", lw=2.0, color="#C1121F"))
    ax.text(3.25, 0.5 * (e_r + e_ts), "E_a = ?", va="center", fontsize=14, fontweight="bold", color="#C1121F")

    ax.text(1.5, e_r + 10, "Girenler", ha="center", fontsize=13, fontweight="bold", color="#2D6A4F")
    ax.text(5.3, e_ts + 10, "Aktifleşmiş Kompleks", ha="center", fontsize=13, fontweight="bold", color="#9D0208")
    ax.text(8.5, e_p + 10, "Ürünler", ha="center", fontsize=13, fontweight="bold", color="#005F73")

    x_ticks = [0.0, 2.5, 5.0, 7.5, 10.0]
    y_ticks = [0.0, e_r, e_p, e_ts, 220.0]
    ax.set_xlim(0.0, 10.0)
    ax.set_ylim(0.0, 225.0)
    ax.set_xticks(x_ticks)
    ax.set_xticklabels(["0", "2,5", "5,0", "7,5", "10"])
    ax.set_yticks(y_ticks)
    ax.tick_params(labelsize=13)
    ax.set_xlabel("Tepkime Koordinatı", fontsize=13, fontweight="bold")
    ax.set_ylabel("Potansiyel Enerji (kJ/mol)", fontsize=13, fontweight="bold")
    ax.set_title("Endotermik Tepkime Potansiyel Enerji Diyagramı", fontsize=14, fontweight="bold", pad=10)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    diag = fig_to_rgb(fig)

    q_tr = (
        "Şekildeki endotermik tepkimeye ait potansiyel enerji diyagramından yararlanarak "
        "tepkimenin ileri aktifleşme enerjisini (E_a, kJ/mol) hesaplayınız."
    )
    clean_img, off = compose_exam_page(q_tr, diag, tag="Kimya • Aktifleşme Enerjisi (E_a)")

    x_pairs = []
    for xv in x_ticks:
        dx, _ = ax.transData.transform((xv, 0.0))
        x_pairs.append([float(xv), round(float(dx + off[0]), 2)])
    y_pairs = []
    for yv in y_ticks:
        _, dy = ax.transData.transform((0.0, yv))
        y_pairs.append([float(yv), round(float((h_px - dy) + off[1]), 2)])
    plt.close(fig)

    aug_img = augment(clean_img, seed=311, strength="medium")

    vdata = VisualData(
        visual_type="energy_diagram",
        seen_summary="Endothermic potential energy diagram: reactants=40 kJ/mol, transition state=185 kJ/mol, products=115 kJ/mol",
        axes=[
            Axis(id="x_axis", name="x", label="Tepkime Koordinatı", unit="", min=0.0, max=10.0,
                 ticks=[Tick(value=v, pixel=px) for v, px in x_pairs], confidence=1.0),
            Axis(id="y_axis", name="y", label="Potansiyel Enerji", unit="kJ/mol", min=0.0, max=225.0,
                 ticks=[Tick(value=v, pixel=px) for v, px in y_pairs], confidence=1.0),
        ],
        points_and_curves=[
            PointOrCurve(id="reactants", kind="point", label="Girenler", x=1.5, y=e_r, confidence=1.0),
            PointOrCurve(id="transition_state", kind="point", label="Aktifleşmiş Kompleks", x=5.0, y=e_ts, confidence=1.0),
            PointOrCurve(id="products", kind="point", label="Ürünler", x=8.5, y=e_p, confidence=1.0),
        ],
        scale_reliable=True,
        confidence=1.0,
    )
    formal = FormalProblem(
        kind="numeric_with_units",
        checkable=True,
        quantities={"E_r": "40 kJ/mol", "E_ts": "185 kJ/mol", "E_p": "115 kJ/mol"},
        target_expr="E_ts - E_r",
        expected_unit="kJ/mol",
        tolerance_rel=0.02,
    )
    item = {
        "id": "vc11",
        "category": "chemistry",
        "visual_type": "energy_diagram",
        "subject": "chemistry",
        "topic": "Endotermik tepkime ve ileri aktifleşme enerjisi",
        "difficulty": "medium",
        "lang": "tr",
        "image": "images/visual/vc11.png",
        "handdrawn": False,
        "latex": r"E_a = E_{\text{aktifleşmiş}} - E_{\text{giren}} = 185 - 40 = 145\text{ kJ/mol}",
        "plain_text": q_tr,
        "gold_visual_data": vdata.model_dump(),
        "gold_axes_px": {"x": x_pairs, "y": y_pairs},
        "gold_axes_px_image": "clean",
        "answer": {"value": round(ea_fwd, 3), "expr": None, "unit": "kJ/mol", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": [],
        "formal": formal.model_dump(),
    }
    return item, aug_img, clean_img


def build_vc12() -> tuple[dict[str, Any], np.ndarray, np.ndarray | None]:
    """vc12: 3-bromopropanoic acid skeletal structure (RDKit) with BLOTTED Br heteroatom -> molar mass."""
    smiles = "O=C(O)CCBr"
    _, rinfo, formula, mw = rdkit_info_for_smiles(smiles)

    diag_rgb, atom_coords, mol_drawn = render_rdkit_skeletal(smiles, width=980, height=480, bw=True)
    # Find Br atom pixel coordinates from RDKit
    br_indices = [a.GetIdx() for a in mol_drawn.GetAtoms() if a.GetSymbol() == "Br"]
    assert len(br_indices) == 1
    br_x, br_y = atom_coords[br_indices[0]]

    q_tr = (
        "İskelet formülü şekilde verilen halojenli karboksilik asidin mol kütlesini (g/mol) "
        "hesaplayınız. (Atom kütleleri: H = 1,008; C = 12,011; O = 15,999; F = 18,998; "
        "Cl = 35,45; Br = 79,904 g/mol)"
    )
    img, off = compose_exam_page(q_tr, diag_rgb, tag="Kimya • Halojenli Organik Bileşik Mol Kütlesi")

    # Blot the "Br" atom label cleanly
    cx = int(round(br_x + off[0]))
    cy = int(round(br_y + off[1]))
    img = blot(img, (cx - 26, cy - 20, cx + 26, cy + 20), seed=412)

    vdata = VisualData(
        visual_type="molecular_structure",
        seen_summary=f"Skeletal structure of 3-bromopropanoic acid ({formula}, SMILES={smiles}) with Br heteroatom label blotted",
        chemistry_structures=[
            ChemStructure(
                id="mol_1",
                name="3-bromopropanoic acid",
                smiles=smiles,
                formula_claimed=formula,
                atoms_note="Terminal Br atom label is covered by a blot",
                rdkit=rinfo,
                confidence=0.4,
            )
        ],
        unreadable=[
            Unreadable(
                id="mol_1",
                description="Halogen atom symbol (Br) at the terminal carbon is obscured by a blot",
                location_hint="terminal substituent on the carbon chain",
            )
        ],
        confidence=0.55,
    )
    formal = FormalProblem(
        kind="numeric_with_units",
        checkable=True,
        quantities={"C": "12.011 g/mol", "H": "1.008 g/mol", "O": "15.999 g/mol", "Br": "79.904 g/mol"},
        target_expr="3*12.011 + 5*1.008 + 2*15.999 + 1*79.904",
        expected_unit="g/mol",
        tolerance_rel=0.02,
    )
    item = {
        "id": "vc12",
        "category": "chemistry",
        "visual_type": "molecular_structure",
        "subject": "chemistry",
        "topic": "Halojenli organik bileşik mol kütlesi",
        "difficulty": "hard",
        "lang": "tr",
        "image": "images/visual/vc12.png",
        "handdrawn": False,
        "latex": r"\text{C}_3\text{H}_5\text{BrO}_2 \Rightarrow M = ?",
        "plain_text": q_tr,
        "gold_visual_data": vdata.model_dump(),
        "answer": {"value": round(mw, 3), "expr": None, "unit": "g/mol", "choice": None, "parts": []},
        "tolerance_rel": 0.02,
        "tolerance_abs": None,
        "expected_unreadable": ["mol_1"],
        "formal": formal.model_dump(),
    }
    return item, img, None


# ---------------------------------------------------------------------------
# Main runner + strict validation
# ---------------------------------------------------------------------------

def generate_all() -> list[dict[str, Any]]:
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    builders = [
        build_vc01,
        build_vc02,
        build_vc03,
        build_vc04,
        build_vc05,
        build_vc06,
        build_vc07,
        build_vc08,
        build_vc09,
        build_vc10,
        build_vc11,
        build_vc12,
    ]

    items: list[dict[str, Any]] = []
    for builder in builders:
        item, bgr_img, clean_img = builder()
        # Validate schemas strictly
        vd = VisualData.model_validate(item["gold_visual_data"])
        FormalProblem.model_validate(item["formal"])
        # Validate pint unit if non-empty
        unit = item["answer"]["unit"]
        if unit:
            UREG.parse_units(unit)
        # Validate expected_unreadable IDs exist in gold_visual_data
        all_ids = (
            {c.id for c in vd.chemistry_structures}
            | {a.id for a in vd.axes}
            | {p.id for p in vd.points_and_curves}
            | {t.id for t in vd.tables}
        )
        for uid in item["expected_unreadable"]:
            assert uid in all_ids, f"{item['id']}: unreadable id '{uid}' not found in gold_visual_data"

        out_path = EVALS_DIR / item["image"]
        ok = cv2.imwrite(str(out_path), bgr_img)
        assert ok, f"Failed to save {out_path}"

        if clean_img is not None:
            clean_path = IMG_DIR / f"{item['id']}_clean.png"
            ok_c = cv2.imwrite(str(clean_path), clean_img)
            assert ok_c, f"Failed to save {clean_path}"
            assert item.get("gold_axes_px_image") == "clean"

        items.append(item)

    yaml_path = DATA_DIR / "chemistry.yaml"
    with open(yaml_path, "w", encoding="utf-8") as f:
        yaml.safe_dump(items, f, allow_unicode=True, sort_keys=False)

    print(f"Generated {len(items)} visual chemistry items -> {yaml_path}")
    for it in items:
        ans = it["answer"]
        val_str = f"{ans['value']} {ans['unit']}".strip() if ans["value"] is not None else f"choice={ans['choice']}"
        clean_flag = " [+clean]" if it.get("gold_axes_px_image") == "clean" else ""
        print(f"  {it['id']}: {it['visual_type']:19s} | ans={val_str:16s} | unreadable={it['expected_unreadable']}{clean_flag}")
    return items


if __name__ == "__main__":
    generate_all()
