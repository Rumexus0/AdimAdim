"""Modified Nodal Analysis (MNA) DC circuit solver + Kirchhoff KCL/KVL verification.
Supports R, V (independent voltage source, + at node_a), I (current source from node_a to node_b),
C (open circuit in DC steady state), L (short circuit / 0V source in DC steady state)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.schemas.formal import NetlistItem


@dataclass(frozen=True)
class DCResult:
    node_voltages: dict[str, float]
    branch_currents: dict[str, float]  # positive from node_a -> node_b
    max_kcl_residual: float
    max_kvl_residual: float


def _is_gnd(node: str) -> bool:
    return node.strip().lower() in ("0", "gnd", "ground")


def solve_dc(netlist: list[NetlistItem]) -> DCResult:
    if not netlist:
        raise ValueError("Empty netlist")

    nodes: list[str] = []
    for item in netlist:
        for n in (item.node_a, item.node_b):
            if not _is_gnd(n) and n not in nodes:
                nodes.append(n)
    node_idx = {n: i for i, n in enumerate(nodes)}

    # Voltage sources + DC inductors (0V short) introduce extra current variables
    v_sources: list[tuple[str, str, str, float]] = []
    for item in netlist:
        if item.kind == "V":
            v_sources.append((item.name, item.node_a, item.node_b, float(item.value)))
        elif item.kind == "L":
            v_sources.append((item.name, item.node_a, item.node_b, 0.0))

    n = len(nodes)
    m = len(v_sources)
    size = n + m
    if size == 0:
        raise ValueError("Circuit has no non-ground nodes or sources")

    A = np.zeros((size, size), dtype=np.float64)
    z = np.zeros(size, dtype=np.float64)

    for item in netlist:
        a = None if _is_gnd(item.node_a) else node_idx[item.node_a]
        b = None if _is_gnd(item.node_b) else node_idx[item.node_b]
        if item.kind == "R":
            if item.value <= 0:
                raise ValueError(f"Resistor {item.name} must have positive resistance")
            g = 1.0 / float(item.value)
            if a is not None:
                A[a, a] += g
            if b is not None:
                A[b, b] += g
            if a is not None and b is not None:
                A[a, b] -= g
                A[b, a] -= g
        elif item.kind == "I":
            # Current from node_a -> node_b leaves a, enters b
            if a is not None:
                z[a] -= float(item.value)
            if b is not None:
                z[b] += float(item.value)
        elif item.kind == "C":
            # Open circuit in DC steady state
            pass

    for k, (_name, na, nb, val) in enumerate(v_sources):
        row = n + k
        a = None if _is_gnd(na) else node_idx[na]
        b = None if _is_gnd(nb) else node_idx[nb]
        if a is not None:
            A[a, row] += 1.0
            A[row, a] += 1.0
        if b is not None:
            A[b, row] -= 1.0
            A[row, b] -= 1.0
        z[row] = val

    sol = np.linalg.solve(A, z)
    node_voltages = {"0": 0.0}
    for name, idx in node_idx.items():
        node_voltages[name] = float(sol[idx])

    branch_currents: dict[str, float] = {}
    v_idx_map = {name: n + k for k, (name, _, _, _) in enumerate(v_sources)}
    for item in netlist:
        va = 0.0 if _is_gnd(item.node_a) else node_voltages[item.node_a]
        vb = 0.0 if _is_gnd(item.node_b) else node_voltages[item.node_b]
        if item.kind == "R":
            branch_currents[item.name] = (va - vb) / float(item.value)
        elif item.kind == "I":
            branch_currents[item.name] = float(item.value)
        elif item.kind == "C":
            branch_currents[item.name] = 0.0
        elif item.kind in ("V", "L"):
            # MNA current flows out of + terminal (node_a) into the circuit; branch a->b is -sol
            branch_currents[item.name] = float(sol[v_idx_map[item.name]])

    # KCL check at every non-ground node: sum of currents leaving node == 0
    kcl_res = 0.0
    for node in nodes:
        s = 0.0
        for item in netlist:
            cur = branch_currents[item.name]
            # For R, I, C: cur flows node_a -> node_b (leaves a, enters b)
            # For V, L: MNA variable I_k is defined as leaving node_a (positive into circuit)
            if item.node_a == node:
                s += cur
            if item.node_b == node:
                s -= cur
        kcl_res = max(kcl_res, abs(s))

    # KVL check across every voltage source / resistor
    kvl_res = 0.0
    for item in netlist:
        va = 0.0 if _is_gnd(item.node_a) else node_voltages[item.node_a]
        vb = 0.0 if _is_gnd(item.node_b) else node_voltages[item.node_b]
        if item.kind == "V":
            kvl_res = max(kvl_res, abs((va - vb) - float(item.value)))
        elif item.kind == "R":
            kvl_res = max(kvl_res, abs((va - vb) - branch_currents[item.name] * float(item.value)))

    return DCResult(
        node_voltages=node_voltages,
        branch_currents=branch_currents,
        max_kcl_residual=float(kcl_res),
        max_kvl_residual=float(kvl_res),
    )
