"""Compare two evaluation reports and fail (exit 1) if key metrics regress past threshold.
Run: python -m evals.compare baseline.json candidate.json
"""
from __future__ import annotations

import json
import sys


def main() -> int:
    if len(sys.argv) < 3:
        print("Usage: python -m evals.compare baseline.json candidate.json")
        return 2
    base = json.loads(open(sys.argv[1], encoding="utf-8").read())
    cand = json.loads(open(sys.argv[2], encoding="utf-8").read())
    regressions: list[str] = []

    b_acc = (base.get("accuracy") or {}).get("final_answer_acc")
    c_acc = (cand.get("accuracy") or {}).get("final_answer_acc")
    if b_acc is not None and c_acc is not None and (b_acc - c_acc) > 0.02:
        regressions.append(f"final_answer_acc dropped {b_acc:.4f} -> {c_acc:.4f}")

    b_fv = (base.get("accuracy") or {}).get("false_verified_rate")
    c_fv = (cand.get("accuracy") or {}).get("false_verified_rate")
    if b_fv is not None and c_fv is not None and (c_fv - b_fv) > 0.005:
        regressions.append(f"false_verified_rate increased {b_fv:.4f} -> {c_fv:.4f}")

    b_cal = (base.get("axis_calibration_offline") or {}).get("max_error_pct")
    c_cal = (cand.get("axis_calibration_offline") or {}).get("max_error_pct")
    if b_cal is not None and c_cal is not None and c_cal > max(2.0, b_cal + 0.5):
        regressions.append(f"axis_calibration max_error_pct increased {b_cal} -> {c_cal}")

    print(f"Compared {sys.argv[1]} vs {sys.argv[2]}: {len(regressions)} regression(s)")
    for r in regressions:
        print("REGRESSION:", r)
    return 1 if regressions else 0


if __name__ == "__main__":
    raise SystemExit(main())
