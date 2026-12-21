"""Independent answer sanity checker for both text (100) and visual (60) golden sets.
Run from backend/: .\\.venv\\Scripts\\python -m evals.check_answers
"""
from __future__ import annotations

from pathlib import Path
import sys
import yaml

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.schemas.extraction import ExtractedQuestion
from app.schemas.formal import FormalProblem
from app.schemas.solution import FinalAnswer, Solution, Step
from app.schemas.visual import VisualData
from app.verify.orchestrator import verify_solution

EVALS_DIR = BACKEND_DIR / "evals"


def main() -> int:
    text_files = sorted((EVALS_DIR / "datasets" / "text").glob("*.yaml"))
    visual_files = sorted((EVALS_DIR / "datasets" / "visual").glob("*.yaml"))

    checked = 0
    passed = 0
    skipped = 0
    failures: list[str] = []

    for f in text_files:
        if f.name == "negative.yaml":
            continue
        for it in yaml.safe_load(f.read_text(encoding="utf-8")):
            formal = FormalProblem.model_validate(it["formal"])
            ans = it["answer"]
            q = ExtractedQuestion(
                id=it["id"], latex=it["latex"], plain_text=it["plain_text"],
                subject=it["subject"], topic=it.get("topic", ""), confidence=1.0,
            )
            latex_ans = str(ans.get("expr") or ans.get("value") or "")
            sol = Solution(
                topic=it.get("topic", ""),
                steps=[Step(index=1, title="check", explanation="gold", latex=latex_ans, rule_used="gold")],
                final_answer=FinalAnswer(
                    latex=latex_ans,
                    value=ans.get("value"),
                    unit=ans.get("unit") or "",
                    sig_figs=4,
                    choice=ans.get("choice"),
                ),
            )
            ver = verify_solution(question=q, solution=sol, formal=formal, use_sympy_subprocess=False)
            checked += 1
            if ver.status == "verified":
                passed += 1
            elif ver.status == "failed":
                failures.append(f"{it['id']} ({f.name}): {ver.detail}")
            else:
                skipped += 1

    vis_count = 0
    for f in visual_files:
        for it in yaml.safe_load(f.read_text(encoding="utf-8")):
            VisualData.model_validate(it["gold_visual_data"])
            FormalProblem.model_validate(it["formal"])
            img = EVALS_DIR / it["image"]
            if not img.exists():
                failures.append(f"{it['id']}: missing image {it['image']}")
            vis_count += 1

    print(f"Text gold checks: total={checked}, verified={passed}, partial/unverified={skipped}, failed={len(failures)}")
    print(f"Visual gold schema+image checks: total={vis_count}")
    if failures:
        for msg in failures[:20]:
            print("FAIL:", msg)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
