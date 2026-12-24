"""Solution schema produced by the solve call. `verification` is ALWAYS overwritten by the verifier."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.extraction import CropBox, Difficulty, ExtractedQuestion

VerificationStatus = Literal["verified", "partial", "unverified", "failed"]
Mode = Literal["short", "detailed", "tutor"]


class Step(BaseModel):
    index: int
    title: str
    why: str = ""  # Plain-language intuition: why we take this step right now
    explanation: str
    latex: str = ""
    rule_used: str = ""
    hint: str = ""
    is_unit_conversion: bool = False


class PartAnswer(BaseModel):
    label: str
    latex: str
    value: float | None = None
    unit: str = ""


class FinalAnswer(BaseModel):
    latex: str
    value: float | list[float] | None = None
    unit: str = ""
    sig_figs: int = Field(default=3, ge=1, le=15)
    choice: str | None = None  # multiple choice letter
    parts: list[PartAnswer] = []


class CheckResult(BaseModel):
    name: str
    kind: Literal["authoritative", "weak", "info"]
    passed: bool | None  # None = could not run
    detail: str = ""


class Verification(BaseModel):
    method: str = ""
    status: VerificationStatus = "unverified"
    detail: str = ""
    checks: list[CheckResult] = []


class ConstantRef(BaseModel):
    symbol: str
    value: float
    unit: str = ""


class AlternativeSolution(BaseModel):
    title: str
    summary: str
    steps: list[Step] = []


class VariableCase(BaseModel):
    condition: str
    result_latex: str


class OptionAnalysis(BaseModel):
    label: str  # "A".."E"
    verdict: Literal["correct", "incorrect", "uncertain"] = "incorrect"
    reason: str = ""


class QuestionAnalysis(BaseModel):
    question_intent: str = ""  # Exact question stem / what is being asked
    is_negative_stem: bool = False  # True for "değildir / ulaşılamaz / söylenemez / yanlıştır"
    given_facts: list[str] = []  # Key premises, conditions, evidence extracted from text/visual
    core_concepts: list[str] = []  # Rules, concepts, theorems, or grammar/biology topics needed
    strategy: str = ""  # Why this solution approach is chosen
    option_analyses: list[OptionAnalysis] = []  # Per-option elimination/verification for A-E


class Solution(BaseModel):
    topic: str = ""
    difficulty: Difficulty = "medium"
    analysis: QuestionAnalysis | None = None
    assumptions: list[str] = []
    constants_used: list[ConstantRef] = []
    steps: list[Step]
    final_answer: FinalAnswer
    verification: Verification = Verification()
    key_takeaway: str = ""
    common_mistakes: list[str] = []
    similar_problem: str = ""
    alternative: AlternativeSolution | None = None
    variable_cases: list[VariableCase] = []
    fbd_svg: str | None = None


class SolveSettings(BaseModel):
    mode: Mode = "detailed"
    lang: Literal["tr", "en"] = "tr"
    decimals: int | None = Field(default=None, ge=0, le=10)
    variable_solve: bool = False
    save_history: bool = False


class SolveRequest(BaseModel):
    question: ExtractedQuestion
    settings: SolveSettings = SolveSettings()
    upload_id: str | None = None
    image_sha256: str | None = None
    crop: CropBox | None = None
    rotation: Literal[0, 90, 180, 270] = 0
    summary_confirmed: bool = False  # user confirmed "what I saw" for unknown visuals
