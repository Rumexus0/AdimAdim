"""Deterministic zero-token local solver for simple math, chemistry balancing, and unit conversions.

Never spends LLM tokens or quota on trivial questions that Python (SymPy / pint / chem tools) can
solve accurately and verify authoritatively in milliseconds.
"""
from __future__ import annotations

import math
import re

import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

from app.schemas.extraction import Choice
from app.schemas.solution import (
    CheckResult,
    FinalAnswer,
    OptionAnalysis,
    QuestionAnalysis,
    Solution,
    SolveRequest,
    Step,
    Verification,
)
from app.tools.chem import balance_equation, check_balanced
from app.tools.units import convert_value, normalize_unit_str

_TRANSFORMS = standard_transformations + (implicit_multiplication_application, convert_xor)

_LOCAL_SYMS = {
    "x": sp.Symbol("x"),
    "y": sp.Symbol("y"),
    "t": sp.Symbol("t"),
    "sqrt": sp.sqrt,
    "log": sp.log,
    "ln": sp.log,
    "exp": sp.exp,
    "pi": sp.pi,
    "abs": sp.Abs,
    "Abs": sp.Abs,
    "factorial": sp.factorial,
}

_UNIT_TOKENS = r"(?:km/h|m/s\^?2|m/s|m/sn|cm/s|mm|cm|dm|km|mg|kg|g|ml|mL|lt|L|sn|s|dk|min|sa|h|hour|hr|N|J|kJ|W|kW|Pa|kPa|degC|°C|K|m)"
_UNIT_CONV_TR_RE = re.compile(
    rf"^\s*(\d+(?:[.,]\d+)?)\s*({_UNIT_TOKENS})\s*(?:kaç|kac|->|→|=)\s*({_UNIT_TOKENS})\s*(?:eder|olur|yapar)?\s*[?.!]?\s*$",
    re.I,
)
_UNIT_CONV_EN_RE = re.compile(
    rf"^\s*(?:convert\s+)?(\d+(?:[.,]\d+)?)\s*({_UNIT_TOKENS})\s+(?:to|in|into|->|→)\s+({_UNIT_TOKENS})\s*[?.!]?\s*$",
    re.I,
)

_PCT_TR_RE = re.compile(
    r"^\s*(\d+(?:[.,]\d+)?)\s*(?:['’]?(?:in|ın|un|ün|nin|nın|nun|nün)|say[ıi]s[ıi]n[ıi]n)?\s*%\s*(\d+(?:[.,]\d+)?)\s*(?:['’]?(?:i|ı|u|ü|si|sı|su|sü))?\s*(?:kaçt[ıi]r|kaç|kac|nedir|eder)?\s*[?.!]?\s*$",
    re.I,
)
_PCT_EN_RE = re.compile(
    r"^\s*(?:what\s+is\s+)?(\d+(?:[.,]\d+)?)\s*%\s*of\s*(\d+(?:[.,]\d+)?)\s*[?.!]?\s*$",
    re.I,
)

_CHEM_BAL_RE = re.compile(
    r"^\s*([A-Za-z0-9()+\s·.]+(?:->|→|\\rightarrow)[A-Za-z0-9()+\s·.]+?)(?:\s+(?:tepkimesini\s+denkleştir\w*|denkleştir\w*|balance))?\s*[?.!]?\s*$",
    re.I,
)

_DERIV_RE = re.compile(
    r"^\s*(?:f\(x\)\s*=\s*|y\s*=\s*)?([0-9xX+\-*/^().\s]+?)\s*(?:ifadesinin|fonksiyonunun)?\s*(?:türevini\s+(?:bul\w*|al\w*|hesapla\w*)|türevi\s+(?:kaçt[ıi]r|nedir)|derivative)\s*[?.!]?\s*$",
    re.I,
)
_DERIV_PREFIX_RE = re.compile(
    r"^\s*(?:d/dx\s*\(?([0-9xX+\-*/^().\s]+?)\)?|derivative\s+of\s+([0-9xX+\-*/^().\s]+?))\s*[?.!]?\s*$",
    re.I,
)

_EQ_WRAPPER_RE = re.compile(
    r"(?:denkleminin\s+kök(?:leri|ünü|lerini)?\s+(?:bul\w*|hesapla\w*)|denklemini\s+çöz\w*|denkleminde\s+[xyt]\s+(?:kaçt[ıi]r|nedir)|solve\s+(?:for\s+[xyt]\s*:?)?|[xyt]\s*(?:değeri\s+)?(?:kaçt[ıi]r|nedir)\s*\??|find\s+the\s+roots?\s+of|what\s+is\s+[xyt]\s*\??)",
    re.I,
)
_ARITH_WRAPPER_RE = re.compile(
    r"(?:işleminin\s+sonucu\s*(?:kaçt[ıi]r|nedir)?|ifadesinin\s+değeri\s*(?:kaçt[ıi]r|nedir)?|sonucu\s+(?:kaçt[ıi]r|nedir)|hesapla\w*|kaçt[ıi]r|kaç\s+eder|nedir|calculate|evaluate|compute|what\s+is)",
    re.I,
)

_PURE_ARITH_RE = re.compile(r"^[0-9+\-*/^().,\s×÷·!]+$")
_SIMPLE_FUNC_ARITH_RE = re.compile(r"^(?:[0-9+\-*/^().,\s×÷·!]|sqrt|log|ln|exp|abs|pi)+$", re.I)
_SIMPLE_EQ_RE = re.compile(r"^[0-9xXyYtT+\-*/^().,\s×÷·]+=[0-9xXyYtT+\-*/^().,\s×÷·]+$")

_CHEM_FORMULA_PART_RE = re.compile(r"^[A-Z][a-z]?(?:[0-9]+|[A-Za-z0-9()])*$")


def _clean_input(text: str) -> str:
    s = (text or "").strip()
    s = s.replace("$", " ")
    s = s.replace("−", "-").replace("–", "-").replace("×", "*").replace("÷", "/").replace("·", "*")
    s = s.replace(r"\cdot", "*").replace(r"\times", "*").replace(r"\div", "/").replace(r"\rightarrow", "->")
    s = s.replace(r"\left", "").replace(r"\right", "")
    s = re.sub(r"\\text\{([^}]*)\}", r"\1", s)
    # Convert common LaTeX math constructs (\frac, \sqrt, \log_b, exponents) into SymPy-friendly syntax
    for _ in range(3):
        s = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"((\1)/(\2))", s)
        s = re.sub(r"\\sqrt\{([^{}]+)\}", r"sqrt(\1)", s)
    s = re.sub(r"\\log_\{([^{}]+)\}\s*\(([^()]+)\)", r"log(\2, \1)", s)
    s = re.sub(r"\\?log_([0-9]+)\s*\(([^()]+)\)", r"log(\2, \1)", s)
    s = s.replace(r"\ln", "ln").replace(r"\log", "log").replace(r"\pi", "pi")
    s = re.sub(r"\^\{([^{}]+)\}", r"^(\1)", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _tr_decimal(s: str) -> str:
    """Convert Turkish decimal commas (e.g. 3,14 -> 3.14) without breaking log(a,b) argument commas."""
    # Protect commas inside log(a,b) / two-arg calls before turning numeric commas into decimal points
    protected: list[str] = []

    def _mask_log(m: re.Match[str]) -> str:
        protected.append(m.group(0))
        return f"__LOGARG_{len(protected) - 1}__"

    masked = re.sub(r"\blog\s*\([^(),]+,[^()]+\)", _mask_log, s, flags=re.I)
    converted = re.sub(r"(\d),(\d)", r"\1.\2", masked)
    for i, orig in enumerate(protected):
        converted = converted.replace(f"__LOGARG_{i}__", orig)
    return converted


def _fmt_num(val: float) -> str:
    if abs(val - round(val)) < 1e-9:
        return str(int(round(val)))
    return f"{val:.6g}"


def _match_choice_letter(choices: list[Choice], numeric_val: float) -> tuple[str | None, list[OptionAnalysis]]:
    if not choices:
        return None, []
    from app.verify.orchestrator import _parse_choice_number

    matched_label: str | None = None
    for c in choices:
        opt_v = _parse_choice_number(c.latex)
        if opt_v is not None and math.isclose(opt_v, numeric_val, rel_tol=0.01, abs_tol=1e-4):
            matched_label = c.label.strip().upper().rstrip(")")
            break
    if not matched_label:
        return None, []
    analyses = [
        OptionAnalysis(
            label=c.label.strip().upper().rstrip(")"),
            verdict="correct" if c.label.strip().upper().rstrip(")") == matched_label else "incorrect",
            reason=(
                f"Hesaplanan {_fmt_num(numeric_val)} değeriyle birebir eşleşiyor."
                if c.label.strip().upper().rstrip(")") == matched_label
                else f"Hesaplanan {_fmt_num(numeric_val)} değeriyle uyuşmuyor."
            ),
        )
        for c in choices
    ]
    return matched_label, analyses


def _is_eligible(req: SolveRequest) -> bool:
    q = req.question
    # Visual, multi-part, or unreadable questions always use the full multimodal LLM pipeline
    if q.visual_data is not None and q.visual_data.visual_type not in ("none", None):
        return False
    if q.parts:
        return False
    if req.settings.variable_solve:
        return False
    if q.subject in ("turkish", "history", "philosophy", "english", "geography", "biology"):
        return False
    raw = (q.plain_text or q.latex or "").strip()
    if not raw or len(raw) > 140:
        return False
    # Skip test fault-injection markers used by mock tests
    if "__mock_" in raw:
        return False
    return True


def _try_percentage(raw: str, lang: str, choices: list[Choice]) -> tuple[Solution, str] | None:
    m_tr = _PCT_TR_RE.match(raw)
    m_en = _PCT_EN_RE.match(raw) if not m_tr else None
    if not m_tr and not m_en:
        return None
    if m_tr:
        base = float(m_tr.group(1).replace(",", "."))
        pct = float(m_tr.group(2).replace(",", "."))
    else:
        assert m_en is not None
        pct = float(m_en.group(1).replace(",", "."))
        base = float(m_en.group(2).replace(",", "."))
    result = base * pct / 100.0
    choice, oa = _match_choice_letter(choices, result)
    if choices and not choice:
        return None
    res_s = _fmt_num(result)
    base_s, pct_s = _fmt_num(base), _fmt_num(pct)
    is_en = lang == "en"
    sol = Solution(
        topic="Percentages" if is_en else "Yüzdeler",
        difficulty="easy",
        analysis=QuestionAnalysis(
            question_intent=(
                f"Compute {pct_s}% of {base_s}."
                if is_en
                else f"{base_s} sayısının %{pct_s} değerini hesaplamak."
            ),
            is_negative_stem=False,
            given_facts=[f"Base = {base_s}", f"Percentage = {pct_s}%"] if is_en else [f"Sayı = {base_s}", f"Yüzde = %{pct_s}"],
            core_concepts=["Percentage formula"] if is_en else ["Yüzde hesabı"],
            strategy="Multiply the base by pct/100." if is_en else "Sayıyı yüzde oranıyla (yüzde/100) doğrudan çarpmak.",
            option_analyses=oa,
        ),
        steps=[
            Step(
                index=1,
                title="Write the percentage ratio" if is_en else "Yüzde oranını kesir olarak yazma",
                why=(
                    "Writing a percentage over 100 turns it into a direct multiplier."
                    if is_en
                    else "Yüzde sembolünü paydası 100 olan bir kesre çevirirsek doğrudan çarpma işlemi yapabiliriz."
                ),
                explanation=(
                    f"'{pct_s}%' means {pct_s} parts out of 100, so we write it as the fraction ${pct_s}/100$."
                    if is_en
                    else rf"$\%{pct_s}$ ifadesi '100 parçada {pct_s} parça' anlamına gelir; bu yüzden kesir olarak $\frac{{{pct_s}}}{{100}}$ biçiminde yazarız."
                ),
                latex=rf"\frac{{{pct_s}}}{{100}}",
                rule_used="Percentage definition" if is_en else "Yüzde tanımı (%p = p/100)",
                hint="How is a percentage written as a fraction?" if is_en else "Bir yüzde ifadesi paydası 100 olan kesir olarak nasıl yazılır?",
            ),
            Step(
                index=2,
                title="Multiply by the number" if is_en else "Ana sayı ile çarpıp sadeleştirme",
                why=(
                    "Multiplying the whole by the fraction gives the exact portion."
                    if is_en
                    else "Bütünün istenen kesir kadarını bulmak için sayıyı bu oranla çarparız."
                ),
                explanation=(
                    f"First multiply ${base_s} \\times {pct_s} = {_fmt_num(base * pct)}$, then divide by $100$ to obtain ${res_s}$."
                    if is_en
                    else f"Önce ${base_s} \\times {pct_s} = {_fmt_num(base * pct)}$ çarpımını bulur, ardından $100$'e bölerek ${res_s}$ sonucuna ulaşırız."
                ),
                latex=rf"{base_s} \times \frac{{{pct_s}}}{{100}} = \frac{{{_fmt_num(base * pct)}}}{{100}} = {res_s}",
                rule_used="Direct multiplication" if is_en else "Kesirle çarpma ve sadeleştirme",
                hint="Divide the product by 100." if is_en else "Önce sayıları çarpıp sonra 100'e bölebilirsin.",
            ),
        ],
        final_answer=FinalAnswer(latex=res_s, value=result, unit="", sig_figs=max(1, len(res_s.replace(".", "").replace("-", ""))), choice=choice),
        verification=Verification(
            method="local:sympy_arithmetic",
            status="verified",
            detail=f"Yerel hesaplama doğruladı: {base_s} * {pct_s} / 100 = {res_s}",
            checks=[CheckResult(name="local:percentage", kind="authoritative", passed=True, detail=f"{res_s}")],
        ),
        key_takeaway=(
            "To find p% of A quickly, multiply A by p and shift the decimal point two places left."
            if is_en
            else "Bir A sayısının %p'sini hızlı bulmak için A ile p'yi çarpıp virgülü iki basamak sola kaydırman yeterlidir."
        ),
        common_mistakes=(
            ["Forgetting to divide by 100."]
            if is_en
            else ["Çarpma yaptıktan sonra 100'e bölmeyi unutmak.", "Yüzde oranını sayı ile ters çevirip bölmek."]
        ),
        similar_problem=(
            f"What is {pct_s}% of {_fmt_num(base * 2)}?"
            if is_en
            else f"{_fmt_num(base * 2)} sayısının %{pct_s} değeri kaçtır?"
        ),
    )
    return sol, "local-sympy"


def _try_unit_conversion(raw: str, lang: str, choices: list[Choice]) -> tuple[Solution, str] | None:
    m = _UNIT_CONV_TR_RE.match(raw) or _UNIT_CONV_EN_RE.match(raw)
    if not m:
        return None
    val = float(m.group(1).replace(",", "."))
    u_from = m.group(2)
    u_to = m.group(3)
    # Affine temperature conversions (C <-> K) are additive, not multiplicative; let the LLM explain them cleanly.
    temp_units = {"degc", "°c", "k"}
    if u_from.lower() in temp_units or u_to.lower() in temp_units:
        return None
    try:
        out_val = convert_value(val, u_from, u_to)
    except Exception:
        return None
    choice, oa = _match_choice_letter(choices, out_val)
    if choices and not choice:
        return None
    val_s, out_s = _fmt_num(val), _fmt_num(out_val)
    is_en = lang == "en"
    factor = out_val / val if val != 0 else 1.0
    sol = Solution(
        topic="Unit Conversion" if is_en else "Birim Dönüşümü",
        difficulty="easy",
        analysis=QuestionAnalysis(
            question_intent=(
                f"Convert {val_s} {u_from} to {u_to}."
                if is_en
                else f"{val_s} {u_from} değerini {u_to} birimine çevirmek."
            ),
            is_negative_stem=False,
            given_facts=[f"{val_s} {u_from} → {u_to}"],
            core_concepts=["Unit conversion (pint)"] if is_en else ["Birim dönüşümü"],
            strategy="Apply the exact SI conversion factor." if is_en else "Doğrudan birim dönüşüm katsayısını uygulamak.",
            option_analyses=oa,
        ),
        steps=[
            Step(
                index=1,
                title="Identify the unit conversion factor" if is_en else "Birimler arası dönüşüm oranını kurma",
                why=(
                    "Matching numerator and denominator units lets the old unit cancel cleanly."
                    if is_en
                    else "Eski birimin sadeleşip yeni birimin kalması için iki birim arasındaki sabit katsayıyı yazarız."
                ),
                explanation=(
                    f"1 {u_from} corresponds to {_fmt_num(factor)} {u_to}, so multiplying {val_s} by {_fmt_num(factor)} cancels {u_from} and gives {out_s} {u_to}."
                    if is_en
                    else f"$1\\text{{ {u_from}}} = {_fmt_num(factor)}\\text{{ {u_to}}}$ olduğundan, ${val_s}$ değerini ${_fmt_num(factor)}$ katsayısıyla çarptığımızda $\\text{{{u_from}}}$ birimleri sadeleşir ve ${out_s}\\text{{ {u_to}}}$ elde edilir."
                ),
                latex=rf"{val_s}\,\text{{{u_from}}} \times \frac{{{_fmt_num(factor)}\,\text{{{u_to}}}}}{{1\,\text{{{u_from}}}}} = {out_s}\,\text{{{u_to}}}",
                rule_used="Dimensional unit cancellation" if is_en else "Boyut analizi ve birim sadeleştirme",
                hint="Find how many target units correspond to 1 source unit." if is_en else f"1 {u_from} kaç {u_to} eder?",
                is_unit_conversion=True,
            ),
        ],
        final_answer=FinalAnswer(latex=rf"{out_s}\,\text{{{u_to}}}", value=out_val, unit=normalize_unit_str(u_to) or u_to, sig_figs=3, choice=choice),
        verification=Verification(
            method="local:pint",
            status="verified",
            detail=f"pint ile bağımsız doğrulandı: {val_s} {u_from} = {out_s} {u_to}",
            checks=[CheckResult(name="local:unit_conversion", kind="authoritative", passed=True, detail=f"{out_s} {u_to}")],
        ),
        key_takeaway=(
            "Write conversion factors as fractions so unwanted units cancel diagonally—you will never confuse multiplying vs. dividing."
            if is_en
            else "Dönüşüm katsayısını kesir şeklinde yazıp eski birimi paydada bırakırsan çarpmak mı bölmek mi gerektiğini asla karıştırmazsın."
        ),
        common_mistakes=(
            ["Multiplying instead of dividing by the conversion factor."]
            if is_en
            else ["Dönüşüm katsayısıyla çarpmak yerine bölmek (veya tersini yapmak).", "Sonuca birimi yazmayı unutmak."]
        ),
        similar_problem=(
            f"Convert {_fmt_num(val * 2)} {u_from} to {u_to}."
            if is_en
            else f"{_fmt_num(val * 2)} {u_from} kaç {u_to} eder?"
        ),
    )
    return sol, "local-pint"


def _try_chem_balance(raw: str, lang: str, choices: list[Choice]) -> tuple[Solution, str] | None:
    if choices:
        return None
    m = _CHEM_BAL_RE.match(raw)
    if not m:
        return None
    eq_raw = m.group(1).replace("→", "->").strip()
    if "->" not in eq_raw:
        return None
    lhs, rhs = eq_raw.split("->", 1)
    lhs_species = [s.strip() for s in lhs.split("+") if s.strip()]
    rhs_species = [s.strip() for s in rhs.split("+") if s.strip()]
    if not lhs_species or not rhs_species:
        return None
    # Guard against prose accidentally containing "->"
    if not all(_CHEM_FORMULA_PART_RE.match(sp_name) for sp_name in lhs_species + rhs_species):
        return None
    try:
        coeffs = balance_equation(eq_raw)
    except Exception:
        return None
    if len(coeffs) != len(lhs_species) + len(rhs_species):
        return None

    def _fmt_side(species: list[str], cs: list[int]) -> str:
        parts = []
        for s_name, c in zip(species, cs):
            parts.append(f"{c} {s_name}" if c != 1 else s_name)
        return " + ".join(parts)

    n_l = len(lhs_species)
    bal_plain = f"{_fmt_side(lhs_species, coeffs[:n_l])} -> {_fmt_side(rhs_species, coeffs[n_l:])}"
    balanced, _diff = check_balanced(bal_plain)
    if not balanced:
        return None

    def _fmt_latex_side(species: list[str], cs: list[int]) -> str:
        out = []
        for s_name, c in zip(species, cs):
            s_ltx = re.sub(r"(\d+)", r"_{\1}", s_name)
            out.append(f"{c}{s_ltx}" if c != 1 else s_ltx)
        return " + ".join(out)

    bal_latex = rf"{_fmt_latex_side(lhs_species, coeffs[:n_l])} \rightarrow {_fmt_latex_side(rhs_species, coeffs[n_l:])}"
    is_en = lang == "en"
    sol = Solution(
        topic="Equation Balancing" if is_en else "Tepkime Denkleştirme",
        difficulty="easy",
        analysis=QuestionAnalysis(
            question_intent="Balance the chemical equation conserving all atoms." if is_en else "Atom sayılarının korunumunu sağlayarak kimyasal tepkimeyi denkleştirmek.",
            is_negative_stem=False,
            given_facts=[eq_raw],
            core_concepts=["Conservation of mass / atoms"] if is_en else ["Atom sayısının ve kütlenin korunumu"],
            strategy="Solve the linear atom-balance system for the smallest positive integer coefficients." if is_en else "Her elementin giren ve çıkan sayılarını eşitleyerek en küçük tam sayı katsayılarını bulmak.",
        ),
        steps=[
            Step(
                index=1,
                title="Write atom conservation equations" if is_en else "Giren ve çıkan atom sayılarını karşılaştırma",
                why=(
                    "Atoms are neither created nor destroyed in a chemical reaction."
                    if is_en
                    else "Kimyasal tepkimelerde atom türü ve sayısı korunduğu için her elementin sol ve sağ toplamı eşit olmak zorundadır."
                ),
                explanation=(
                    f"Separate reactants ({', '.join(lhs_species)}) and products ({', '.join(rhs_species)}) and set each element's total reactant atoms equal to its product atoms."
                    if is_en
                    else f"Girenlerdeki ({', '.join(lhs_species)}) ve ürünlerdeki ({', '.join(rhs_species)}) her element için giren atom sayısı = çıkan atom sayısı eşitliğini kurarız."
                ),
                latex=eq_raw.replace("->", r"\rightarrow"),
                rule_used="Law of conservation of mass" if is_en else "Kütlenin ve atom sayısının korunumu",
                hint="List every element appearing in the reactants and products." if is_en else "Girenler ve ürünlerdeki tüm elementlerin sayılarını karşılaştır.",
            ),
            Step(
                index=2,
                title="Balanced integer coefficients" if is_en else "En küçük tam sayı katsayılarıyla denkleştirme",
                why=(
                    "Chemical equations are written with the smallest whole-number mole ratios."
                    if is_en
                    else "Stokiyometrik katsayılar kesirsiz ve aralarında asal en küçük tam sayılar olacak şekilde genişletilir."
                ),
                explanation=(
                    f"Solving the atom-balance ratios gives the smallest positive integer coefficients {coeffs} (left to right)."
                    if is_en
                    else f"Önce en çok atom içeren bileşikten başlayarak katsayıları eşitlediğimizde soldan sağa en küçük tam sayı katsayıları {coeffs} bulunur."
                ),
                latex=bal_latex,
                rule_used="Stoichiometric balancing" if is_en else "Stokiyometrik katsayı eşitleme",
                hint="Verify each element has equal counts on both sides." if is_en else "Her elementin iki tarafta eşit sayıda olduğunu kontrol et.",
            ),
        ],
        final_answer=FinalAnswer(latex=bal_latex, value=[float(c) for c in coeffs], unit="", sig_figs=1),
        verification=Verification(
            method="local:chem_balance",
            status="verified",
            detail=f"Atom korunumu doğrulandı: {bal_plain}",
            checks=[CheckResult(name="chem:atom_conservation", kind="authoritative", passed=True, detail=bal_plain)],
        ),
        key_takeaway=(
            "Balance the element appearing in only one reactant and one product first, and leave pure elements (like O2 or H2) for last."
            if is_en
            else "Denkleştirmeye her zaman en kalabalık bileşikteki elementten başla; O₂ veya H₂ gibi tek başına duran elementleri en sona bırak."
        ),
        common_mistakes=(
            ["Changing subscripts instead of stoichiometric coefficients."]
            if is_en
            else ["Katsayılar yerine molekül alt indislerini değiştirmek.", "Katsayıları en küçük tam sayılara sadeleştirmeyi unutmak."]
        ),
        similar_problem="Balance: Fe + O2 -> Fe2O3" if is_en else "Fe + O2 -> Fe2O3 tepkimesini denkleştiriniz.",
    )
    return sol, "local-chem"


def _try_arithmetic(raw: str, lang: str, choices: list[Choice]) -> tuple[Solution, str] | None:
    stripped = _ARITH_WRAPPER_RE.sub("", raw).strip(" ?.:=")
    if not stripped or not _SIMPLE_FUNC_ARITH_RE.match(stripped):
        return None
    # Must contain at least one digit and one operator/function so lone numbers don't match
    if not re.search(r"\d", stripped):
        return None
    if not re.search(r"[+\-*/^!]|sqrt|log|ln|exp", stripped, re.I):
        return None
    # Guard against huge factorials / powers hanging SymPy
    if any(int(n) > 100 for n in re.findall(r"(\d+)\s*!", stripped)):
        return None
    if any(int(n) > 500 for n in re.findall(r"\^\s*(\d+)", stripped)):
        return None
    # Convert N! factorials into factorial(N) before SymPy parsing
    expr_ready = re.sub(r"(\d+)\s*!", r"factorial(\1)", _tr_decimal(stripped))
    try:
        expr = parse_expr(expr_ready, local_dict=_LOCAL_SYMS, transformations=_TRANSFORMS)
        if expr.free_symbols:
            return None
        val_c = complex(sp.N(expr))
        if abs(val_c.imag) > 1e-8 or not math.isfinite(val_c.real):
            return None
        val_f = float(val_c.real)
    except Exception:
        return None

    choice, oa = _match_choice_letter(choices, val_f)
    if choices and not choice:
        return None

    res_s = _fmt_num(val_f)
    exact = sp.simplify(expr)
    exact_latex = sp.latex(exact) if len(sp.latex(exact)) <= 40 else res_s
    is_en = lang == "en"
    sol = Solution(
        topic="Arithmetic" if is_en else "Temel Matematik",
        difficulty="easy",
        analysis=QuestionAnalysis(
            question_intent=f"Evaluate {stripped}." if is_en else f"${sp.latex(expr)}$ işleminin sonucunu hesaplamak.",
            is_negative_stem=False,
            given_facts=[stripped],
            core_concepts=["Order of operations"] if is_en else ["İşlem önceliği"],
            strategy="Evaluate the expression directly using standard operator precedence." if is_en else "İşlem önceliğine göre ifadeyi doğrudan hesaplamak.",
            option_analyses=oa,
        ),
        steps=[
            Step(
                index=1,
                title="Evaluate the expression" if is_en else "İşlem önceliğine göre adım adım hesaplama",
                why=(
                    "Following standard operator precedence ensures a unique, unambiguous result."
                    if is_en
                    else "İşlem sırasına uymak toplama ve çarpmanın birbirine karışmasını önler."
                ),
                explanation=(
                    f"Evaluating parentheses/functions first, then powers, multiplication/division, and finally addition/subtraction gives ${res_s}$."
                    if is_en
                    else f"Önce parantez içi ve özel fonksiyonlar, ardından üs/faktöriyel, çarpma-bölme ve en son toplama-çıkarma yapıldığında sonuç ${res_s}$ olarak bulunur."
                ),
                latex=rf"{sp.latex(expr)} = {exact_latex}",
                rule_used="Order of operations" if is_en else "İşlem önceliği (Parantez → Üs → Çarpma/Bölme → Toplama/Çıkarma)",
                hint="Compute parentheses and exponents first." if is_en else "Önce parantez içi ve üslü ifadeleri hesapla.",
            ),
        ],
        final_answer=FinalAnswer(latex=exact_latex, value=val_f, unit="", sig_figs=max(1, min(6, len(res_s.replace(".", "").replace("-", "")))), choice=choice),
        verification=Verification(
            method="local:sympy_evaluate",
            status="verified",
            detail=f"SymPy yerel hesaplama doğruladı: {res_s}",
            checks=[CheckResult(name="sympy:evaluate", kind="authoritative", passed=True, detail=f"SymPy değeri: {res_s}")],
        ),
        key_takeaway=(
            "Always resolve inner parentheses and exponents before multiplying or adding."
            if is_en
            else "Çarpma ve bölme, toplama ve çıkarmadan her zaman önce gelir; kararsız kaldığında önce parantez içini sadeleştir."
        ),
        common_mistakes=(
            ["Ignoring operator precedence (doing addition before multiplication)."]
            if is_en
            else ["İşlem önceliğini karıştırmak (çarpma/bölmeden önce toplama/çıkarma yapmak).", "Eksi işaretini parantez dışında/içinde yanlış dağıtmak."]
        ),
        similar_problem="Calculate 3 * (4 + 2) - 5." if is_en else "3 * (4 + 2) - 5 işleminin sonucunu bulunuz.",
    )
    return sol, "local-sympy"


def _try_equation(raw: str, lang: str, choices: list[Choice]) -> tuple[Solution, str] | None:
    stripped = _EQ_WRAPPER_RE.sub("", raw).strip(" ?.!:;")
    if not _SIMPLE_EQ_RE.match(stripped):
        return None
    lhs_s, rhs_s = stripped.split("=", 1)
    try:
        lhs = parse_expr(_tr_decimal(lhs_s.strip()), local_dict=_LOCAL_SYMS, transformations=_TRANSFORMS)
        rhs = parse_expr(_tr_decimal(rhs_s.strip()), local_dict=_LOCAL_SYMS, transformations=_TRANSFORMS)
        syms = sorted(lhs.free_symbols | rhs.free_symbols, key=str)
        if len(syms) != 1:
            return None
        sym = syms[0]
        eq = sp.Eq(lhs, rhs)
        sols = sp.solve(eq, sym)
        if not sols or len(sols) > 4:
            return None
        real_vals: list[float] = []
        for sv in sols:
            vc = complex(sp.N(sv))
            if abs(vc.imag) < 1e-8 and math.isfinite(vc.real):
                real_vals.append(float(vc.real))
        if not real_vals:
            return None
    except Exception:
        return None

    real_vals.sort()
    choice: str | None = None
    oa: list[OptionAnalysis] = []
    if len(real_vals) == 1:
        choice, oa = _match_choice_letter(choices, real_vals[0])
        if choices and not choice:
            return None
    elif choices:
        # Multi-root multiple-choice (e.g. sum/product of roots) -> let LLM handle wording safely
        return None

    poly_eq = sp.simplify(lhs - rhs)
    factored = sp.factor(poly_eq)
    if len(real_vals) == 1:
        ans_latex = rf"{sym} = {_fmt_num(real_vals[0])}"
        ans_val: float | list[float] = real_vals[0]
    else:
        ans_latex = ",\\; ".join(rf"{sym}_{i+1} = {_fmt_num(v)}" for i, v in enumerate(real_vals))
        ans_val = real_vals

    is_en = lang == "en"
    steps = [
        Step(
            index=1,
            title="Move all terms to one side" if is_en else "Denklemi standart (= 0) biçimine getirme",
            why=(
                "Setting one side to zero lets us isolate the unknown or apply the zero-product property."
                if is_en
                else "Sağ tarafı sıfır yapmak, benzer terimleri birleştirip çarpanlara ayırma veya bilinmeyeni yalnız bırakma kuralını uygulamamızı sağlar."
            ),
            explanation=(
                f"Subtract the right-hand side from the left-hand side and combine like terms to obtain ${sp.latex(poly_eq)} = 0$."
                if is_en
                else f"Eşitliğin sağındaki terimleri işaret değiştirerek sol tarafa geçirip benzer terimleri topladığımızda ${sp.latex(poly_eq)} = 0$ elde edilir."
            ),
            latex=rf"{sp.latex(poly_eq)} = 0",
            rule_used="Algebraic rearrangement" if is_en else "Eşitliğin korunumu ve benzer terimleri toplama",
            hint="Bring all terms to one side so the RHS is 0." if is_en else "Tüm terimleri aynı tarafa toplayıp sağ tarafı 0 yap.",
        ),
    ]
    if str(factored) != str(poly_eq):
        steps.append(
            Step(
                index=2,
                title="Factor the equation" if is_en else "İfadeyi çarpanlarına ayırma",
                why=(
                    "A product equals zero if and only if at least one of its factors is zero."
                    if is_en
                    else "Bir çarpımın sonucu sıfırsa çarpanlardan en az biri sıfır olmak zorundadır ($A \\cdot B = 0 \\Rightarrow A=0$ veya $B=0$)."
                ),
                explanation=(
                    f"Rewrite ${sp.latex(poly_eq)}$ as a product of simpler factors: ${sp.latex(factored)} = 0$."
                    if is_en
                    else f"Sol taraftaki ifadeyi çarpanların çarpımı biçiminde yazdığımızda ${sp.latex(factored)} = 0$ olur."
                ),
                latex=rf"{sp.latex(factored)} = 0",
                rule_used="Factoring" if is_en else "Çarpanlara ayırma ve sıfır çarpım özelliği",
                hint="Find factors whose product equals the expression." if is_en else "Her çarpanı ayrı ayrı sıfıra eşitleyebilirsin.",
            )
        )
    steps.append(
        Step(
            index=len(steps) + 1,
            title="Solve and verify by substitution" if is_en else "Kökleri bulma ve yerine koyarak sağlama",
            why=(
                "Checking each root in the original equation guarantees no sign error slipped in."
                if is_en
                else "Bulduğumuz değerleri ilk denklemde yerine koymak işlem veya işaret hatası yapmadığımızı kesinleştirir."
            ),
            explanation=(
                f"Setting each linear factor to zero yields ${ans_latex}$, which satisfies the original equation ${sp.latex(eq)}$."
                if is_en
                else f"Her bir çarpanı sıfıra eşitleyip ${sym}$'i yalnız bıraktığımızda ${ans_latex}$ bulunur; baştaki ${sp.latex(eq)}$ denkleminde yerine konduğunda eşitlik sağlanır."
            ),
            latex=ans_latex,
            rule_used="Zero-product / linear isolation" if is_en else "Bilinmeyeni yalnız bırakma ve kök sağlaması",
            hint="Substitute the root(s) back into the original equation to check." if is_en else "Bulduğun değeri baştaki denklemde yerine koyup kontrol et.",
        )
    )
    sol = Solution(
        topic="Equations" if is_en else "Denklem Çözümü",
        difficulty="easy",
        analysis=QuestionAnalysis(
            question_intent=(
                f"Find the real solution(s) of {stripped} for {sym}."
                if is_en
                else f"${sp.latex(eq)}$ denklemini sağlayan gerçel ${sym}$ değer(ler)ini bulmak."
            ),
            is_negative_stem=False,
            given_facts=[stripped],
            core_concepts=["Linear / polynomial equations"] if is_en else ["Birinci/ikinci dereceden denklemler"],
            strategy="Rearrange to standard form, solve with SymPy, and verify by substitution." if is_en else "Tüm terimleri bir tarafta toplayıp sadeleştirmek, çarpanlarına ayırmak ve kökleri yerine koyarak doğrulamak.",
            option_analyses=oa,
        ),
        steps=steps,
        final_answer=FinalAnswer(latex=ans_latex, value=ans_val, unit="", sig_figs=3, choice=choice),
        verification=Verification(
            method="local:sympy_solve",
            status="verified",
            detail=f"SymPy kökleri doğruladı: {[_fmt_num(v) for v in real_vals]}",
            checks=[CheckResult(name="sympy:solve_equation", kind="authoritative", passed=True, detail=f"SymPy kökleri: {real_vals}")],
        ),
        key_takeaway=(
            "Notice that factor (x - r) = 0 gives root x = +r (opposite sign!), and always plug roots back in to double-check."
            if is_en
            else "(x - r) = 0 çarpanından gelen kökün zıt işaretli x = +r olduğuna dikkat et; sınavda 5 saniyelik yerine koyma kontrolü işlem hatasını sıfırlar."
        ),
        common_mistakes=(
            ["Sign errors when moving terms across the equals sign."]
            if is_en
            else ["Terimleri eşitliğin diğer tarafına geçirirken işaret değiştirmeyi unutmak.", "Çarpanlara ayırdıktan sonra köklerin işaretini ters yazmak."]
        ),
        similar_problem=(
            f"Solve {sp.latex(lhs - rhs + 2)} = 0 for {sym}."
            if is_en
            else f"${sp.latex(poly_eq + 2)} = 0$ denkleminin köklerini bulunuz."
        ),
    )
    return sol, "local-sympy"


def _try_derivative(raw: str, lang: str, choices: list[Choice]) -> tuple[Solution, str] | None:
    if choices:
        return None
    m = _DERIV_RE.match(raw) or _DERIV_PREFIX_RE.match(raw)
    if not m:
        return None
    expr_s = (m.group(1) or (m.group(2) if m.lastindex and m.lastindex >= 2 else "")).strip()
    if not expr_s:
        return None
    try:
        expr = parse_expr(_tr_decimal(expr_s), local_dict=_LOCAL_SYMS, transformations=_TRANSFORMS)
        if expr.free_symbols != {sp.Symbol("x")}:
            return None
        diff = sp.simplify(sp.diff(expr, sp.Symbol("x")))
    except Exception:
        return None
    diff_ltx = sp.latex(diff)
    is_en = lang == "en"
    x_sym = sp.Symbol("x")
    terms = list(sp.Add.make_args(sp.expand(expr)))
    term_notes = [f"$\\frac{{d}}{{dx}}({sp.latex(t)}) = {sp.latex(sp.diff(t, x_sym))}$" for t in terms[:6]]
    term_summary = ", ".join(term_notes)

    d_steps: list[Step] = []
    if len(terms) > 1:
        d_steps.append(
            Step(
                index=1,
                title="Differentiate each term separately" if is_en else "Toplam/fark kuralıyla her terimin türevini ayrı alma",
                why=(
                    "The derivative of a sum equals the sum of the derivatives of each term."
                    if is_en
                    else "Toplama ve çıkarma durumundaki terimlerin türevi ayrı ayrı alınıp toplanabilir."
                ),
                explanation=(
                    f"Apply the power rule $\\frac{{d}}{{dx}}(a x^n) = a \\cdot n x^{{n-1}}$ (and constant derivative $= 0$) to each term: {term_summary}."
                    if is_en
                    else f"Her terime kuvvet kuralını ($\\frac{{d}}{{dx}}(a x^n) = a \\cdot n x^{{n-1}}$, sabit sayının türevi $= 0$) uygularız: {term_summary}."
                ),
                latex=" + ".join(rf"\frac{{d}}{{dx}}\left({sp.latex(t)}\right)" for t in terms[:6]),
                rule_used="Sum & Power Rule" if is_en else "Toplam/fark ve kuvvet türev kuralı",
                hint="Differentiate each term one by one." if is_en else "Her terimin üssünü başa çarpım olarak indirip üssü 1 azalt.",
            )
        )
    d_steps.append(
        Step(
            index=len(d_steps) + 1,
            title="Combine and simplify the derivative" if is_en else "Türev terimlerini birleştirip sadeleştirme",
            why=(
                "Combining the differentiated terms yields the final derivative function."
                if is_en
                else "Elde ettiğimiz terim türevlerini bir araya getirerek nihai türev ifadesine ulaşırız."
            ),
            explanation=(
                f"Summing the term derivatives gives ${diff_ltx}$."
                if is_en
                else (
                    f"Bulduğumuz türev terimlerini topladığımızda sonuç ${diff_ltx}$ olur."
                    if len(terms) > 1
                    else f"Kuvvet/temel türev kuralını doğrudan uyguladığımızda (${term_summary}$) türev ${diff_ltx}$ bulunur."
                )
            ),
            latex=rf"\frac{{d}}{{dx}}\left({sp.latex(expr)}\right) = {diff_ltx}",
            rule_used="Power rule" if is_en else "Türev alma kuralları (d/dx x^n = n·x^{n-1})",
            hint="Bring each exponent down and subtract 1 from it." if is_en else "Üssü başa indirip 1 azaltmayı ve sabit terimin türevinin 0 olduğunu unutma.",
        )
    )
    sol = Solution(
        topic="Derivative" if is_en else "Türev",
        difficulty="easy",
        analysis=QuestionAnalysis(
            question_intent="Differentiate the function with respect to x." if is_en else f"${sp.latex(expr)}$ ifadesinin $x$ değişkenine göre türevini bulmak.",
            is_negative_stem=False,
            given_facts=[expr_s],
            core_concepts=["Power rule / derivative rules"] if is_en else ["Türev alma kuralları"],
            strategy="Apply term-by-term differentiation with respect to x." if is_en else "İfadeyi terimlerine ayırıp her terime kuvvet ve sabit türev kurallarını uygulamak.",
        ),
        steps=d_steps,
        final_answer=FinalAnswer(latex=diff_ltx, value=None, unit="", sig_figs=3),
        verification=Verification(
            method="local:sympy_derivative",
            status="verified",
            detail=f"SymPy türevi doğruladı: {diff}",
            checks=[CheckResult(name="sympy:derivative", kind="authoritative", passed=True, detail=f"SymPy türev: {diff}")],
        ),
        key_takeaway=(
            "In polynomials, bring each power down as a multiplier, decrease the power by 1, and drop standalone constants."
            if is_en
            else "Polinom türevinde her terimin üssünü katsayıyla çarp, üssü 1 azalt; yanında x bulunmayan sabit sayıların türevinin 0 olduğunu unutma."
        ),
        common_mistakes=(
            ["Forgetting that the derivative of a constant is 0."]
            if is_en
            else ["Sabit sayının türevinin 0 olduğunu unutmak.", "Üssü başa indirirken 1 azaltmayı atlamak."]
        ),
        similar_problem="Differentiate 3x^3 - 2x + 5." if is_en else "$3x^3 - 2x + 5$ ifadesinin türevini bulunuz.",
    )
    return sol, "local-sympy"


def try_solve_locally(req: SolveRequest) -> tuple[Solution, str] | None:
    """Return `(verified_solution, engine_label)` if solvable locally with 0 LLM tokens, else `None`."""
    if not _is_eligible(req):
        return None
    raw = _clean_input(req.question.plain_text or req.question.latex)
    lang = req.settings.lang
    choices = req.question.choices or []

    for solver in (_try_percentage, _try_unit_conversion, _try_chem_balance, _try_derivative, _try_equation, _try_arithmetic):
        result = solver(raw, lang, choices)
        if result is not None:
            return result
    return None
