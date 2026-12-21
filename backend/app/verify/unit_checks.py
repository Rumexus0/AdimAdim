"""Unit-aware numeric recomputation and dimensional consistency checks via pint."""
from __future__ import annotations

import math

import sympy as sp

from app.schemas.formal import FormalProblem
from app.schemas.solution import CheckResult, FinalAnswer
from app.tools.units import parse_quantity, parse_unit, same_dimension, ureg
from app.verify.sympy_checks import _LOCAL_FUNCS


def check_numeric_with_units(formal: FormalProblem, final_answer: FinalAnswer) -> list[CheckResult]:
    checks: list[CheckResult] = []
    # 1. Dimensional consistency check (weak on its own, required alongside authoritative check)
    if formal.expected_unit and final_answer.unit:
        try:
            dim_ok = same_dimension(formal.expected_unit, final_answer.unit)
            checks.append(
                CheckResult(
                    name="unit:dimension",
                    kind="weak",
                    passed=dim_ok,
                    detail=(
                        f"Birim boyutu uyumlu ({final_answer.unit} ~ {formal.expected_unit})"
                        if dim_ok
                        else f"Birim boyutu uyuşmuyor: verilen '{final_answer.unit}', beklenen '{formal.expected_unit}'"
                    ),
                )
            )
        except Exception as exc:
            checks.append(CheckResult(name="unit:dimension", kind="weak", passed=None, detail=f"Birim ayrıştırılamadı: {exc}"))

    # 2. Independent pint calculation from given quantities and formula
    if not formal.target_expr or final_answer.value is None:
        return checks
    try:
        expr = sp.sympify(formal.target_expr.replace("^", "**"), locals=_LOCAL_FUNCS)
        env: dict[str, object] = {
            "pi": math.pi,
            "e": math.e,
            "sqrt": lambda x: x ** 0.5,
            "sin": lambda x: math.sin(x.to("radian").magnitude if hasattr(x, "to") else float(x)),
            "cos": lambda x: math.cos(x.to("radian").magnitude if hasattr(x, "to") else float(x)),
            "tan": lambda x: math.tan(x.to("radian").magnitude if hasattr(x, "to") else float(x)),
            "log": lambda x: math.log(float(x.magnitude if hasattr(x, "magnitude") else x)),
            "log10": lambda x: math.log10(float(x.magnitude if hasattr(x, "magnitude") else x)),
            "exp": lambda x: math.exp(float(x.magnitude if hasattr(x, "magnitude") else x)),
            "abs": abs,
        }
        for k, raw_q in formal.quantities.items():
            env[k] = parse_quantity(raw_q)
        syms = [sp.Symbol(k) for k in formal.quantities]
        fn = sp.lambdify(syms, expr, modules=[env, "math"])
        computed = fn(*[env[k] for k in formal.quantities])

        claimed_num = float(final_answer.value[0] if isinstance(final_answer.value, list) else final_answer.value)
        target_u = parse_unit(final_answer.unit or formal.expected_unit)
        if isinstance(computed, ureg.Quantity):
            if target_u != ureg.dimensionless:
                comp_in_claimed = float(computed.to(target_u).magnitude)
            else:
                comp_in_claimed = float(computed.to_base_units().magnitude)
        else:
            comp_in_claimed = float(computed)

        tol = max(formal.tolerance_rel, 0.5 * (10 ** (-(max(1, final_answer.sig_figs) - 1))) if final_answer.sig_figs <= 3 else 0.01)
        ok = math.isclose(comp_in_claimed, claimed_num, rel_tol=tol, abs_tol=1e-6)
        checks.append(
            CheckResult(
                name="pint:numeric_recompute",
                kind="authoritative",
                passed=ok,
                detail=f"Bağımsız pint hesabı: {comp_in_claimed:.6g} {final_answer.unit or formal.expected_unit} (iddia: {claimed_num:.6g})",
            )
        )
    except Exception as exc:
        checks.append(
            CheckResult(
                name="pint:numeric_recompute",
                kind="authoritative",
                passed=None,
                detail=f"Birimli yeniden hesaplama çalıştırılamadı: {exc}",
            )
        )
    return checks
