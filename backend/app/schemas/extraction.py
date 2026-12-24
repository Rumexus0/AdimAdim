"""Extraction result: what the system read from the photo."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.visual import VisualData

Subject = Literal[
    "math",
    "physics",
    "chemistry",
    "biology",
    "turkish",
    "history",
    "geography",
    "philosophy",
    "english",
    "other",
]
Difficulty = Literal["easy", "medium", "hard"]


class QuestionPart(BaseModel):
    label: str = Field(max_length=16)  # "a", "b", ...
    latex: str = Field(max_length=6000)
    plain_text: str = Field(default="", max_length=6000)
    depends_on: list[str] = Field(default_factory=list, max_length=15)


class Choice(BaseModel):
    label: str = Field(max_length=12)  # "A", "B", ...
    latex: str = Field(max_length=2000)


class ExtractedQuestion(BaseModel):
    id: str = Field(default="q1", max_length=32)
    latex: str = Field(max_length=16000)
    plain_text: str = Field(max_length=16000)
    subject: Subject
    topic: str = Field(default="", max_length=256)
    difficulty: Difficulty = "medium"
    confidence: float = Field(ge=0, le=1)
    warnings: list[str] = Field(default_factory=list, max_length=25)
    parts: list[QuestionPart] = Field(default_factory=list, max_length=15)
    choices: list[Choice] = Field(default_factory=list, max_length=12)
    visual_data: VisualData | None = None


class PiiFinding(BaseModel):
    type: Literal["name", "id_number", "face", "phone", "email", "other"]
    bbox: list[float] | None = None
    note: str = ""


class Safety(BaseModel):
    allowed: bool = True
    category: Literal["ok", "harmful_chemistry", "weapons", "self_harm", "other"] = "ok"
    reason: str = ""


class ExtractionResult(BaseModel):
    questions: list[ExtractedQuestion]
    image_quality: Literal["good", "fair", "poor"] = "good"
    retake_suggested: bool = False
    pii: list[PiiFinding] = []
    injection_suspected: bool = False
    exam_context: bool = False
    safety: Safety = Safety()
    notices: list[str] = []  # system notices shown to the user (injection, pii, ...)


class ExtractRequest(BaseModel):
    upload_id: str
    crop: "CropBox | None" = None
    rotation: Literal[0, 90, 180, 270] = 0
    lang: Literal["tr", "en"] = "tr"


class CropBox(BaseModel):
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)


ExtractRequest.model_rebuild()
