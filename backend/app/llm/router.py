"""Model routing: light model for easy/formalize, strong model for hard/complex visuals."""
from __future__ import annotations

from typing import Literal

from app.config import Settings, get_settings
from app.schemas.visual import KNOWN_COMPLEX_TYPES, VisualType

TaskKind = Literal["extract", "extract_escalated", "solve", "formalize", "chat", "combined"]


def pick_model(
    task: TaskKind,
    *,
    difficulty: str = "medium",
    visual_type: VisualType | None = None,
    settings: Settings | None = None,
) -> str:
    s = settings or get_settings()
    if s.llm_provider == "mock":
        return "mock"
    if task == "formalize":
        return s.gemini_model_light
    if task == "extract":
        return s.gemini_model_light
    if task == "extract_escalated":
        return s.gemini_model_strong
    if task == "chat":
        return s.gemini_model_light
    if task in ("solve", "combined"):
        if difficulty == "hard" or (visual_type and visual_type != "none" and visual_type in KNOWN_COMPLEX_TYPES):
            return s.gemini_model_strong
        if visual_type in ("function_graph", "motion_graph", "geometry", "free_body", "incline", "titration_curve", "energy_diagram"):
            return s.gemini_model_strong
        return s.gemini_model_light
    return s.gemini_model_light


def should_escalate_extraction(confidence: float, visual_type: VisualType | None) -> bool:
    if confidence < 0.8:
        return True
    if visual_type and visual_type in KNOWN_COMPLEX_TYPES:
        return True
    return False
