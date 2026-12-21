"""Chemistry tools: formula parsing (including hydrates & charges), balancing via SymPy nullspace,
molar mass and SMILES validation via RDKit, stoichiometry and pH calculations."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from math import gcd
from functools import reduce
import math
import re

from rdkit import Chem
from rdkit.Chem import Descriptors, rdMolDescriptors
import sympy as sp

from app.schemas.visual import ChemStructure, RDKitInfo

_PT = Chem.GetPeriodicTable()
_TOKEN = re.compile(r"([A-Z][a-z]?|\(|\)|\[|\]|\d+)")
_CHARGE = re.compile(r"(?:\^?(\d*)([+-]))$")


def parse_formula(formula: str) -> tuple[Counter[str], int]:
    """Parse chemical formula including nested parentheses, hydrates ('·' or '.'), and trailing charge.
    Returns (element_counts, net_charge). Example: 'Ca(OH)2·2H2O' -> ({'Ca':1,'O':4,'H':6}, 0)."""
    s = formula.strip().replace(" ", "")
    if not s:
        raise ValueError("Empty chemical formula")

    total: Counter[str] = Counter()
    total_charge = 0
    # Split hydrates on middle dot or dot
    parts = re.split(r"[·•.]", s)
    for part in parts:
        if not part:
            continue
        mult_match = re.match(r"^(\d+)(.+)$", part)
        part_mult = int(mult_match.group(1)) if mult_match else 1
        body = mult_match.group(2) if mult_match else part

        charge = 0
        m_ch = _CHARGE.search(body)
        if m_ch:
            mag = int(m_ch.group(1)) if m_ch.group(1) else 1
            charge = mag if m_ch.group(2) == "+" else -mag
            body = body[: m_ch.start()]

        tokens = _TOKEN.findall(body)
        if "".join(tokens) != body:
            raise ValueError(f"Unrecognized syntax in formula: {formula}")

        stack: list[Counter[str]] = [Counter()]
        i = 0
        while i < len(tokens):
            tok = tokens[i]
            if tok in ("(", "["):
                stack.append(Counter())
                i += 1
            elif tok in (")", "]"):
                if len(stack) < 2:
                    raise ValueError(f"Unmatched closing bracket in {formula}")
                grp = stack.pop()
                mult = 1
                if i + 1 < len(tokens) and tokens[i + 1].isdigit():
                    mult = int(tokens[i + 1])
                    i += 2
                else:
                    i += 1
                for el, cnt in grp.items():
                    stack[-1][el] += cnt * mult
            elif tok[0].isupper():
                if _PT.GetAtomicNumber(tok) <= 0:
                    raise ValueError(f"Unknown element symbol: {tok}")
                mult = 1
                if i + 1 < len(tokens) and tokens[i + 1].isdigit():
                    mult = int(tokens[i + 1])
                    i += 2
                else:
                    i += 1
                stack[-1][tok] += mult
            else:
                raise ValueError(f"Unexpected token {tok} in {formula}")
        if len(stack) != 1:
            raise ValueError(f"Unclosed bracket in {formula}")
        for el, cnt in stack[0].items():
            total[el] += cnt * part_mult
        total_charge += charge * part_mult

    return total, total_charge


def _split_species(side: str) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []
    # Split on ' + ' or '+' not immediately followed by end/charge
    raw_terms = re.split(r"\s+\+\s+|(?<=[A-Za-z0-9\)\]])\+(?=[A-Z0-9\(])", side.strip())
    for raw in raw_terms:
        t = raw.strip()
        if not t:
            continue
        # Remove state annotations like (s), (l), (g), (aq)
        t = re.sub(r"\((?:s|l|g|aq)\)$", "", t).strip()
        m = re.match(r"^(\d+)\s*(.+)$", t)
        coeff = int(m.group(1)) if m else 1
        form = m.group(2).strip() if m else t
        out.append((coeff, form))
    return out


def parse_equation(equation: str) -> tuple[list[tuple[int, str]], list[tuple[int, str]]]:
    eq = equation.replace("→", "->").replace("⇌", "->").replace("=", "->")
    if "->" not in eq:
        raise ValueError("Equation must contain '->'")
    lhs, rhs = eq.split("->", 1)
    return _split_species(lhs), _split_species(rhs)


def check_balanced(equation: str) -> tuple[bool, dict[str, int]]:
    """Verify atom and charge conservation. Returns (is_balanced, {element_or_charge: rhs - lhs})."""
    left, right = parse_equation(equation)
    lhs_cnt: Counter[str] = Counter()
    rhs_cnt: Counter[str] = Counter()
    lhs_q = 0
    rhs_q = 0
    for c, f in left:
        atoms, q = parse_formula(f)
        for el, n in atoms.items():
            lhs_cnt[el] += c * n
        lhs_q += c * q
    for c, f in right:
        atoms, q = parse_formula(f)
        for el, n in atoms.items():
            rhs_cnt[el] += c * n
        rhs_q += c * q

    diff: dict[str, int] = {}
    for el in sorted(set(lhs_cnt) | set(rhs_cnt)):
        d = rhs_cnt[el] - lhs_cnt[el]
        if d != 0:
            diff[el] = d
    if rhs_q != lhs_q:
        diff["charge"] = rhs_q - lhs_q
    return len(diff) == 0, diff


def balance_equation(equation: str) -> list[int]:
    """Return smallest positive integer stoichiometric coefficients for all species (LHS then RHS)."""
    left, right = parse_equation(equation)
    species = [f for _, f in left] + [f for _, f in right]
    parsed = [parse_formula(f) for f in species]
    elements = sorted({el for atoms, _ in parsed for el in atoms})
    has_charge = any(q != 0 for _, q in parsed)
    n_lhs = len(left)
    rows = []
    for el in elements:
        row = []
        for idx, (atoms, _) in enumerate(parsed):
            sign = 1 if idx < n_lhs else -1
            row.append(sign * atoms.get(el, 0))
        rows.append(row)
    if has_charge:
        rows.append([(1 if i < n_lhs else -1) * q for i, (_, q) in enumerate(parsed)])

    mat = sp.Matrix(rows)
    ns = mat.nullspace()
    if len(ns) != 1:
        raise ValueError(f"Equation does not have a unique balance solution (nullspace dim={len(ns)})")
    vec = ns[0]
    lcm_den = 1
    for v in vec:
        den = sp.fraction(sp.nsimplify(v))[1]
        lcm_den = sp.ilcm(lcm_den, int(den))
    ints = [int(v * lcm_den) for v in vec]
    if all(x < 0 for x in ints):
        ints = [-x for x in ints]
    if any(x <= 0 for x in ints):
        raise ValueError(f"Non-positive balance coefficients: {ints}")
    g = reduce(gcd, ints)
    return [x // g for x in ints]


def molar_mass(formula: str) -> float:
    atoms, _ = parse_formula(formula)
    total = 0.0
    for el, cnt in atoms.items():
        total += _PT.GetAtomicWeight(el) * cnt
    return round(total, 5)


def smiles_info(smiles: str, formula_claimed: str | None = None) -> RDKitInfo:
    if not smiles or not smiles.strip():
        return RDKitInfo(valid=False)
    mol = Chem.MolFromSmiles(smiles.strip())
    if mol is None:
        return RDKitInfo(valid=False)
    formula = rdMolDescriptors.CalcMolFormula(mol)
    mw = round(float(Descriptors.MolWt(mol)), 4)
    charge = int(Chem.GetFormalCharge(mol))
    matches = None
    if formula_claimed:
        try:
            a1, q1 = parse_formula(formula)
            a2, q2 = parse_formula(formula_claimed)
            matches = (a1 == a2) and (q1 == q2)
        except ValueError:
            matches = formula.strip() == formula_claimed.strip()
    return RDKitInfo(
        valid=True,
        formula=formula,
        mol_weight=mw,
        formal_charge=charge,
        matches_claimed=matches,
    )


def enrich_chemistry_structures(structures: list[ChemStructure]) -> list[ChemStructure]:
    for s in structures:
        if s.smiles:
            s.rdkit = smiles_info(s.smiles, s.formula_claimed)
    return structures


@dataclass(frozen=True)
class LimitingResult:
    limiting_index: int
    moles_reaction: float
    product_moles: list[float]


def limiting_reagent(
    reactant_moles: list[float],
    reactant_coeffs: list[int],
    product_coeffs: list[int],
) -> LimitingResult:
    extents = [m / c for m, c in zip(reactant_moles, reactant_coeffs)]
    idx = min(range(len(extents)), key=lambda i: extents[i])
    xi = extents[idx]
    return LimitingResult(
        limiting_index=idx,
        moles_reaction=xi,
        product_moles=[xi * c for c in product_coeffs],
    )


def ph_strong_acid(molarity: float) -> float:
    if molarity <= 0:
        raise ValueError("Molarity must be positive")
    return -math.log10(molarity)


def ph_weak_acid(molarity: float, ka: float) -> float:
    """Solve [H+]^2 + Ka*[H+] - Ka*C = 0 exactly (quadratic, no approximation error)."""
    if molarity <= 0 or ka <= 0:
        raise ValueError("Molarity and Ka must be positive")
    h = (-ka + math.sqrt(ka * ka + 4.0 * ka * molarity)) / 2.0
    return -math.log10(h)
