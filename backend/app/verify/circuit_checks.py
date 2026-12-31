"""DC circuit verification using independent MNA nodal solver and Kirchhoff's laws."""
from __future__ import annotations

import math
import re

from app.schemas.formal import FormalProblem, NetlistItem
from app.schemas.solution import CheckResult, FinalAnswer
from app.schemas.visual import VisualData
from app.tools.circuit_mna import solve_dc


def netlist_from_visual(visual: VisualData | None) -> list[NetlistItem]:
    if not visual or not visual.circuit:
        return []
    kind_map = {
        "resistor": "R",
        "voltage_source": "V",
        "current_source": "I",
        "capacitor": "C",
        "inductor": "L",
    }
    items: list[NetlistItem] = []
    for c in visual.circuit:
        k = kind_map.get(c.kind)
        if k and c.value is not None and c.node_a and c.node_b:
            items.append(
                NetlistItem(kind=k, name=c.label or c.id, node_a=c.node_a, node_b=c.node_b, value=float(c.value))
            )
    return items


def check_circuit(
    formal: FormalProblem,
    final_answer: FinalAnswer,
    visual: VisualData | None = None,
) -> list[CheckResult]:
    netlist = formal.netlist or netlist_from_visual(visual)
    if not netlist:
        return []
    try:
        res = solve_dc(netlist)
    except Exception as exc:
        return [CheckResult(name="circuit:mna", kind="authoritative", passed=None, detail=f"MNA çözülemedi: {exc}")]

    checks = [
        CheckResult(
            name="circuit:kirchhoff",
            kind="weak",
            passed=(res.max_kcl_residual < 1e-6 and res.max_kvl_residual < 1e-6),
            detail=f"KCL artığı={res.max_kcl_residual:.2e}, KVL artığı={res.max_kvl_residual:.2e}",
        )
    ]

    if final_answer.value is None or not formal.circuit_target:
        return checks
    if isinstance(final_answer.value, list):
        if not final_answer.value:
            return checks
        claimed = float(final_answer.value[0])
    else:
        claimed = float(final_answer.value)
    target = formal.circuit_target.strip()
    computed: float | None = None

    m_i = re.fullmatch(r"I\(([^)]+)\)", target)
    m_v = re.fullmatch(r"V\(([^,)]+)(?:,([^)]+))?\)", target)
    tol = max(formal.tolerance_rel, 0.01)
    ok: bool | None = None
    detail_note = ""

    if m_i:
        comp_name = m_i.group(1).strip()
        if comp_name in res.branch_currents:
            raw_cur = res.branch_currents[comp_name]
            comp = next((x for x in netlist if x.name == comp_name), None)
            if comp is not None and comp.kind in ("R", "L", "C") and claimed >= 0:
                # Passive two-terminal element without intrinsic polarity: compare magnitude when positive current reported
                computed = abs(raw_cur)
                ok = math.isclose(computed, claimed, rel_tol=tol, abs_tol=1e-5)
                detail_note = " (büyüklük)"
            else:
                # Polarized source or explicitly signed branch current: require matching sign!
                computed = raw_cur
                ok = math.isclose(computed, claimed, rel_tol=tol, abs_tol=1e-5)
    elif m_v:
        n1 = m_v.group(1).strip()
        n2 = (m_v.group(2) or "0").strip()
        if n1 in res.node_voltages and n2 in res.node_voltages:
            computed = res.node_voltages[n1] - res.node_voltages[n2]
            ok = math.isclose(computed, claimed, rel_tol=tol, abs_tol=1e-5)
    elif target.lower() in ("req", "r_eq") and any(x.kind == "V" for x in netlist):
        vs = next(x for x in netlist if x.kind == "V")
        cur = abs(res.branch_currents[vs.name])
        if cur > 1e-12:
            computed = abs(vs.value) / cur
            ok = claimed > 0 and math.isclose(computed, claimed, rel_tol=tol, abs_tol=1e-5)

    if computed is not None and ok is not None:
        checks.append(
            CheckResult(
                name=f"circuit:mna:{target}",
                kind="authoritative",
                passed=ok,
                detail=f"MNA {target}{detail_note} = {computed:.6g} (iddia: {claimed:.6g})",
            )
        )
    return checks
