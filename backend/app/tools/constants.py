"""Physical constants lookup and validation against authoritative CODATA/SI values."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path

_DATA_FILE = Path(__file__).resolve().parent / "data" / "constants.json"


@dataclass(frozen=True)
class Constant:
    symbol: str
    name: str
    value: float
    unit: str
    source: str


@lru_cache(maxsize=1)
def all_constants() -> dict[str, Constant]:
    items = json.loads(_DATA_FILE.read_text(encoding="utf-8"))
    return {item["symbol"]: Constant(**item) for item in items}


def get_constant(symbol: str) -> Constant | None:
    return all_constants().get(symbol)


def format_table_for_prompt() -> str:
    lines = ["Symbol | Value | Unit | Source"]
    for c in all_constants().values():
        lines.append(f"{c.symbol} | {c.value} | {c.unit} | {c.source}")
    return "\n".join(lines)


def check_constant_value(symbol: str, claimed_value: float, rel_tol: float = 0.025) -> tuple[bool, str]:
    """Allow reasonable textbook rounding (e.g. g=9.8 or 9.81, or g=10 if stated in assumptions)
    while catching fabricated constants."""
    ref = get_constant(symbol)
    if ref is None:
        return True, f"Sabit tablosunda olmayan sembol: {symbol}"
    if ref.value == 0:
        return claimed_value == 0, ""
    rel_err = abs(claimed_value - ref.value) / abs(ref.value)
    if rel_err <= rel_tol:
        return True, f"{symbol} = {claimed_value} ({ref.source}: {ref.value} {ref.unit})"
    return (
        False,
        f"{symbol} için kullanılan değer ({claimed_value}), referans değerden ({ref.value} {ref.unit}, {ref.source}) %{rel_err*100:.1f} sapıyor.",
    )
