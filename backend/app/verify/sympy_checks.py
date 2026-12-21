"""Independent SymPy verification checks with hard wall-clock timeout isolation."""
from __future__ import annotations

import atexit
import math
import multiprocessing as mp
import os
import re
import threading
from typing import Any

_SYMPY_LOCK = threading.Lock()
_worker_proc: mp.Process | None = None
_worker_conn: Any = None

import sympy as sp
from sympy.parsing.latex import parse_latex

from app.schemas.solution import CheckResult

_LOCAL_FUNCS = {
    "sqrt": sp.sqrt,
    "sin": sp.sin,
    "cos": sp.cos,
    "tan": sp.tan,
    "asin": sp.asin,
    "acos": sp.acos,
    "atan": sp.atan,
    "exp": sp.exp,
    "log": sp.log,
    "ln": sp.log,
    "abs": sp.Abs,
    "Abs": sp.Abs,
    "pi": sp.pi,
    "E": sp.E,
    "oo": sp.oo,
    "factorial": sp.factorial,
    "binomial": sp.binomial,
}


def parse_expr_safe(text: str) -> sp.Expr:
    s = (text or "").strip()
    if not s:
        raise ValueError("Empty expression")
    # Remove outer $ or \( \)
    s = re.sub(r"^\$+|\$+$", "", s).strip()
    # Try plain SymPy syntax first when no LaTeX commands
    if "\\" not in s and "{" not in s:
        try:
            return sp.sympify(s.replace("^", "**"), locals=_LOCAL_FUNCS)
        except Exception:
            pass
    # Strip trailing text/units like \text{ m}
    cleaned = re.sub(r"\\text\{[^}]*\}", "", s).strip()
    try:
        return parse_latex(cleaned)
    except Exception:
        return sp.sympify(cleaned.replace("^", "**"), locals=_LOCAL_FUNCS)


def _close(a: float, b: float, rel_tol: float) -> bool:
    return math.isclose(a, b, rel_tol=rel_tol, abs_tol=max(1e-6, rel_tol * 1e-2))


def _compare_numeric_sets(computed: list[float], claimed: float | list[float], rel_tol: float) -> bool:
    claimed_list = claimed if isinstance(claimed, list) else [claimed]
    if len(computed) != len(claimed_list):
        # Allow single-root match if problem asks for positive/specific root and solution is subset
        if len(claimed_list) == 1 and any(_close(c, claimed_list[0], rel_tol) for c in computed):
            return True
        return False
    c_sorted = sorted(computed)
    cl_sorted = sorted(float(x) for x in claimed_list)
    return all(_close(a, b, rel_tol) for a, b in zip(c_sorted, cl_sorted))


def _extract_claimed_expr(claimed_latex: str) -> sp.Expr | None:
    if not claimed_latex:
        return None
    s = claimed_latex.strip()
    # If "x = 5" or "f'(x) = 2x", take RHS
    if "=" in s and "\\neq" not in s:
        s = s.split("=")[-1].strip()
    # Drop "+ C" for indefinite integrals when comparing derivatives
    s = re.sub(r"\+\s*[Cc]\s*$", "", s).strip()
    try:
        return parse_expr_safe(s)
    except Exception:
        return None


def _run_sympy_task(payload: dict[str, Any], q: mp.Queue) -> None:
    try:
        res = _execute_sympy_check(payload)
        q.put(("ok", res))
    except Exception as exc:
        q.put(("err", f"{type(exc).__name__}: {exc}"))


def _execute_sympy_check(p: dict[str, Any]) -> tuple[bool | None, str]:
    kind: str = p["kind"]
    rel_tol: float = float(p.get("rel_tol", 0.01))
    claimed_val = p.get("claimed_value")
    claimed_latex: str = p.get("claimed_latex") or ""

    if kind in ("solve_equation", "system"):
        vars_syms = [sp.Symbol(v) for v in p.get("variables", [])]
        eqs = []
        for raw in p.get("sympy_exprs", []):
            if "=" in raw:
                lhs, rhs = raw.split("=", 1)
                eqs.append(sp.Eq(parse_expr_safe(lhs), parse_expr_safe(rhs)))
            else:
                eqs.append(sp.Eq(parse_expr_safe(raw), 0))
        if not eqs or not vars_syms:
            return None, "Eksik denklem veya değişken"
        sols = sp.solve(eqs, vars_syms, dict=True)
        if not sols:
            return None, "SymPy çözüm kümesi üretemedi"
        target_raw = (p.get("target_expr") or "").strip()
        if target_raw:
            t_expr = parse_expr_safe(target_raw)
            eval_vals: list[sp.Expr] = [sp.simplify(t_expr.subs(s)) for s in sols]
            real_targets: list[float] = []
            for ev in eval_vals:
                try:
                    c = complex(sp.N(ev))
                    if abs(c.imag) < 1e-7:
                        real_targets.append(float(c.real))
                except Exception:
                    pass
            if claimed_val is not None and real_targets:
                ok = _compare_numeric_sets(real_targets, claimed_val, rel_tol)
                return ok, f"SymPy hedef değeri ({target_raw}): {[round(x, 6) for x in sorted(real_targets)]}"
            cl_expr = _extract_claimed_expr(claimed_latex)
            if cl_expr is not None:
                ok = any(sp.simplify(ev - cl_expr) == 0 for ev in eval_vals)
                return ok, f"SymPy hedef ifadesi ({target_raw}): {[str(ev) for ev in eval_vals]}"
            return None, "Hedef ifade karşılaştırılamadı"
        if len(vars_syms) == 1:
            sym = vars_syms[0]
            real_vals = []
            for s in sols:
                v = complex(sp.N(s[sym]))
                if abs(v.imag) < 1e-7:
                    real_vals.append(float(v.real))
            if claimed_val is not None and real_vals:
                ok = _compare_numeric_sets(real_vals, claimed_val, rel_tol)
                return ok, f"SymPy kökleri: {[round(x, 6) for x in sorted(real_vals)]}"
            # Symbolic match
            cl_expr = _extract_claimed_expr(claimed_latex)
            if cl_expr is not None:
                ok = any(sp.simplify(s[sym] - cl_expr) == 0 for s in sols)
                return ok, f"SymPy sembolik kökler: {[str(s[sym]) for s in sols]}"
        else:
            # Multi-variable system: compare list of values in variable order
            s0 = sols[0]
            comp = [float(sp.N(s0[v]).evalf()) for v in vars_syms if v in s0]
            if claimed_val is not None:
                cl = claimed_val if isinstance(claimed_val, list) else [claimed_val]
                if len(comp) == len(cl):
                    ok = all(_close(a, float(b), rel_tol) for a, b in zip(comp, cl))
                    return ok, f"SymPy sistem çözümü: {[round(x, 6) for x in comp]}"
        return None, "Karşılaştırılacak değer bulunamadı"

    if kind in ("evaluate", "probability"):
        expr = parse_expr_safe(p.get("target_expr", ""))
        try:
            expr = sp.simplify(sp.expand_log(expr, force=True))
        except Exception:
            pass
        if expr.free_symbols:
            # Invariant check for arbitrary positive parameters such as unspecified log base b
            syms = sorted(expr.free_symbols, key=str)
            v_a = complex(sp.N(expr.subs({s: 2.0 for s in syms})))
            v_b = complex(sp.N(expr.subs({s: 10.0 for s in syms})))
            if abs(v_a - v_b) < 1e-7 * max(1.0, abs(v_a)) and abs(v_a.imag) < 1e-8:
                comp = float(v_a.real)
                if claimed_val is not None:
                    cl = float(claimed_val[0] if isinstance(claimed_val, list) else claimed_val)
                    ok = _close(comp, cl, rel_tol)
                    return ok, f"SymPy değeri: {comp:.6g}"
            return None, f"Serbest sembol(ler) sadeleştirilemedi: {[str(s) for s in syms]}"
        val = complex(sp.N(expr))
        if abs(val.imag) < 1e-8:
            comp = float(val.real)
            if claimed_val is not None:
                cl = float(claimed_val[0] if isinstance(claimed_val, list) else claimed_val)
                ok = _close(comp, cl, rel_tol)
                return ok, f"SymPy değeri: {comp:.6g}"
        cl_expr = _extract_claimed_expr(claimed_latex)
        if cl_expr is not None:
            ok = sp.simplify(expr - cl_expr) == 0
            return ok, f"SymPy ifadesi: {sp.simplify(expr)}"
        return None, "İddia edilen değer ayrıştırılamadı"

    if kind == "equivalence":
        expr = parse_expr_safe(p.get("target_expr", ""))
        cl_expr = _extract_claimed_expr(claimed_latex)
        if cl_expr is None:
            return None, "İddia edilen ifade ayrıştırılamadı"
        if sp.simplify(expr - cl_expr) == 0:
            return True, "Sembolik eşdeğerlik doğrulandı"
        # Numeric spot-check fallback for transcendental forms
        syms = sorted(expr.free_symbols | cl_expr.free_symbols, key=str)
        if syms:
            for t in (0.7, 1.3, 2.1):
                sub = {s: t + 0.1 * i for i, s in enumerate(syms)}
                v1 = complex(sp.N(expr.subs(sub)))
                v2 = complex(sp.N(cl_expr.subs(sub)))
                if abs(v1 - v2) > max(1e-5, 1e-4 * abs(v1)):
                    return False, f"Sayısal eşdeğerlik uyuşmadı ({v1:.4g} != {v2:.4g})"
            return True, "Sayısal örnekleme ile eşdeğerlik doğrulandı"
        return False, "Sembolik ifadeler eşdeğer değil"

    if kind == "derivative":
        wrt = sp.Symbol(p.get("wrt") or "x")
        order = max(1, int(p.get("order") or 1))
        expr = parse_expr_safe(p.get("target_expr", ""))
        comp = sp.diff(expr, wrt, order)
        eval_pt_raw = (p.get("eval_point") or "").strip()
        if eval_pt_raw:
            pt = parse_expr_safe(eval_pt_raw)
            comp = sp.simplify(comp.subs(wrt, pt))
        if claimed_val is not None and not comp.free_symbols:
            cl = float(claimed_val[0] if isinstance(claimed_val, list) else claimed_val)
            return _close(float(sp.N(comp)), cl, rel_tol), f"SymPy türev: {comp}"
        cl_expr = _extract_claimed_expr(claimed_latex)
        if cl_expr is not None:
            ok = sp.simplify(comp - cl_expr) == 0
            return ok, f"SymPy türev: {comp}"
        return None, "Türev cevabı ayrıştırılamadı"

    if kind == "integral":
        wrt = sp.Symbol(p.get("wrt") or "x")
        integrand = parse_expr_safe(p.get("target_expr", ""))
        # Definite integral if sympy_exprs has bounds ["a", "b"]
        bounds = p.get("sympy_exprs") or []
        if len(bounds) == 2:
            a, b = parse_expr_safe(bounds[0]), parse_expr_safe(bounds[1])
            comp = sp.integrate(integrand, (wrt, a, b))
            if claimed_val is not None:
                cl = float(claimed_val[0] if isinstance(claimed_val, list) else claimed_val)
                return _close(float(sp.N(comp)), cl, rel_tol), f"SymPy belirli integral: {float(sp.N(comp)):.6g}"
            cl_expr = _extract_claimed_expr(claimed_latex)
            if cl_expr is not None:
                return sp.simplify(comp - cl_expr) == 0, f"SymPy belirli integral: {comp}"
        # Indefinite integral: differentiate claimed antiderivative and compare to integrand!
        cl_expr = _extract_claimed_expr(claimed_latex)
        if cl_expr is not None:
            diff_back = sp.diff(cl_expr, wrt)
            ok = sp.simplify(diff_back - integrand) == 0
            return ok, f"Türev geri-kontrolü: d/d{wrt}({cl_expr}) = {diff_back}"
        return None, "İntegral cevabı ayrıştırılamadı"

    if kind == "limit":
        wrt = sp.Symbol(p.get("wrt") or "x")
        expr = parse_expr_safe(p.get("target_expr", ""))
        pt = parse_expr_safe(p.get("limit_point") or "0")
        comp = sp.limit(expr, wrt, pt)
        if claimed_val is not None and comp.is_number and comp.is_finite:
            cl = float(claimed_val[0] if isinstance(claimed_val, list) else claimed_val)
            return _close(float(sp.N(comp)), cl, rel_tol), f"SymPy limit: {float(sp.N(comp)):.6g}"
        cl_expr = _extract_claimed_expr(claimed_latex)
        if cl_expr is not None:
            return sp.simplify(comp - cl_expr) == 0, f"SymPy limit: {comp}"
        return None, "Limit cevabı ayrıştırılamadı"

    return None, f"Desteklenmeyen SymPy kontrol türü: {kind}"


def _sympy_worker_loop(conn: Any) -> None:
    while True:
        try:
            payload = conn.recv()
        except EOFError:
            break
        if payload is None:
            break
        try:
            res = _execute_sympy_check(payload)
            conn.send(("ok", res))
        except Exception as exc:
            conn.send(("err", f"{type(exc).__name__}: {exc}"))


def _kill_sympy_worker() -> None:
    global _worker_proc, _worker_conn
    if _worker_conn is not None:
        try:
            _worker_conn.close()
        except Exception:
            pass
        _worker_conn = None
    if _worker_proc is not None:
        try:
            if _worker_proc.is_alive():
                _worker_proc.terminate()
                _worker_proc.join(1.0)
        except Exception:
            pass
        _worker_proc = None


atexit.register(_kill_sympy_worker)


def _ensure_sympy_worker() -> tuple[mp.Process, Any]:
    global _worker_proc, _worker_conn
    if _worker_proc is not None and _worker_proc.is_alive() and _worker_conn is not None:
        return _worker_proc, _worker_conn
    _kill_sympy_worker()
    ctx = mp.get_context("spawn")
    parent_conn, child_conn = ctx.Pipe(duplex=True)
    proc = ctx.Process(target=_sympy_worker_loop, args=(child_conn,), daemon=True)
    proc.start()
    child_conn.close()
    _worker_proc = proc
    _worker_conn = parent_conn
    return proc, parent_conn


def run_sympy_check(
    payload: dict[str, Any],
    *,
    timeout_seconds: float = 5.0,
    use_subprocess: bool = True,
) -> CheckResult:
    """Execute a SymPy check with hard timeout protection in a warm reusable killable subprocess."""
    if not use_subprocess:
        try:
            passed, detail = _execute_sympy_check(payload)
            return CheckResult(name=f"sympy:{payload['kind']}", kind="authoritative", passed=passed, detail=detail)
        except Exception as exc:
            return CheckResult(name=f"sympy:{payload['kind']}", kind="authoritative", passed=None, detail=f"Hata: {exc}")

    with _SYMPY_LOCK:
        try:
            _proc, conn = _ensure_sympy_worker()
            conn.send(payload)
            if not conn.poll(timeout_seconds):
                _kill_sympy_worker()
                return CheckResult(
                    name=f"sympy:{payload['kind']}",
                    kind="authoritative",
                    passed=None,
                    detail=f"SymPy zaman aşımı ({timeout_seconds}s)",
                )
            status, data = conn.recv()
        except Exception as exc:
            _kill_sympy_worker()
            return CheckResult(name=f"sympy:{payload['kind']}", kind="authoritative", passed=None, detail=f"SymPy yanıt vermedi: {exc}")
    if status == "err":
        return CheckResult(name=f"sympy:{payload['kind']}", kind="authoritative", passed=None, detail=f"SymPy hatası: {data}")
    passed, detail = data
    return CheckResult(name=f"sympy:{payload['kind']}", kind="authoritative", passed=passed, detail=detail)
