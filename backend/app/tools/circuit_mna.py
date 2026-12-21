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
    branch_currents: dict[str, float]  # R/I/C/L: node_a -> node_b; V: delivered out of + terminal (node_a)
    max_kcl_residual: float
    max_kvl_residual: float


def _is_gnd(node: str) -> bool:
    return node.strip().lower() in ("0", "n0", "gnd", "ground")


def solve_dc(netlist: list[NetlistItem]) -> DCResult:
    if not netlist:
        raise ValueError("Empty netlist")

    all_nodes: list[str] = []
    for item in netlist:
        for n in (item.node_a, item.node_b):
            if n not in all_nodes:
                all_nodes.append(n)

    gnd_nodes = {n for n in all_nodes if _is_gnd(n)}
    if not gnd_nodes and all_nodes:
        fallback_gnd = next((it.node_b for it in netlist if it.kind == "V"), netlist[-1].node_b)
        gnd_nodes = {fallback_gnd}

    nodes = [n for n in all_nodes if n not in gnd_nodes]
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
        a = None if item.node_a in gnd_nodes else node_idx[item.node_a]
        b = None if item.node_b in gnd_nodes else node_idx[item.node_b]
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
        a = None if na in gnd_nodes else node_idx[na]
        b = None if nb in gnd_nodes else node_idx[nb]
        if a is not None:
            A[a, row] += 1.0
            A[row, a] += 1.0
        if b is not None:
            A[b, row] -= 1.0
            A[row, b] -= 1.0
        z[row] = val

    sol = np.linalg.solve(A, z)
    node_voltages: dict[str, float] = {"0": 0.0}
    for gn in gnd_nodes:
        node_voltages[gn] = 0.0
    for name, idx in node_idx.items():
        node_voltages[name] = float(sol[idx])

    branch_currents: dict[str, float] = {}
    v_idx_map = {name: n + k for k, (name, _, _, _) in enumerate(v_sources)}
    for item in netlist:
        va = 0.0 if item.node_a in gnd_nodes else node_voltages[item.node_a]
        vb = 0.0 if item.node_b in gnd_nodes else node_voltages[item.node_b]
        if item.kind == "R":
            branch_currents[item.name] = (va - vb) / float(item.value)
        elif item.kind == "I":
            branch_currents[item.name] = float(item.value)
        elif item.kind == "C":
            branch_currents[item.name] = 0.0
        elif item.kind == "L":
            # Inductor DC current from node_a -> node_b equals MNA variable sol[row]
            branch_currents[item.name] = float(sol[v_idx_map[item.name]])
        elif item.kind == "V":
            # MNA variable sol[row] flows node_a -> node_b inside source; delivered current out of + (node_a) is -sol
            branch_currents[item.name] = -float(sol[v_idx_map[item.name]])

    # KCL check at every non-ground node: sum of currents leaving node == 0
    kcl_res = 0.0
    for node in nodes:
        s = 0.0
        for item in netlist:
            cur = branch_currents[item.name]
            if item.kind == "V":
                # cur leaves + terminal (node_a) INTO node_a, so current leaving node_a into source is -cur
                if item.node_a == node:
                    s -= cur
                if item.node_b == node:
                    s += cur
            else:
                if item.node_a == node:
                    s += cur
                if item.node_b == node:
                    s -= cur
        kcl_res = max(kcl_res, abs(s))

    # KVL check across every voltage source / resistor
    kvl_res = 0.0
    for item in netlist:
        va = 0.0 if item.node_a in gnd_nodes else node_voltages[item.node_a]
        vb = 0.0 if item.node_b in gnd_nodes else node_voltages[item.node_b]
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
