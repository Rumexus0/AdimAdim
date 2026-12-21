"""Unit parsing, dimensional consistency and conversion via pint."""
from __future__ import annotations

import re

import pint

ureg = pint.UnitRegistry()
Q_ = ureg.Quantity

_UNIT_REPLACEMENTS = [
    ("Ω", "ohm"),
    ("Ω", "ohm"),
    ("µ", "micro"),
    ("μ", "micro"),
    ("°C", "degC"),
    ("°", "deg"),
    ("²", "**2"),
    ("³", "**3"),
    ("·", "*"),
    ("×", "*"),
    ("m/sn", "m/s"),
    ("sn", "s"),
    ("sa", "hour"),
    ("dk", "minute"),
    ("lt", "L"),
]


def normalize_unit_str(unit: str) -> str:
    s = (unit or "").strip()
    if not s or s.lower() in ("dimensionless", "birimsiz", "-", "1"):
        return ""
    s = re.sub(r"\\text\{([^}]*)\}", r"\1", s)
    s = s.replace("\\Omega", "ohm").replace("\\mu", "micro").replace("\\cdot", "*")
    s = s.replace("^", "**")
    for src, dst in _UNIT_REPLACEMENTS:
        s = s.replace(src, dst)
    return s.strip()


def parse_unit(unit: str) -> pint.Unit:
    norm = normalize_unit_str(unit)
    if not norm:
        return ureg.dimensionless
    return ureg.Unit(norm)


def parse_quantity(expr: str) -> pint.Quantity:
    norm = normalize_unit_str(expr)
    return ureg.Quantity(norm)


def same_dimension(unit_a: str, unit_b: str) -> bool:
    ua = parse_unit(unit_a)
    ub = parse_unit(unit_b)
    return ua.dimensionality == ub.dimensionality


def convert_value(value: float, from_unit: str, to_unit: str) -> float:
    q = Q_(value, parse_unit(from_unit))
    return float(q.to(parse_unit(to_unit)).magnitude)
