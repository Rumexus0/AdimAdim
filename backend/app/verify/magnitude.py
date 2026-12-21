"""Physical order-of-magnitude sanity checks (weak checks)."""
from __future__ import annotations

import math

from app.schemas.solution import CheckResult, FinalAnswer
from app.tools.units import parse_unit, ureg

_C_LIGHT = 299_792_458.0


def check_magnitude(final_answer: FinalAnswer, subject: str, topic: str = "") -> CheckResult | None:
    if final_answer.value is None or isinstance(final_answer.value, list):
        return None
    v = float(final_answer.value)
    if not math.isfinite(v):
        return CheckResult(name="magnitude:finite", kind="weak", passed=False, detail="Sonuç sonlu bir sayı değil.")

    low_topic = topic.lower()
    if "olasılık" in low_topic or "probability" in low_topic:
        ok = 0.0 <= v <= 1.0 + 1e-9
        return CheckResult(
            name="magnitude:probability",
            kind="weak",
            passed=ok,
            detail="Olasılık [0, 1] aralığında" if ok else f"Olasılık [0, 1] dışında: {v}",
        )

    if "ph" in low_topic or "poh" in low_topic:
        ok = -2.0 <= v <= 16.0
        return CheckResult(
            name="magnitude:ph",
            kind="weak",
            passed=ok,
            detail="pH değeri makul aralıkta" if ok else f"pH değeri olağandışı: {v}",
        )

    if not final_answer.unit:
        return None
    try:
        u = parse_unit(final_answer.unit)
        q = ureg.Quantity(v, u)
        dim = u.dimensionality
        if dim == ureg.Unit("m/s").dimensionality:
            speed = abs(q.to("m/s").magnitude)
            ok = speed <= _C_LIGHT * 1.001
            return CheckResult(
                name="magnitude:speed_lt_c",
                kind="weak",
                passed=ok,
                detail="Hız ışık hızından küçük" if ok else f"Hız ışık hızını aşıyor ({speed:.3e} m/s)",
            )
        if dim == ureg.Unit("kg").dimensionality:
            ok = q.to("kg").magnitude > 0
            return CheckResult(
                name="magnitude:positive_mass",
                kind="weak",
                passed=ok,
                detail="Kütle pozitif" if ok else f"Kütle pozitif olmalı: {v}",
            )
        if dim == ureg.Unit("K").dimensionality and "degC" not in final_answer.unit and "°C" not in final_answer.unit:
            ok = q.to("K").magnitude >= 0
            return CheckResult(
                name="magnitude:kelvin_nonneg",
                kind="weak",
                passed=ok,
                detail="Mutlak sıcaklık >= 0 K" if ok else f"Mutlak sıcaklık negatif olamaz: {v} K",
            )
    except Exception:
        return None
    return None
