"""FormalProblem: machine-checkable restatement produced ONLY from the question (not the solution)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

FormalKind = Literal[
    "solve_equation", "system", "evaluate", "equivalence", "derivative", "integral", "limit",
    "probability", "numeric_with_units", "chem_balance", "stoichiometry", "ph",
    "circuit_dc", "force_balance", "none",
]


class NetlistItem(BaseModel):
    kind: Literal["R", "V", "I", "C", "L"]
    name: str
    node_a: str
    node_b: str
    value: float


class ForceItem(BaseModel):
    name: str
    magnitude: str  # sympy expression or number, may reference quantities
    direction_deg: float


class FormalPart(BaseModel):
    label: str
    kind: FormalKind
    sympy_exprs: list[str] = []
    variables: list[str] = []
    target_expr: str = ""
    expected_unit: str = ""


class FormalProblem(BaseModel):
    kind: FormalKind = "none"
    checkable: bool = False
    # math
    sympy_exprs: list[str] = []  # equations as "lhs = rhs" or expressions
    variables: list[str] = []
    target_expr: str = ""  # expression whose value is the answer (evaluate/derivative/integral/limit, or post-solve target for system/solve_equation)
    wrt: str = ""  # differentiation / integration variable
    order: int = 1  # derivative order (1 for f', 2 for f'', ...)
    eval_point: str = ""  # optional point to evaluate derivative at (e.g. "3" for f''(3))
    limit_point: str = ""
    # physics / numeric
    quantities: dict[str, str] = {}  # name -> "2.0 kg"
    expected_unit: str = ""
    # chemistry
    chem_equation: str = ""
    # circuit
    netlist: list[NetlistItem] = []
    circuit_target: str = ""  # e.g. "I(R1)" or "V(n2)"
    # forces
    forces: list[ForceItem] = []
    tolerance_rel: float = 0.01
    parts: list[FormalPart] = []
    note: str = ""
