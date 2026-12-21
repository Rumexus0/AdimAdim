"""Chemistry verification checks: mass/atom conservation, equation balancing, SMILES/RDKit consistency."""
from __future__ import annotations

from app.schemas.formal import FormalProblem
from app.schemas.solution import CheckResult, FinalAnswer
from app.schemas.visual import VisualData
from app.tools.chem import balance_equation, check_balanced, smiles_info
from app.verify.unit_checks import check_numeric_with_units


def check_chemistry(
    formal: FormalProblem,
    final_answer: FinalAnswer,
    visual: VisualData | None = None,
) -> list[CheckResult]:
    checks: list[CheckResult] = []

    if formal.kind == "chem_balance" and formal.chem_equation:
        try:
            gold_coeffs = balance_equation(formal.chem_equation)
            if isinstance(final_answer.value, list):
                claimed = [int(round(float(x))) for x in final_answer.value]
                ok = claimed == gold_coeffs
                checks.append(
                    CheckResult(
                        name="chem:balance_coeffs",
                        kind="authoritative",
                        passed=ok,
                        detail=f"Denkleştirilmiş katsayılar: {gold_coeffs} (iddia: {claimed})",
                    )
                )
            else:
                # Try parsing final_answer.latex as balanced equation
                cleaned = final_answer.latex.replace(r"\rightarrow", "->").replace(r"\text{", "").replace("}", "").replace(r"\,", " ")
                balanced, diff = check_balanced(cleaned)
                checks.append(
                    CheckResult(
                        name="chem:atom_conservation",
                        kind="authoritative",
                        passed=balanced,
                        detail="Atom ve yük korunumu sağlandı" if balanced else f"Korunum farkı: {diff}",
                    )
                )
        except Exception as exc:
            checks.append(CheckResult(name="chem:balance", kind="authoritative", passed=None, detail=f"Denkleştirme kontrol edilemedi: {exc}"))

    elif formal.kind in ("stoichiometry", "ph"):
        if formal.chem_equation:
            try:
                balanced, diff = check_balanced(formal.chem_equation)
                checks.append(
                    CheckResult(
                        name="chem:atom_conservation",
                        kind="weak",
                        passed=balanced,
                        detail="Tepkime denk" if balanced else f"Tepkime denk değil: {diff}",
                    )
                )
            except Exception:
                pass
        checks.extend(check_numeric_with_units(formal, final_answer))

    # RDKit consistency on any visual chemistry structures
    if visual and visual.chemistry_structures:
        for cs in visual.chemistry_structures:
            if not cs.smiles:
                continue
            info = smiles_info(cs.smiles, cs.formula_claimed)
            if not info.valid:
                checks.append(
                    CheckResult(
                        name=f"chem:rdkit:{cs.id or cs.name}",
                        kind="weak",
                        passed=False,
                        detail=f"Geçersiz SMILES: {cs.smiles}",
                    )
                )
            elif info.matches_claimed is False:
                checks.append(
                    CheckResult(
                        name=f"chem:rdkit_formula:{cs.id or cs.name}",
                        kind="authoritative",
                        passed=False,
                        detail=f"RDKit formülü ({info.formula}) ile iddia edilen formül ({cs.formula_claimed}) uyuşmuyor.",
                    )
                )
            else:
                checks.append(
                    CheckResult(
                        name=f"chem:rdkit:{cs.id or cs.name}",
                        kind="info",
                        passed=True,
                        detail=f"RDKit: {info.formula}, M = {info.mol_weight} g/mol",
                    )
                )
    return checks
