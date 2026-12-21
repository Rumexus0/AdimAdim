"""Structured 'visual data' object produced before solving (spec 1B)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

VisualType = Literal[
    "none", "function_graph", "motion_graph", "statistics_chart", "titration_curve",
    "energy_diagram", "geometry", "free_body", "incline", "lever", "circuit", "optics",
    "magnetic_field", "lewis", "molecular_structure", "orbital_diagram", "mechanism",
    "periodic_table", "table", "unknown",
]

KNOWN_COMPLEX_TYPES = {"circuit", "mechanism", "unknown", "optics", "magnetic_field", "orbital_diagram"}


class Confident(BaseModel):
    id: str = ""
    confidence: float = Field(default=0.5, ge=0, le=1)
    bbox: list[float] | None = Field(default=None, description="normalized [x0,y0,x1,y1] in 0-1")


class Tick(BaseModel):
    value: float
    pixel: float | None = None  # filled by OpenCV (absolute px along axis)
    label_bbox: list[float] | None = None  # normalized


class Calibration(BaseModel):
    a: float  # value = a * pixel + b (in log10 space for log scales)
    b: float
    residual: float
    ref_count: int
    error_pct: float  # residual as % of axis range
    method: str = "opencv_ticks"


class Axis(Confident):
    name: Literal["x", "y"]
    label: str = ""
    unit: str | None = None
    scale: Literal["linear", "log"] = "linear"
    min: float | None = None
    max: float | None = None
    ticks: list[Tick] = []
    calibration: Calibration | None = None


class ReadValue(Confident):
    label: str
    value: float | None = None
    uncertainty: float | None = None
    unit: str | None = None


class PointOrCurve(Confident):
    kind: Literal["point", "curve", "intersection", "bar", "box", "segment"] = "point"
    label: str = ""
    x: float | None = None
    y: float | None = None
    uncertainty_x: float | None = None
    uncertainty_y: float | None = None
    equation_guess: str | None = None
    values: list[ReadValue] = []
    source: Literal["llm", "opencv", "user"] = "llm"


class Vector(Confident):
    label: str = ""
    magnitude: float | None = None
    unit: str | None = None
    direction_deg: float | None = None  # from +x axis, counterclockwise
    direction_text: str | None = None
    application_point: str | None = None


class GeometryElement(Confident):
    kind: Literal["vertex", "side", "angle", "length", "equal_mark", "right_angle",
                  "parallel_mark", "circle", "arc", "point", "other"]
    label: str = ""
    value: float | None = None
    unit: str | None = None
    refs: list[str] = []  # e.g. ["A","B"] for side AB


class CircuitElement(Confident):
    kind: Literal["resistor", "voltage_source", "current_source", "capacitor", "inductor",
                  "wire", "switch", "ammeter", "voltmeter", "lamp", "other"]
    label: str = ""
    value: float | None = None
    unit: str | None = None
    node_a: str = ""
    node_b: str = ""  # voltage source: + at node_a


class RDKitInfo(BaseModel):
    valid: bool
    formula: str | None = None
    mol_weight: float | None = None
    formal_charge: int | None = None
    matches_claimed: bool | None = None


class ChemStructure(Confident):
    name: str = ""
    smiles: str | None = None
    formula_claimed: str | None = None
    atoms_note: str | None = None
    stereo: str | None = None
    rdkit: RDKitInfo | None = None


class DataTable(Confident):
    title: str = ""
    headers: list[str] = []
    rows: list[list[str]] = []
    units: list[str | None] = []


class Unreadable(BaseModel):
    id: str
    description: str
    location_hint: str = ""
    user_value: str | None = None  # filled by the user on the review screen


class Conflict(BaseModel):
    description: str
    text_says: str
    image_says: str
    chosen: Literal["text", "image"]
    reason: str


class VisualData(BaseModel):
    visual_type: VisualType = "none"
    seen_summary: str = ""
    axes: list[Axis] = []
    points_and_curves: list[PointOrCurve] = []
    vectors: list[Vector] = []
    geometry: list[GeometryElement] = []
    circuit: list[CircuitElement] = []
    chemistry_structures: list[ChemStructure] = []
    tables: list[DataTable] = []
    scale_reliable: bool | None = None
    unreadable: list[Unreadable] = []
    conflicts: list[Conflict] = []
    confidence: float = Field(default=0.0, ge=0, le=1)

    def unresolved_unreadable(self) -> list[Unreadable]:
        return [u for u in self.unreadable if not (u.user_value or "").strip()]
