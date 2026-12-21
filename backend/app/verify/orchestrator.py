"""Verification orchestrator — the SINGLE authority that assigns Verification.status.
LLM-produced `solution.verification` is ALWAYS discarded and overwritten here."""
from __future__ import annotations

import math
import re

import sympy as sp

from app.schemas.extraction import ExtractedQuestion
from app.schemas.formal import FormalProblem
from app.schemas.solution import CheckResult, Solution, Verification
from app.tools.constants import check_constant_value
from app.verify.chem_checks import check_chemistry
from app.verify.circuit_checks import check_circuit
from app.verify.force_checks import check_forces
from app.verify.magnitude import check_magnitude
from app.verify.sympy_checks import parse_expr_safe, run_sympy_check
from app.verify.unit_checks import check_numeric_with_units


_CHOICE_UNIT_TAIL_RE = re.compile(
    r"\s*(?:\\text\{[^}]*\}|cm|mm|km|kg|mol|m/s\^?2?|km/h|m|g|s|N|J|W|V|A|Hz|Pa|K|°C)\s*$",
    re.I,
)


def _parse_choice_number(choice_latex: str) -> float | None:
    """Parse a clean numeric multiple-choice option (e.g. '-2', '14 cm', '\\frac{3}{2}').
    Returns None for conceptual/text options or multi-value expressions."""
    raw = (choice_latex or "").strip()
    if not raw:
        return None
    cleaned = raw.replace("−", "-").replace("–", "-").strip()
    cleaned = re.sub(r"^\$+|\$+$", "", cleaned).strip()
    cleaned = _CHOICE_UNIT_TAIL_RE.sub("", cleaned).strip()
    # Skip choices that contain inequalities, variables, or Turkish prose words
    if any(tok in cleaned for tok in ("<", ">", "=", "ve", "ile", "ise", ";", "±")):
        return None
    try:
        expr = parse_expr_safe(cleaned)
        if expr.free_symbols:
            return None
        val = complex(sp.N(expr))
        if abs(val.imag) > 1e-8 or not math.isfinite(val.real):
            return None
        return float(val.real)
    except Exception:
        return None


def _formal_references_claimed_answer(formal: FormalProblem, solution: Solution, question: ExtractedQuestion) -> bool:
    """Reject a formalization that smuggles the solution's final answer into `quantities` when
    that number does not appear in the question statement or visual data (prevents tautological self-check)."""
    val = solution.final_answer.value
    if val is None or isinstance(val, list) or not formal.quantities:
        return False
    # If target_expr is literally just a single variable from quantities with no computation, suspect smuggling
    target = (formal.target_expr or "").strip()
    if target in formal.quantities and len(formal.quantities) == 1:
        return True
    # Check if any quantity's numeric value equals claimed answer AND does not appear in question text/visual
    q_corpus = f"{question.plain_text} {question.latex} {question.visual_data.model_dump_json() if question.visual_data else ''}"
    for k, raw in formal.quantities.items():
        if k.lower() in ("answer", "result", "claimed", "final_answer"):
            return True
        parts = raw.strip().split()
        if parts:
            try:
                num = float(parts[0])
                if abs(num) > 1e-9 and math.isclose(num, float(val), rel_tol=1e-6):
                    # Verify that this number was actually in the question or visual data
                    if parts[0] not in q_corpus and f"{num:g}" not in q_corpus and k == target:
                        return True
            except ValueError:
                pass
    return False


def verify_solution(
    *,
    question: ExtractedQuestion,
    solution: Solution,
    formal: FormalProblem | None,
    sympy_timeout: float = 5.0,
    use_sympy_subprocess: bool = True,
) -> Verification:
    """Compute Verification strictly from independent Python checks.
    Never trusts solution.verification supplied by the LLM."""
    checks: list[CheckResult] = []
    methods: list[str] = []
    vd = question.visual_data

    # 1. Physical constants audit
    for ref in solution.constants_used:
        ok, detail = check_constant_value(ref.symbol, ref.value)
        checks.append(CheckResult(name=f"constant:{ref.symbol}", kind="weak", passed=ok, detail=detail))

    # 2. Order-of-magnitude sanity check
    mag_check = check_magnitude(solution.final_answer, question.subject, solution.topic or question.topic)
    if mag_check is not None:
        checks.append(mag_check)

    # 3. Anti-tautology guard on formal spec
    usable_formal = formal
    if formal is not None and formal.checkable:
        if _formal_references_claimed_answer(formal, solution, question):
            checks.append(
                CheckResult(
                    name="formal:independence_guard",
                    kind="weak",
                    passed=None,
                    detail="Formalizasyon bağımsızlık kontrolünden geçemedi (cevap girdi olarak kullanılmış).",
                )
            )
            usable_formal = None

    # 4. Authoritative domain checks
    if usable_formal is not None and usable_formal.checkable and usable_formal.kind != "none":
        kind = usable_formal.kind
        if kind in ("solve_equation", "system", "evaluate", "equivalence", "derivative", "integral", "limit", "probability"):
            methods.append(f"SymPy ({kind})")
            checks.append(
                run_sympy_check(
                    {
                        "kind": kind,
                        "sympy_exprs": usable_formal.sympy_exprs,
                        "variables": usable_formal.variables,
                        "target_expr": usable_formal.target_expr,
                        "wrt": usable_formal.wrt,
                        "order": usable_formal.order,
                        "eval_point": usable_formal.eval_point,
                        "limit_point": usable_formal.limit_point,
                        "rel_tol": usable_formal.tolerance_rel,
                        "claimed_value": solution.final_answer.value,
                        "claimed_latex": solution.final_answer.latex,
                    },
                    timeout_seconds=sympy_timeout,
                    use_subprocess=use_sympy_subprocess,
                )
            )
        elif kind == "numeric_with_units":
            methods.append("pint + sayısal yeniden hesaplama")
            checks.extend(check_numeric_with_units(usable_formal, solution.final_answer))
        elif kind in ("chem_balance", "stoichiometry", "ph"):
            methods.append(f"Kimya ({kind})")
            checks.extend(check_chemistry(usable_formal, solution.final_answer, vd))
        elif kind == "circuit_dc":
            methods.append("MNA + Kirchhoff")
            checks.extend(check_circuit(usable_formal, solution.final_answer, vd))
        elif kind == "force_balance":
            methods.append("Kuvvet dengesi")
            checks.extend(check_forces(usable_formal, solution.final_answer, vd.vectors if vd else None))

        # Multi-part checks: if formal.parts exists, check each part
        if usable_formal.parts and solution.final_answer.parts:
            part_map = {p.label.lower(): p for p in solution.final_answer.parts}
            for fp in usable_formal.parts:
                sp_ans = part_map.get(fp.label.lower())
                if sp_ans is None:
                    checks.append(CheckResult(name=f"part:{fp.label}", kind="authoritative", passed=None, detail=f"({fp.label}) şıkkı bulunamadı"))
                    continue
                if fp.kind in ("solve_equation", "evaluate", "derivative", "integral", "limit"):
                    checks.append(
                        run_sympy_check(
                            {
                                "kind": fp.kind,
                                "sympy_exprs": fp.sympy_exprs,
                                "variables": fp.variables,
                                "target_expr": fp.target_expr,
                                "rel_tol": usable_formal.tolerance_rel,
                                "claimed_value": sp_ans.value,
                                "claimed_latex": sp_ans.latex,
                            },
                            timeout_seconds=sympy_timeout,
                            use_subprocess=use_sympy_subprocess,
                        )
                    )
    else:
        # Even without a formal spec, still run RDKit on visual chemistry structures if present
        if vd and vd.chemistry_structures:
            checks.extend(check_chemistry(FormalProblem(), solution.final_answer, vd))

    # 4b. Multiple-choice consistency check (label presence is info; numeric mismatch is authoritative failure)
    if question.choices and solution.final_answer.choice:
        choice_map = {c.label.strip().upper().rstrip(")"): c for c in question.choices if c.label}
        valid_labels = set(choice_map.keys())
        ch = solution.final_answer.choice.strip().upper().rstrip(")")
        checks.append(
            CheckResult(
                name="choice:label_present",
                kind="info",
                passed=(ch in valid_labels) if valid_labels else None,
                detail=(
                    f"Seçilen şık ({ch}) verilen seçenekler içinde mevcut."
                    if ch in valid_labels
                    else f"Seçilen şık ({ch}) seçenek listesinde bulunamadı ({sorted(valid_labels)})."
                ),
            )
        )
        if ch in choice_map and solution.final_answer.value is not None and not isinstance(solution.final_answer.value, list):
            opt_val = _parse_choice_number(choice_map[ch].latex)
            if opt_val is not None:
                claimed_val = float(solution.final_answer.value)
                match = math.isclose(opt_val, claimed_val, rel_tol=0.01, abs_tol=1e-4)
                checks.append(
                    CheckResult(
                        name="choice:value_match",
                        kind="info" if match else "authoritative",
                        passed=match,
                        detail=(
                            f"Seçilen şık ({ch}: {opt_val:g}) nihai değerle ({claimed_val:g}) uyumlu."
                            if match
                            else f"Seçilen şık ({ch}) değeri ({opt_val:g}) nihai değerle ({claimed_val:g}) uyuşmuyor."
                        ),
                    )
                )

    # 4c. Option-analysis internal consistency check (never upgrades unverified to verified)
    if solution.analysis and solution.analysis.option_analyses and solution.final_answer.choice:
        ch = solution.final_answer.choice.strip().upper().rstrip(")")
        marked_correct = [
            oa.label.strip().upper().rstrip(")")
            for oa in solution.analysis.option_analyses
            if oa.verdict == "correct"
        ]
        if marked_correct:
            consistent = len(marked_correct) == 1 and marked_correct[0] == ch
            checks.append(
                CheckResult(
                    name="analysis:option_consistency",
                    kind="info" if consistent else "authoritative",
                    passed=consistent,
                    detail=(
                        f"Şık analizi nihai şıkla ({ch}) tutarlı."
                        if consistent
                        else f"Şık analizinde doğru işaretlenen şık(lar) ({marked_correct}) nihai şık ({ch}) ile çelişiyor."
                    ),
                )
            )

    # 5. Aggregate status using the strict verification truth table
    auth = [c for c in checks if c.kind == "authoritative"]
    weak = [c for c in checks if c.kind == "weak"]
    auth_failed = [c for c in auth if c.passed is False]
    auth_passed = [c for c in auth if c.passed is True]
    auth_skipped = [c for c in auth if c.passed is None]
    weak_failed = [c for c in weak if c.passed is False]
    weak_passed = [c for c in weak if c.passed is True]

    unresolved_unreadable = bool(vd and vd.unresolved_unreadable())
    unknown_visual = bool(vd and vd.visual_type == "unknown")
    dim_failed = any(c.name == "unit:dimension" and c.passed is False for c in weak)

    if auth_failed or dim_failed:
        status = "failed"
        reasons = [c.detail for c in auth_failed + [c for c in weak if c.name == "unit:dimension" and c.passed is False]]
        detail = "Bağımsız doğrulama çelişki buldu: " + "; ".join(reasons)
    elif auth_passed and not auth_skipped and not weak_failed and not unresolved_unreadable and not unknown_visual:
        status = "verified"
        detail = "Bağımsız kontroller doğruladı: " + "; ".join(c.detail for c in auth_passed)
    elif auth_passed or weak_passed:
        status = "partial"
        notes: list[str] = []
        if unknown_visual:
            notes.append("Tanımsız görsel türü olduğu için doğrulama en fazla kısmi olabilir.")
        if unresolved_unreadable:
            notes.append("Görselde okunamayan değer(ler) bulunduğu için tam doğrulama yapılamaz.")
        if auth_skipped:
            notes.append("Bazı alt kontroller çalıştırılamadı.")
        if weak_failed:
            notes.append("Zayıf kontrol uyarısı: " + "; ".join(c.detail for c in weak_failed))
        if not auth_passed and weak_passed:
            notes.append("Yalnızca birim/büyüklük/sabit kontrolleri geçti; tam bağımsız yeniden hesaplama yapılmadı.")
        detail = " ".join(notes) or "Kısmi doğrulama tamamlandı."
    else:
        status = "unverified"
        detail = "Bu soru için bağımsız sayısal veya sembolik doğrulama çalıştırılamadı."

    return Verification(
        method=", ".join(methods) if methods else "none",
        status=status,
        detail=detail,
        checks=checks,
    )
