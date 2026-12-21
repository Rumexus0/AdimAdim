"""Force balance and vector direction consistency checks."""
from __future__ import annotations

import math

import sympy as sp

from app.schemas.formal import ForceItem, FormalProblem
from app.schemas.solution import CheckResult, FinalAnswer
from app.schemas.visual import Vector
from app.tools.units import parse_quantity
from app.verify.sympy_checks import _LOCAL_FUNCS


def net_force(vectors: list[tuple[float, float]]) -> tuple[float, float, float, float]:
    """Input: list of (magnitude, direction_deg). Returns (fx, fy, mag, angle_deg)."""
    fx = sum(m * math.cos(math.radians(a)) for m, a in vectors)
    fy = sum(m * math.sin(math.radians(a)) for m, a in vectors)
    mag = math.hypot(fx, fy)
    ang = math.degrees(math.atan2(fy, fx)) % 360.0
    return fx, fy, mag, ang


def is_equilibrium(vectors: list[tuple[float, float]], tol: float = 1e-4) -> bool:
    _, _, mag, _ = net_force(vectors)
    return mag <= tol


def direction_consistent(vectors: list[tuple[float, float]], claimed_deg: float, tol_deg: float = 5.0) -> bool:
    _, _, mag, ang = net_force(vectors)
    if mag < 1e-9:
        return True
    diff = abs(((ang - claimed_deg) + 180.0) % 360.0 - 180.0)
    return diff <= tol_deg


def check_forces(formal: FormalProblem, final_answer: FinalAnswer, visual_vectors: list[Vector] | None = None) -> list[CheckResult]:
    checks: list[CheckResult] = []
    # Evaluate numeric force magnitudes from formal.forces (or visual vectors)
    vecs: list[tuple[float, float]] = []
    q_vals: dict[str, float] = {}
    for k, raw in formal.quantities.items():
        try:
            q_vals[k] = float(parse_quantity(raw).to_base_units().magnitude)
        except Exception:
            pass

    for f in formal.forces:
        try:
            expr = sp.sympify(f.magnitude.replace("^", "**"), locals=_LOCAL_FUNCS)
            m = float(expr.subs(q_vals))
            vecs.append((m, float(f.direction_deg)))
        except Exception:
            pass

    if not vecs and visual_vectors:
        for v in visual_vectors:
            if v.magnitude is not None and v.direction_deg is not None:
                vecs.append((float(v.magnitude), float(v.direction_deg)))

    if not vecs:
        return checks

    fx, fy, mag, ang = net_force(vecs)
    checks.append(
        CheckResult(
            name="physics:net_force",
            kind="info",
            passed=True,
            detail=f"Bileşke kuvvet: Fx={fx:.4g}, Fy={fy:.4g}, |F|={mag:.4g}, açı={ang:.1f}°",
        )
    )
    if final_answer.value is not None and formal.target_expr:
        try:
            env = dict(q_vals)
            env.update({"Fx": fx, "Fy": fy, "F_net": mag, "angle": ang})
            expr = sp.sympify(formal.target_expr.replace("^", "**"), locals=_LOCAL_FUNCS)
            comp = float(expr.subs(env))
            claimed = float(final_answer.value[0] if isinstance(final_answer.value, list) else final_answer.value)
            ok = math.isclose(comp, claimed, rel_tol=max(formal.tolerance_rel, 0.01), abs_tol=1e-5)
            checks.append(
                CheckResult(
                    name="physics:force_balance",
                    kind="authoritative",
                    passed=ok,
                    detail=f"Kuvvet dengesi bağımsız sonucu: {comp:.6g} (iddia: {claimed:.6g})",
                )
            )
        except Exception as exc:
            checks.append(CheckResult(name="physics:force_balance", kind="authoritative", passed=None, detail=f"Hesaplanamadı: {exc}"))
    return checks
