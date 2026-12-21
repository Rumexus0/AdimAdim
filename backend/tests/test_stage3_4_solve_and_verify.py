"""Stage 3 & 4 tests: stream parser, SSE event order, mid-stream failure, constants, units, numfmt,
SymPy, chemistry/RDKit, DC MNA/Kirchhoff, force balance, and strict Verification status truth table."""
from __future__ import annotations

import json
import math

from app.pipeline.stream_parser import StepStreamParser
from app.schemas.extraction import ExtractedQuestion
from app.schemas.formal import ForceItem, FormalPart, FormalProblem, NetlistItem
from app.schemas.solution import FinalAnswer, PartAnswer, Solution, Step, Verification
from app.schemas.visual import ChemStructure, Unreadable, VisualData
from app.tools.chem import balance_equation, check_balanced, limiting_reagent, molar_mass, parse_formula, ph_strong_acid, ph_weak_acid, smiles_info
from app.tools.circuit_mna import solve_dc
from app.tools.constants import all_constants, check_constant_value, get_constant
from app.tools.numfmt import format_value, round_sig, sig_figs_of
from app.tools.units import convert_value, same_dimension
from app.verify.force_checks import is_equilibrium, net_force
from app.verify.orchestrator import verify_solution
from app.verify.sympy_checks import run_sympy_check


def _parse_sse(text: str) -> list[tuple[str, dict]]:
    events = []
    ev = None
    for line in text.splitlines():
        if line.startswith("event: "):
            ev = line[7:].strip()
        elif line.startswith("data: ") and ev:
            events.append((ev, json.loads(line[6:])))
            ev = None
    return events


def test_stream_parser_incremental_and_escaped_latex():
    payload = json.dumps(
        {
            "assumptions": ["a1"],
            "steps": [
                {"index": 1, "title": "s1", "explanation": "use {braces}", "latex": r"\frac{1}{2} + \{x\}"},
                {"index": 2, "title": "s2", "explanation": 'quote "inside"', "latex": r"x = 2"},
            ],
            "final_answer": {"latex": "2", "value": 2, "unit": "", "sig_figs": 1},
        }
    )
    parser = StepStreamParser()
    emitted = []
    # Feed 7 chars at a time to cross escapes and braces
    for i in range(0, len(payload), 7):
        emitted.extend(parser.feed(payload[i : i + 7]))
    names = [n for n, _ in emitted]
    assert names == ["assumptions", "step", "step"]
    assert emitted[1][1]["latex"] == r"\frac{1}{2} + \{x\}"


def test_sse_order_verification_before_final(client, auth_headers):
    req = {
        "question": {
            "id": "q1",
            "latex": "x^2 - 5x + 6 = 0",
            "plain_text": "x^2 - 5x + 6 = 0",
            "subject": "math",
            "confidence": 0.95,
        },
        "settings": {"mode": "detailed", "lang": "tr"},
    }
    r = client.post("/v1/solve", headers=auth_headers, json=req)
    assert r.status_code == 200
    evs = _parse_sse(r.text)
    names = [n for n, _ in evs]
    assert names[0] == "meta"
    assert "step" in names
    assert "verification" in names and "final" in names
    assert names.index("verification") < names.index("final")
    assert names[-1] == "done"
    ver = dict(evs)["verification"]
    assert ver["status"] == "verified"


def test_stream_midway_error_no_final_and_quota_refunded(client, auth_headers):
    req = {
        "question": {
            "id": "q1",
            "latex": "x^2 - 5x + 6 = 0 __mock_stream_fail__",
            "plain_text": "x^2 - 5x + 6 = 0 __mock_stream_fail__",
            "subject": "math",
            "confidence": 0.95,
        }
    }
    r = client.post("/v1/solve", headers=auth_headers, json=req)
    evs = _parse_sse(r.text)
    names = [n for n, _ in evs]
    assert "final" not in names
    assert "verification" not in names
    assert names[-1] == "error"

    # Quota was refunded so 5 valid solves still succeed
    ok_req = {
        "question": {
            "id": "q1",
            "latex": "x^2 - 5x + 6 = 0",
            "plain_text": "x^2 - 5x + 6 = 0",
            "subject": "math",
            "confidence": 0.95,
        }
    }
    for i in range(5):
        resp = client.post("/v1/solve", headers=auth_headers, json=ok_req)
        assert _parse_sse(resp.text)[-1][0] == "done", f"solve {i+1} failed unexpectedly"


def test_constants_units_and_numfmt():
    consts = all_constants()
    assert len(consts) >= 15
    assert all(c.source for c in consts.values())
    assert math.isclose(get_constant("g").value, 9.80665)
    assert check_constant_value("g", 9.81)[0] is True
    assert check_constant_value("g", 50.0)[0] is False

    assert math.isclose(convert_value(72, "km/h", "m/s"), 20.0)
    assert same_dimension("N*m", "J") is True
    assert same_dimension("m/s", "m/s^2") is False

    assert sig_figs_of("0.00450") == 3
    assert sig_figs_of("1200") == 2
    assert round_sig(1234.5, 3) == 1230.0
    assert format_value(3.14159, decimals=2, locale="tr") == "3,14"


def test_sympy_checks_and_timeout():
    ok = run_sympy_check(
        {"kind": "solve_equation", "sympy_exprs": ["x**2 - 5*x + 6 = 0"], "variables": ["x"], "claimed_value": [2.0, 3.0]},
        use_subprocess=False,
    )
    assert ok.passed is True

    bad = run_sympy_check(
        {"kind": "solve_equation", "sympy_exprs": ["x**2 - 5*x + 6 = 0"], "variables": ["x"], "claimed_value": [2.0, 4.0]},
        use_subprocess=False,
    )
    assert bad.passed is False

    integ = run_sympy_check(
        {"kind": "integral", "target_expr": "3*x**2", "wrt": "x", "claimed_latex": "x^3 + C"},
        use_subprocess=False,
    )
    assert integ.passed is True

    # Real subprocess timeout test with intentionally huge expression
    timed = run_sympy_check(
        {"kind": "evaluate", "target_expr": "factorial(5000000)", "claimed_value": 1.0},
        timeout_seconds=0.3,
        use_subprocess=True,
    )
    assert timed.passed is None


def test_chemistry_rdkit_circuit_and_forces():
    atoms, q = parse_formula("Ca(OH)2·2H2O")
    assert atoms == {"Ca": 1, "O": 4, "H": 6} and q == 0

    assert check_balanced("C3H8 + O2 -> CO2 + H2O")[0] is False
    assert balance_equation("C3H8 + O2 -> CO2 + H2O") == [1, 5, 3, 4]
    assert check_balanced("C3H8 + 5 O2 -> 3 CO2 + 4 H2O")[0] is True
    assert math.isclose(molar_mass("H2O"), 18.015, abs_tol=0.02)

    eth = smiles_info("CCO", "C2H6O")
    assert eth.valid is True and eth.formula == "C2H6O" and eth.matches_claimed is True
    assert math.isclose(eth.mol_weight, 46.07, abs_tol=0.1)
    assert smiles_info("NOT_A_SMILES").valid is False

    lim = limiting_reagent([3.0, 1.0], [2, 1], [2])
    assert lim.limiting_index == 1 and math.isclose(lim.product_moles[0], 2.0)
    assert math.isclose(ph_strong_acid(0.01), 2.0)
    assert 2.8 < ph_weak_acid(0.1, 1.8e-5) < 2.95

    # Series-parallel DC circuit: 12V -> R1=2ohm -> node2 -> (R2=6ohm || R3=3ohm) -> GND. Req = 2 + 2 = 4ohm, I(R1) = 3A
    res = solve_dc([
        NetlistItem(kind="V", name="V1", node_a="n1", node_b="0", value=12.0),
        NetlistItem(kind="R", name="R1", node_a="n1", node_b="n2", value=2.0),
        NetlistItem(kind="R", name="R2", node_a="n2", node_b="0", value=6.0),
        NetlistItem(kind="R", name="R3", node_a="n2", node_b="0", value=3.0),
    ])
    assert math.isclose(res.branch_currents["R1"], 3.0, rel_tol=1e-6)
    assert math.isclose(res.node_voltages["n2"], 6.0, rel_tol=1e-6)
    assert res.max_kcl_residual < 1e-10 and res.max_kvl_residual < 1e-10

    # Inclined plane equilibrium: 10N at 0 deg, 10N at 120 deg, 10N at 240 deg
    assert is_equilibrium([(10.0, 0.0), (10.0, 120.0), (10.0, 240.0)]) is True
    fx, fy, mag, _ = net_force([(3.0, 0.0), (4.0, 90.0)])
    assert math.isclose(mag, 5.0)


def _dummy_solution(value=5.0, unit="", claimed_status="verified") -> Solution:
    return Solution(
        topic="Test",
        steps=[Step(index=1, title="t", explanation="e", latex="x=5", rule_used="r")],
        final_answer=FinalAnswer(latex=str(value), value=value, unit=unit, sig_figs=3),
        verification=Verification(method="LLM", status=claimed_status, detail="I swear it is verified"),
    )


def test_verification_status_truth_table():
    q = ExtractedQuestion(id="q1", latex="x+2=7", plain_text="x+2=7", subject="math", confidence=0.95)

    # 1. LLM claimed "verified" with no formal check -> MUST be unverified
    v1 = verify_solution(question=q, solution=_dummy_solution(5.0, claimed_status="verified"), formal=None, use_sympy_subprocess=False)
    assert v1.status == "unverified"

    # 2. Only weak check (magnitude/dimension) -> MUST be partial, never verified
    q_phys = ExtractedQuestion(id="q1", latex="hız?", plain_text="hız?", subject="physics", confidence=0.95)
    v2 = verify_solution(question=q_phys, solution=_dummy_solution(20.0, unit="m/s"), formal=None, use_sympy_subprocess=False)
    assert v2.status == "partial"

    # 3. Unknown visual type -> capped at partial even if SymPy passes
    q_unk = ExtractedQuestion(
        id="q1", latex="x+2=7", plain_text="x+2=7", subject="math", confidence=0.9,
        visual_data=VisualData(visual_type="unknown", seen_summary="custom", confidence=0.7),
    )
    fp = FormalProblem(kind="solve_equation", checkable=True, sympy_exprs=["x + 2 = 7"], variables=["x"])
    v3 = verify_solution(question=q_unk, solution=_dummy_solution(5.0), formal=fp, use_sympy_subprocess=False)
    assert v3.status == "partial"

    # 4. Unresolved unreadable blocks verified
    q_unr = ExtractedQuestion(
        id="q1", latex="x+2=7", plain_text="x+2=7", subject="math", confidence=0.8,
        visual_data=VisualData(visual_type="geometry", unreadable=[Unreadable(id="u1", description="side a")], confidence=0.7),
    )
    v4 = verify_solution(question=q_unr, solution=_dummy_solution(5.0), formal=fp, use_sympy_subprocess=False)
    assert v4.status == "partial"

    # 5. Contradiction gives failed
    v5 = verify_solution(question=q, solution=_dummy_solution(99.0), formal=fp, use_sympy_subprocess=False)
    assert v5.status == "failed"

    # 6. Anti-tautology guard rejects formal spec smuggling the answer
    taut_fp = FormalProblem(kind="numeric_with_units", checkable=True, quantities={"ans": "42 m"}, target_expr="ans", expected_unit="m")
    v6 = verify_solution(question=q_phys, solution=_dummy_solution(42.0, unit="m"), formal=taut_fp, use_sympy_subprocess=False)
    assert v6.status != "verified"

    # 7. Multi-part with one part missing -> partial
    fp_multi = FormalProblem(
        kind="evaluate", checkable=True, target_expr="2+2",
        parts=[
            FormalPart(label="a", kind="evaluate", target_expr="2+2"),
            FormalPart(label="b", kind="evaluate", target_expr="3+3"),
        ],
    )
    sol_multi = _dummy_solution(4.0)
    sol_multi.final_answer.parts = [PartAnswer(label="a", latex="4", value=4.0)]
    v7 = verify_solution(question=q, solution=sol_multi, formal=fp_multi, use_sympy_subprocess=False)
    assert v7.status == "partial"


def test_infer_final_choice_and_never_upgrades_unverified():
    from app.pipeline.solve import infer_final_choice
    from app.schemas.extraction import Choice

    choices = [Choice(label="A", latex="v_K > v_L"), Choice(label="D", latex="v_M > v_L > v_K > v_N")]
    sol = Solution(
        topic="Sarkaç",
        steps=[Step(index=1, title="Analiz", explanation="Verilen seçenekler arasında doğru ilişki D seçeneğidir.", latex=r"v_M > v_L > v_K > v_N", rule_used="Enerji")],
        final_answer=FinalAnswer(latex=r"v_M > v_L > v_K > v_N", value=None, unit="", sig_figs=1),
    )
    inferred = infer_final_choice(choices, sol)
    assert inferred == "D"
    sol.final_answer.choice = inferred

    q = ExtractedQuestion(id="q1", latex="Sarkaç", plain_text="Sarkaç", subject="physics", confidence=0.95, choices=choices)
    ver = verify_solution(question=q, solution=sol, formal=None, use_sympy_subprocess=False)
    # Info check records choice presence, but conceptual question MUST stay unverified
    assert ver.status == "unverified"
    assert any(c.name == "choice:label_present" and c.passed is True for c in ver.checks)

    # Pure math variable "a" or "e" must NOT falsely trigger a choice letter when no choices exist
    sol_math = Solution(
        topic="Cebir",
        steps=[Step(index=1, title="Sonuç", explanation="Sabit e elde edilir.", latex="e", rule_used="Log")],
        final_answer=FinalAnswer(latex="e", value=None, unit="", sig_figs=1),
    )
    assert infer_final_choice([], sol_math) is None


def test_log_base_cancellation_and_unit_recompute_catch_wrong_answer():
    from app.verify.unit_checks import check_numeric_with_units

    # Log ratio with arbitrary base b: 6 * (log_b(400) + log_b(3200000)) / log_b(8000) == 14
    eval_wrong = run_sympy_check(
        {"kind": "evaluate", "target_expr": "6 * (log(400, b) + log(3200000, b)) / log(8000, b)", "claimed_value": 12.0},
        use_subprocess=False,
    )
    assert eval_wrong.passed is False

    eval_ok = run_sympy_check(
        {"kind": "evaluate", "target_expr": "6 * (log(400, b) + log(3200000, b)) / log(8000, b)", "claimed_value": 14.0},
        use_subprocess=False,
    )
    assert eval_ok.passed is True

    fp_units = FormalProblem(
        kind="numeric_with_units",
        checkable=True,
        quantities={"h_mid": "6 cm"},
        target_expr="h_mid * (log(400, b) + log(3200000, b)) / log(8000, b)",
        expected_unit="cm",
    )
    checks_bad = check_numeric_with_units(fp_units, FinalAnswer(latex="12", value=12.0, unit="cm", sig_figs=2))
    auth_bad = [c for c in checks_bad if c.kind == "authoritative"]
    assert auth_bad and auth_bad[0].passed is False

    checks_good = check_numeric_with_units(fp_units, FinalAnswer(latex="14", value=14.0, unit="cm", sig_figs=2))
    auth_good = [c for c in checks_good if c.kind == "authoritative"]
    assert auth_good and auth_good[0].passed is True


def test_system_target_expr_and_higher_order_derivative_eval():
    # f(x) = x^2(ax+b), f(1)=1 -> a+b=1, f'(2)=2 -> 12a+4b=2, f''(3)=18a+2b == -2
    sys_ok = run_sympy_check(
        {
            "kind": "system",
            "sympy_exprs": ["a + b = 1", "12*a + 4*b = 2"],
            "variables": ["a", "b"],
            "target_expr": "18*a + 2*b",
            "claimed_value": -2.0,
        },
        use_subprocess=False,
    )
    assert sys_ok.passed is True

    sys_bad = run_sympy_check(
        {
            "kind": "system",
            "sympy_exprs": ["a + b = 1", "12*a + 4*b = 2"],
            "variables": ["a", "b"],
            "target_expr": "18*a + 2*b",
            "claimed_value": 4.0,
        },
        use_subprocess=False,
    )
    assert sys_bad.passed is False

    deriv_ok = run_sympy_check(
        {
            "kind": "derivative",
            "target_expr": "-x**3/4 + 5*x**2/4",
            "wrt": "x",
            "order": 2,
            "eval_point": "3",
            "claimed_value": -2.0,
        },
        use_subprocess=False,
    )
    assert deriv_ok.passed is True


def test_choice_value_match_detects_contradiction_without_upgrading():
    from app.schemas.extraction import Choice

    choices = [Choice(label="C", latex="12"), Choice(label="E", latex="14")]
    q = ExtractedQuestion(id="q1", latex="toplam kaç cm?", plain_text="toplam kaç cm?", subject="math", confidence=0.95, choices=choices)

    # Matching choice without formal check MUST remain unverified (never upgraded!)
    sol_match = Solution(
        topic="Log",
        steps=[Step(index=1, title="t", explanation="e", latex="14", rule_used="r")],
        final_answer=FinalAnswer(latex="14", value=14.0, unit="cm", sig_figs=2, choice="E"),
    )
    v_match = verify_solution(question=q, solution=sol_match, formal=None, use_sympy_subprocess=False)
    assert v_match.status == "unverified"
    assert any(c.name == "choice:value_match" and c.passed is True and c.kind == "info" for c in v_match.checks)

    # Contradicting choice (claims value 14 but picks C=12) MUST fail
    sol_bad = Solution(
        topic="Log",
        steps=[Step(index=1, title="t", explanation="e", latex="14", rule_used="r")],
        final_answer=FinalAnswer(latex="14", value=14.0, unit="cm", sig_figs=2, choice="C"),
    )
    v_bad = verify_solution(question=q, solution=sol_bad, formal=None, use_sympy_subprocess=False)
    assert v_bad.status == "failed"
    assert any(c.name == "choice:value_match" and c.passed is False and c.kind == "authoritative" for c in v_bad.checks)


def test_gemini_thinking_helpers_and_thought_tokens():
    from types import SimpleNamespace
    from app.llm.gemini import GeminiProvider, _is_quota_error, _is_thinking_unsupported
    from app.schemas.extraction import ExtractionResult

    assert _is_thinking_unsupported(Exception("400 INVALID_ARGUMENT: thinking_config is not supported")) is True
    assert _is_thinking_unsupported(Exception("503 UNAVAILABLE")) is False
    assert _is_quota_error(Exception("429 RESOURCE_EXHAUSTED")) is True
    assert _is_quota_error(Exception("503 UNAVAILABLE")) is False

    from app.schemas.formal import FormalProblem

    prov = object.__new__(GeminiProvider)
    from app.config import Settings
    prov.settings = Settings(llm_provider="mock", gemini_thinking_level="MEDIUM")
    assert prov._thinking_level_for(ExtractionResult) == "LOW"
    assert prov._thinking_level_for(FormalProblem) == "LOW"
    assert prov._thinking_level_for(Solution) == "MEDIUM"
    resp = SimpleNamespace(
        usage_metadata=SimpleNamespace(prompt_token_count=100, candidates_token_count=200, thoughts_token_count=300)
    )
    usage = prov._usage_from_resp(resp, "gemini-3.5-flash-lite")
    assert usage.input_tokens == 100
    assert usage.output_tokens == 500


def test_load_reference_image_part_security(tmp_path):
    from app.config import Settings
    from app.db.models import Upload
    from app.pipeline.solve import _load_reference_image_part
    from app.schemas.solution import SolveRequest
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.db.session import Base

    data_dir = tmp_path / "data"
    uploads = data_dir / "uploads"
    uploads.mkdir(parents=True)
    ok_file = uploads / "u1.png"
    ok_file.write_bytes(b"PNGDATA")
    outside_file = tmp_path / "secret.png"
    outside_file.write_bytes(b"SECRET")

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    Sess = sessionmaker(bind=engine)
    from datetime import datetime, timedelta, timezone
    exp = datetime.now(timezone.utc) + timedelta(hours=1)
    with Sess() as db:
        db.add(Upload(id="u1", user_id="alice", client_key="c1", sha256="a"*64, width=10, height=10, file_path=str(ok_file), expires_at=exp))
        db.add(Upload(id="u2", user_id="alice", client_key="c1", sha256="b"*64, width=10, height=10, file_path=str(outside_file), expires_at=exp))
        db.commit()

        q = ExtractedQuestion(id="q1", latex="x=1", plain_text="x=1", subject="math", confidence=0.9)
        s = Settings(data_dir=data_dir)
        assert _load_reference_image_part(db, SolveRequest(question=q, upload_id="u1"), "alice", s) is not None
        # Wrong owner rejected
        assert _load_reference_image_part(db, SolveRequest(question=q, upload_id="u1"), "bob", s) is None
        # Path outside data_dir rejected
        assert _load_reference_image_part(db, SolveRequest(question=q, upload_id="u2"), "alice", s) is None


def test_all_subjects_formalize_skip_and_analysis_consistency():
    from app.pipeline.solve import _should_skip_formalize
    from app.schemas.extraction import Choice
    from app.schemas.solution import OptionAnalysis, QuestionAnalysis, SolveRequest

    # Pure text humanities/language skip unnecessary SymPy formalize call; biology/math/visual run it
    assert _should_skip_formalize(SolveRequest(question=ExtractedQuestion(id="q1", latex="paragraf", plain_text="paragraf", subject="turkish", confidence=0.95))) is True
    assert _should_skip_formalize(SolveRequest(question=ExtractedQuestion(id="q2", latex="tarih", plain_text="tarih", subject="history", confidence=0.95))) is True
    assert _should_skip_formalize(SolveRequest(question=ExtractedQuestion(id="q3", latex="Aa x Aa", plain_text="Aa x Aa", subject="biology", confidence=0.95))) is False
    assert _should_skip_formalize(SolveRequest(question=ExtractedQuestion(id="q3b", latex="Mitokondri görevi", plain_text="Mitokondri görevi nedir?", subject="biology", confidence=0.95))) is True
    assert _should_skip_formalize(SolveRequest(question=ExtractedQuestion(id="q4", latex="2+2", plain_text="2+2", subject="math", confidence=0.95))) is False
    assert _should_skip_formalize(SolveRequest(question=ExtractedQuestion(id="q5", latex="harita", plain_text="harita", subject="turkish", confidence=0.95, visual_data=VisualData(visual_type="table")))) is False

    choices = [Choice(label="A", latex="Birinci"), Choice(label="B", latex="İkinci")]
    q = ExtractedQuestion(id="q6", latex="Hangisi çıkarılamaz?", plain_text="Hangisi çıkarılamaz?", subject="turkish", confidence=0.95, choices=choices)

    sol_ok = Solution(
        topic="Paragraf",
        analysis=QuestionAnalysis(
            question_intent="Paragraftan çıkarılamayan yargıyı bulmak",
            is_negative_stem=True,
            option_analyses=[
                OptionAnalysis(label="A", verdict="incorrect", reason="Metinde geçiyor"),
                OptionAnalysis(label="B", verdict="correct", reason="Metinde desteklenmiyor"),
            ],
        ),
        steps=[Step(index=1, title="Analiz", explanation="B şıkkı metinde yok.", rule_used="Paragraf yorumu")],
        final_answer=FinalAnswer(latex="İkinci", value=None, unit="", sig_figs=1, choice="B"),
    )
    v_ok = verify_solution(question=q, solution=sol_ok, formal=None, use_sympy_subprocess=False)
    assert v_ok.status == "unverified"
    assert any(c.name == "analysis:option_consistency" and c.passed is True and c.kind == "info" for c in v_ok.checks)

    sol_bad = sol_ok.model_copy(deep=True)
    sol_bad.final_answer.choice = "A"
    v_bad = verify_solution(question=q, solution=sol_bad, formal=None, use_sympy_subprocess=False)
    assert v_bad.status == "failed"
    assert any(c.name == "analysis:option_consistency" and c.passed is False and c.kind == "authoritative" for c in v_bad.checks)


def test_looks_english_solution_detects_math_drift():
    from app.pipeline.solve import _build_solve_system, _lang_directive, looks_english_solution
    from app.config import get_settings
    from app.schemas.solution import OptionAnalysis, QuestionAnalysis

    en_sol = Solution(
        topic="Trigonometri",
        analysis=QuestionAnalysis(
            question_intent="Calculate the value of the expression given the product values.",
            strategy="Apply the standard identity formula and substitute the given values.",
            option_analyses=[
                OptionAnalysis(label="A", verdict="incorrect", reason="The calculated value does not match the derivation."),
                OptionAnalysis(label="B", verdict="correct", reason="The calculated value matches the result of the identity."),
            ],
        ),
        steps=[
            Step(
                index=1,
                title="Identify the target expression",
                explanation="The expression is the standard expansion for the sine of a sum formula.",
                latex=r"\sin(x+y)",
                rule_used="Sum formula identity",
            )
        ],
        final_answer=FinalAnswer(latex=r"\frac{\sqrt{3}}{2}", value=None, unit="", sig_figs=3, choice="B"),
        common_mistakes=["Confusing the sine sum formula with the cosine sum formula."],
    )
    assert looks_english_solution(en_sol) is True

    tr_sol = Solution(
        topic="Trigonometri",
        analysis=QuestionAnalysis(
            question_intent="Verilen çarpım değerlerine göre toplam ifadesinin değerini hesaplamak.",
            strategy="Kosinüs toplam formülünü kullanarak $\\cos(x+y)$ değerini bulup $\\sin(x+y)$ değerine geçmek.",
            option_analyses=[
                OptionAnalysis(label="B", verdict="correct", reason="Hesaplanan değer B şıkkı ile uyumludur."),
            ],
        ),
        steps=[
            Step(
                index=1,
                title="İfadeyi düzenleme",
                explanation="Verilen ifade $\\sin(x+y)$ toplam formülünün açılımıdır. Bu nedenle önce $\\cos(x+y)$ bulunur.",
                latex=r"\sin x \cos y + \cos x \sin y = \sin(x+y)",
                rule_used="Sinüs toplam formülü",
            )
        ],
        final_answer=FinalAnswer(latex=r"\frac{\sqrt{3}}{2}", value=None, unit="", sig_figs=3, choice="B"),
        common_mistakes=["Sinüs toplam formülü ile kosinüs toplam formülünü karıştırmak."],
    )
    assert looks_english_solution(tr_sol) is False
    sys_text, _ = _build_solve_system("detailed", "tr", "", get_settings())
    assert "TÜRKÇE" in _lang_directive("tr")
    assert "TÜRKÇE" in sys_text


def test_zero_token_local_solver_handles_simple_questions_and_skips_complex():
    from app.pipeline.local_solver import try_solve_locally
    from app.schemas.extraction import Choice
    from app.schemas.solution import SolveRequest, SolveSettings

    def _req(text: str, subject: str = "math", choices: list[Choice] | None = None, vd: VisualData | None = None) -> SolveRequest:
        return SolveRequest(
            question=ExtractedQuestion(
                id="q1",
                latex=text,
                plain_text=text,
                subject=subject,  # type: ignore[arg-type]
                confidence=0.99,
                choices=choices or [],
                visual_data=vd,
            ),
            settings=SolveSettings(mode="detailed", lang="tr"),
        )

    # 1. Arithmetic & LaTeX fractions / logs / factorials
    hit_arith = try_solve_locally(_req(r"$\frac{3}{4} + \frac{5}{4} + \log_2(8) + 4!$ işleminin sonucu kaçtır?"))
    assert hit_arith is not None
    assert hit_arith[0].final_answer.value == 29.0
    assert hit_arith[0].verification.status == "verified"

    # 2. Percentage (Turkish) with multiple-choice matching
    hit_pct = try_solve_locally(
        _req("240 sayısının %15'i kaçtır?", choices=[Choice(label="A", latex="30"), Choice(label="B", latex="36")])
    )
    assert hit_pct is not None
    assert hit_pct[0].final_answer.value == 36.0
    assert hit_pct[0].final_answer.choice == "B"

    # 3. Linear / quadratic equations
    hit_eq = try_solve_locally(_req("$2x + 5 = 17$ denkleminde x kaçtır?"))
    assert hit_eq is not None and hit_eq[0].final_answer.value == 6.0

    hit_quad = try_solve_locally(_req("$x^2 - 5x + 6 = 0$ denkleminin köklerini bulunuz."))
    assert hit_quad is not None and hit_quad[0].final_answer.value == [2.0, 3.0]

    # 4. Single-variable derivative
    hit_der = try_solve_locally(_req("3x^2 - 4x + 7 fonksiyonunun türevini bulunuz."))
    assert hit_der is not None and "6" in hit_der[0].final_answer.latex

    # 5. Unit conversion
    hit_unit = try_solve_locally(_req("72 km/h kaç m/s eder?", subject="physics"))
    assert hit_unit is not None and hit_unit[0].final_answer.value == 20.0

    # 6. Chemical equation balancing
    hit_chem = try_solve_locally(_req("C3H8 + O2 -> CO2 + H2O tepkimesini denkleştiriniz.", subject="chemistry"))
    assert hit_chem is not None and hit_chem[0].final_answer.value == [1.0, 5.0, 3.0, 4.0]

    # 7. Complex / verbal / visual questions MUST return None so the full LLM pipeline handles them
    assert try_solve_locally(_req("Paragrafta yazarın asıl anlatmak istediği düşünce hangisidir?", subject="turkish")) is None
    assert try_solve_locally(
        _req(
            "a = 400, b = 8000 ve c = 3200000 sayılarını sütun grafiğinde gösteren Erhan ortadaki sütunu 6 cm çizdiğine göre diğer ikisi toplam kaç cm'dir?",
            subject="math",
        )
    ) is None
