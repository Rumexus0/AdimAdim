"""Evaluation metric definitions for text and visual golden sets."""
from __future__ import annotations

import math
import re


def normalize_latex(s: str) -> str:
    if not s:
        return ""
    s = s.lower().strip()
    s = re.sub(r"\\(?:text|mathrm|left|right|quad|qquad|,|;|:)\b", "", s)
    s = re.sub(r"[\s${}]+", "", s)
    return s


def latex_match(pred: str, gold: str) -> bool:
    return normalize_latex(pred) == normalize_latex(gold)


def numeric_close(pred: float | list[float] | None, gold: float | list[float] | None, tol_rel: float = 0.02, tol_abs: float | None = None) -> bool:
    if gold is None or pred is None:
        return False
    p_list = sorted(float(x) for x in (pred if isinstance(pred, list) else [pred]))
    g_list = sorted(float(x) for x in (gold if isinstance(gold, list) else [gold]))
    if len(p_list) != len(g_list):
        return False
    abs_t = tol_abs if tol_abs is not None else 1e-4
    return all(math.isclose(a, b, rel_tol=tol_rel, abs_tol=abs_t) for a, b in zip(p_list, g_list))


def prf1(tp: int, fp: int, fn: int) -> dict[str, float]:
    p = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    r = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = 2 * p * r / (p + r) if (p + r) > 0 else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4)}


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((pct / 100.0) * (len(s) - 1)))))
    return round(float(s[idx]), 2)
