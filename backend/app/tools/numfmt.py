"""Significant figures counting, rounding, and locale-aware number formatting."""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import math
import re


def sig_figs_of(num_str: str) -> int:
    """Count significant figures in a numeric literal string (e.g. '0.00450' -> 3)."""
    s = num_str.strip().lower().replace(",", ".")
    if not s:
        return 0
    if "e" in s:
        s = s.split("e", 1)[0]
    s = s.lstrip("+-")
    if not re.fullmatch(r"\d+(\.\d+)?|\.\d+", s):
        return 0
    has_dot = "." in s
    digits = s.replace(".", "")
    stripped = digits.lstrip("0")
    if not stripped:
        return 1
    if not has_dot:
        stripped = stripped.rstrip("0")
    return len(stripped)


def round_sig(value: float, sig_figs: int) -> float:
    if not math.isfinite(value) or value == 0:
        return 0.0
    n = max(1, min(15, int(sig_figs)))
    exp = math.floor(math.log10(abs(value)))
    shift = n - 1 - exp
    d = Decimal(str(value))
    quant = Decimal(f"1e{-shift}")
    return float(d.quantize(quant, rounding=ROUND_HALF_UP))


def format_value(
    value: float,
    *,
    sig_figs: int | None = None,
    decimals: int | None = None,
    locale: str = "tr",
) -> str:
    if not math.isfinite(value):
        return str(value)
    if decimals is not None:
        s = f"{value:.{decimals}f}"
    elif sig_figs is not None:
        r = round_sig(value, sig_figs)
        if abs(r) >= 1e6 or (0 < abs(r) < 1e-4):
            s = f"{r:.{max(0, sig_figs - 1)}e}"
        else:
            s = f"{r:.{sig_figs}g}"
    else:
        s = f"{value:g}"
    if locale == "tr":
        s = s.replace(".", ",")
    return s
