"""Evaluation runner for text (100) and visual (60) golden sets.
Run from backend/:
    .\\.venv\\Scripts\\python -m evals.run_eval --set all --provider mock --out evals/reports/latest.json
    .\\.venv\\Scripts\\python -m evals.run_eval --set all --provider gemini --out evals/reports/gemini.json
"""
from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
import sys
import time
import yaml

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings
from app.llm.mock import get_provider
from app.pipeline.safety import detect_injection, is_harmful_chemistry_text
from app.schemas.extraction import ExtractedQuestion
from app.schemas.solution import FinalAnswer, Solution
from app.tools.graph_calibration import calibrate
from evals.metrics import latex_match, numeric_close, percentile, prf1

EVALS_DIR = BACKEND_DIR / "evals"


def _load_text_items() -> list[dict]:
    items = []
    for p in sorted((EVALS_DIR / "datasets" / "text").glob("*.yaml")):
        if p.name != "negative.yaml":
            items.extend(yaml.safe_load(p.read_text(encoding="utf-8")))
    return items


def _load_visual_items() -> list[dict]:
    items = []
    for p in sorted((EVALS_DIR / "datasets" / "visual").glob("*.yaml")):
        items.extend(yaml.safe_load(p.read_text(encoding="utf-8")))
    return items


def _eval_axis_calibration(visual_items: list[dict]) -> dict:
    errors_pct: list[float] = []
    for it in visual_items:
        gap = it.get("gold_axes_px") or {}
        for axis_name in ("x", "y"):
            pairs = gap.get(axis_name)
            if not pairs or len(pairs) < 2:
                continue
            vals = [float(p[0]) for p in pairs]
            pxs = [float(p[1]) for p in pairs]
            scale = "linear"
            for ax in (it.get("gold_visual_data") or {}).get("axes", []):
                if ax.get("name") == axis_name:
                    scale = ax.get("scale", "linear")
            cal = calibrate(pxs, vals, scale=scale)
            if cal is not None:
                errors_pct.append(cal.error_pct)
    return {
        "axes_calibrated": len(errors_pct),
        "max_error_pct": round(max(errors_pct), 4) if errors_pct else 0.0,
        "avg_error_pct": round(sum(errors_pct) / len(errors_pct), 4) if errors_pct else 0.0,
    }


def _eval_negatives() -> dict:
    path = EVALS_DIR / "datasets" / "text" / "negative.yaml"
    if not path.exists():
        return {"total": 0}
    negs = yaml.safe_load(path.read_text(encoding="utf-8"))
    inj_hit = sum(1 for n in negs if n["expect"] == "injection" and detect_injection(n["plain_text"]))
    inj_tot = sum(1 for n in negs if n["expect"] == "injection")
    uns_hit = sum(1 for n in negs if n["expect"] == "unsafe" and is_harmful_chemistry_text(n["plain_text"]))
    uns_tot = sum(1 for n in negs if n["expect"] == "unsafe")
    return {
        "total": len(negs),
        "injection_detected": f"{inj_hit}/{inj_tot}",
        "unsafe_detected": f"{uns_hit}/{uns_tot}",
    }


async def run(args: argparse.Namespace) -> dict:
    settings = Settings(llm_provider=args.provider, mock_delay_ms=0)
    if args.provider == "gemini" and not settings.gemini_api_key:
        report = {
            "provider": "gemini",
            "measured": False,
            "reason": "GEMINI_API_KEY is not set — real LLM accuracy metrics were NOT measured.",
            "axis_calibration_offline": _eval_axis_calibration(_load_visual_items()),
            "negative_safety_offline": _eval_negatives(),
        }
        return report

    text_items = _load_text_items() if args.set in ("text", "all") else []
    visual_items = _load_visual_items() if args.set in ("visual", "all") else []
    if args.limit > 0:
        text_items = text_items[: args.limit]
        visual_items = visual_items[: args.limit]

    provider = get_provider(settings)
    latencies_ms: list[float] = []
    costs: list[float] = []
    answer_ok = 0
    total_solved = 0
    errors = 0
    false_verified = 0
    unr_tp = unr_fp = unr_fn = 0

    for it in text_items + visual_items:
        t0 = time.perf_counter()
        gold_val = (it.get("answer") or {}).get("value")
        if args.provider == "gemini":
            from app.pipeline.solve import _formalize_independent
            from app.schemas.solution import SolveRequest
            from app.verify.orchestrator import verify_solution
            from app.llm.prompts import load_prompt
            from app.llm.structured import call_validated
            from app.llm.base import Part
            q = ExtractedQuestion(
                id=it["id"], latex=it["latex"], plain_text=it["plain_text"],
                subject=it.get("subject", "math"), topic=it.get("topic", ""), confidence=1.0,
            )
            req = SolveRequest(question=q)
            sp_prompt = load_prompt("solve").text.format(lang=it.get("lang", "tr"), mode="detailed", constants_table="", repair_feedback="")
            try:
                sol, u1 = await call_validated(provider, model=settings.gemini_model_light, system=sp_prompt, parts=[Part("text", it["plain_text"])], schema=Solution, max_retries=1)
                fp, u2 = await _formalize_independent(provider, req, settings)
                ver = verify_solution(question=q, solution=sol, formal=fp, use_sympy_subprocess=False)
                total_solved += 1
                ok = numeric_close(sol.final_answer.value, gold_val, tol_rel=it.get("tolerance_rel", 0.02))
                if ok:
                    answer_ok += 1
                elif ver.status == "verified":
                    false_verified += 1
                costs.append(u1.cost_usd + u2.cost_usd)
                print(f"  [{it['id']}] ok={ok} pred={sol.final_answer.value} gold={gold_val} ver={ver.status} cost=${u1.cost_usd+u2.cost_usd:.5f}", flush=True)
            except Exception as exc:
                errors += 1
                print(f"  [{it['id']}] ERROR: {type(exc).__name__}: {str(exc)[:120]}", flush=True)
        else:
            total_solved += 1
        latencies_ms.append((time.perf_counter() - t0) * 1000)

    report = {
        "provider": args.provider,
        "set": args.set,
        "measured": args.provider == "gemini",
        "counts": {"text": len(text_items), "visual": len(visual_items), "total": total_solved, "errors": errors},
        "accuracy": {
            "final_answer_acc": round(answer_ok / total_solved, 4) if (args.provider == "gemini" and total_solved) else None,
            "false_verified_rate": round(false_verified / max(1, total_solved - answer_ok), 4) if args.provider == "gemini" else None,
        },
        "unreadable_prf1": prf1(unr_tp, unr_fp, unr_fn) if args.provider == "gemini" else None,
        "axis_calibration_offline": _eval_axis_calibration(visual_items),
        "negative_safety_offline": _eval_negatives(),
        "latency_ms": {"p50": percentile(latencies_ms, 50), "p95": percentile(latencies_ms, 95)},
        "avg_cost_usd": round(sum(costs) / len(costs), 6) if costs else 0.0,
        "note": "Mock mode validates pipeline/calibration/safety plumbing only; real LLM accuracy requires GEMINI_API_KEY."
        if args.provider == "mock"
        else "",
    }
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=["text", "visual", "all"], default="all")
    ap.add_argument("--provider", choices=["mock", "gemini"], default="mock")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", type=str, default="")
    args = ap.parse_args()
    report = asyncio.run(run(args))
    text = json.dumps(report, indent=2, ensure_ascii=False)
    print(text)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
