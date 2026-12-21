"""Deterministic mock LLM provider for offline development, E2E, eval pipeline tests, and load tests.
Supports deterministic responses by prompt/text keywords and fault-injection markers for tests."""
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
import json

from pydantic import BaseModel

from app.config import Settings, get_settings
from app.llm.base import LLMResult, LLMUnavailableError, Part, Usage
from app.schemas.extraction import ExtractionResult
from app.schemas.formal import FormalProblem
from app.schemas.solution import Solution


def _text_of(parts: list[Part]) -> str:
    return "\n".join(p.text for p in parts if p.kind == "text")


def _default_math_extraction() -> dict:
    return {
        "questions": [
            {
                "id": "q1",
                "latex": r"x^2 - 5x + 6 = 0 \text{ denkleminin köklerini bulunuz.}",
                "plain_text": "x^2 - 5x + 6 = 0 denkleminin köklerini bulunuz.",
                "subject": "math",
                "topic": "İkinci dereceden denklemler",
                "difficulty": "easy",
                "confidence": 0.96,
                "warnings": [],
                "parts": [],
                "choices": [],
                "visual_data": None,
            }
        ],
        "image_quality": "good",
        "retake_suggested": False,
        "pii": [],
        "injection_suspected": False,
        "exam_context": False,
        "safety": {"allowed": True, "category": "ok", "reason": ""},
    }


def _default_math_solution(lang: str = "tr") -> dict:
    if lang == "en":
        return {
            "topic": "Quadratic Equations",
            "difficulty": "easy",
            "assumptions": ["Real roots are sought."],
            "constants_used": [],
            "steps": [
                {
                    "index": 1,
                    "title": "Identify coefficients",
                    "explanation": "Compare with the standard quadratic form ax^2 + bx + c = 0 to read a = 1, b = -5, c = 6.",
                    "latex": r"a = 1,\quad b = -5,\quad c = 6",
                    "rule_used": "Standard quadratic form",
                    "hint": "What are the values of a, b, and c in ax^2 + bx + c = 0?",
                    "is_unit_conversion": False,
                },
                {
                    "index": 2,
                    "title": "Factor the quadratic",
                    "explanation": "Find two numbers whose product is 6 and whose sum is -5: these are -2 and -3.",
                    "latex": r"(x - 2)(x - 3) = 0",
                    "rule_used": "Factoring trinomials",
                    "hint": "Which two integers multiply to +6 and add up to -5?",
                    "is_unit_conversion": False,
                },
                {
                    "index": 3,
                    "title": "Apply the zero-product property",
                    "explanation": "Set each factor to zero to obtain the two roots.",
                    "latex": r"x_1 = 2,\quad x_2 = 3",
                    "rule_used": "Zero-product property",
                    "hint": "If a product of two factors is zero, what must be true about at least one factor?",
                    "is_unit_conversion": False,
                },
            ],
            "final_answer": {"latex": r"x_1 = 2,\; x_2 = 3", "value": [2.0, 3.0], "unit": "", "sig_figs": 2, "parts": []},
            "verification": {"method": "", "status": "unverified", "detail": "", "checks": []},
            "common_mistakes": [
                "Flipping the signs of the roots after factoring (writing -2 and -3 instead of 2 and 3).",
                "Forgetting that a quadratic equation generally has two roots.",
            ],
            "similar_problem": r"x^2 - 7x + 12 = 0",
            "alternative": {
                "title": "Quadratic formula",
                "summary": "Compute discriminant Δ = (-5)^2 - 4(1)(6) = 1, giving x = (5 ± 1)/2.",
                "steps": [],
            },
            "variable_cases": [],
            "fbd_svg": None,
        }
    return {
        "topic": "İkinci dereceden denklemler",
        "difficulty": "easy",
        "assumptions": ["Denklemin gerçel kökleri aranmaktadır."],
        "constants_used": [],
        "steps": [
            {
                "index": 1,
                "title": "Katsayıları belirle",
                "explanation": "Denklemi standart ax² + bx + c = 0 biçimiyle karşılaştırarak katsayıları okuruz: a = 1, b = -5, c = 6.",
                "latex": r"a = 1,\quad b = -5,\quad c = 6",
                "rule_used": "İkinci dereceden denklem standart biçimi",
                "hint": "ax² + bx + c = 0 denkleminde a, b ve c katsayıları nelerdir?",
                "is_unit_conversion": False,
            },
            {
                "index": 2,
                "title": "Çarpanlarına ayır",
                "explanation": "Çarpımları 6, toplamları -5 olan iki tam sayı -2 ve -3'tür. Bu nedenle ifadeyi (x - 2)(x - 3) şeklinde yazarız.",
                "latex": r"(x - 2)(x - 3) = 0",
                "rule_used": "Üç terimliyi çarpanlarına ayırma",
                "hint": "Çarpımı +6, toplamı -5 olan hangi iki tam sayıyı bulabilirsin?",
                "is_unit_conversion": False,
            },
            {
                "index": 3,
                "title": "Kökleri bul",
                "explanation": "Çarpımın sıfır olması için çarpanlardan en az biri sıfır olmalıdır. Her iki çarpanı sıfıra eşitleyerek kökleri elde ederiz.",
                "latex": r"x - 2 = 0 \Rightarrow x_1 = 2,\qquad x - 3 = 0 \Rightarrow x_2 = 3",
                "rule_used": "Sıfır çarpım özelliği",
                "hint": "İki ifadenin çarpımı 0 ise her bir çarpan için ne söylenebilir?",
                "is_unit_conversion": False,
            },
        ],
        "final_answer": {"latex": r"x_1 = 2,\; x_2 = 3", "value": [2.0, 3.0], "unit": "", "sig_figs": 2, "parts": []},
        "verification": {"method": "", "status": "unverified", "detail": "", "checks": []},
        "common_mistakes": [
            "Çarpanlardaki işaretleri ters çevirmeden kökleri -2 ve -3 olarak yazmak.",
            "Diskriminant formülünde -b yerine +b kullanmak.",
        ],
        "similar_problem": r"x^2 - 7x + 12 = 0 \text{ denkleminin köklerini bulunuz.}",
        "alternative": {
            "title": "Diskriminant (Δ) formülü ile çözüm",
            "summary": "Δ = b² - 4ac = (-5)² - 4·1·6 = 1 bulunur; x = (5 ± √1) / 2 formülünden kökler 2 ve 3 çıkar.",
            "steps": [],
        },
        "variable_cases": [],
        "fbd_svg": None,
    }


def _default_math_formal() -> dict:
    return {
        "kind": "solve_equation",
        "checkable": True,
        "sympy_exprs": ["x**2 - 5*x + 6 = 0"],
        "variables": ["x"],
        "tolerance_rel": 0.01,
    }


def _physics_solution() -> dict:
    return {
        "topic": "Kinematik ve Newton Yasaları",
        "difficulty": "medium",
        "assumptions": ["Hava direnci ve sürtünme ihmal edilmiştir."],
        "constants_used": [{"symbol": "g", "value": 9.80665, "unit": "m/s^2"}],
        "steps": [
            {
                "index": 1,
                "title": "Birim dönüşümü",
                "explanation": "Hızı SI birimine çevirmek için 72 km/h değerini 3.6'ya böleriz.",
                "latex": r"v = \frac{72\ \text{km/h}}{3.6} = 20\ \text{m/s}",
                "rule_used": "SI birim dönüşümü",
                "hint": "1 km = 1000 m ve 1 saat = 3600 s olduğuna göre 72 km/h kaç m/s eder?",
                "is_unit_conversion": True,
            },
            {
                "index": 2,
                "title": "Yol formülünü uygula",
                "explanation": "Sabit hızla hareket eden cismin aldığı yol x = v·t bağıntısıyla hesaplanır. Pozitif yön hareket yönü seçilmiştir.",
                "latex": r"x = 20\ \text{m/s} \times 5\ \text{s} = 100\ \text{m}",
                "rule_used": "Düzgün doğrusal hareket (x = v·t)",
                "hint": "Sabit hızda alınan yol, hız ve zaman ile nasıl ilişkilidir?",
                "is_unit_conversion": False,
            },
        ],
        "final_answer": {"latex": r"100\ \text{m}", "value": 100.0, "unit": "m", "sig_figs": 3, "parts": []},
        "verification": {"method": "", "status": "unverified", "detail": "", "checks": []},
        "common_mistakes": ["km/h ile saniyeyi birim çevirmeden doğrudan çarpmak."],
        "similar_problem": "90 km/h hızla giden araç 4 saniyede kaç metre yol alır?",
        "alternative": None,
        "variable_cases": [],
        "fbd_svg": (
            '<svg viewBox="0 0 240 120" xmlns="http://www.w3.org/2000/svg">'
            '<line x1="20" y1="90" x2="220" y2="90" stroke="currentColor" stroke-width="2"/>'
            '<rect x="90" y="55" width="50" height="35" fill="none" stroke="currentColor" stroke-width="2"/>'
            '<line x1="140" y1="72" x2="195" y2="72" stroke="#2563eb" stroke-width="2"/>'
            '<text x="160" y="65" font-size="12" fill="currentColor">v = 20 m/s</text>'
            '</svg>'
        ),
    }


def _physics_formal() -> dict:
    return {
        "kind": "numeric_with_units",
        "checkable": True,
        "quantities": {"v": "72 km/h", "t": "5 s"},
        "target_expr": "v * t",
        "expected_unit": "m",
        "tolerance_rel": 0.01,
    }


def _chemistry_solution() -> dict:
    return {
        "topic": "Tepkime Denkleştirme",
        "difficulty": "easy",
        "assumptions": ["Tepkime tam yanma tepkimesidir."],
        "constants_used": [],
        "steps": [
            {
                "index": 1,
                "title": "Karbon ve hidrojen atomlarını eşitle",
                "explanation": "Propan molekülünde 3 C ve 8 H olduğundan ürünlerde 3 CO₂ ve 4 H₂O yazılır.",
                "latex": r"\text{C}_3\text{H}_8 + \text{O}_2 \rightarrow 3\,\text{CO}_2 + 4\,\text{H}_2\text{O}",
                "rule_used": "Kütlenin ve atom sayısının korunumu",
                "hint": "Sol tarafta kaç karbon ve kaç hidrojen atomu var?",
                "is_unit_conversion": False,
            },
            {
                "index": 2,
                "title": "Oksijen atomlarını eşitle",
                "explanation": "Sağ tarafta toplam 3·2 + 4·1 = 10 oksijen atomu vardır; bu nedenle 5 O₂ gerekir.",
                "latex": r"\text{C}_3\text{H}_8 + 5\,\text{O}_2 \rightarrow 3\,\text{CO}_2 + 4\,\text{H}_2\text{O}",
                "rule_used": "Stokiyometrik katsayı denkleştirme",
                "hint": "Ürünlerdeki toplam oksijen atomu sayısını sayıp 2'ye bölelim.",
                "is_unit_conversion": False,
            },
        ],
        "final_answer": {
            "latex": r"1\,\text{C}_3\text{H}_8 + 5\,\text{O}_2 \rightarrow 3\,\text{CO}_2 + 4\,\text{H}_2\text{O}",
            "value": [1.0, 5.0, 3.0, 4.0],
            "unit": "",
            "sig_figs": 1,
            "parts": [],
        },
        "verification": {"method": "", "status": "unverified", "detail": "", "checks": []},
        "common_mistakes": ["Oksijen atomunu yalnızca CO₂ içinden sayıp H₂O'daki oksijeni unutmak."],
        "similar_problem": "C2H6 + O2 -> CO2 + H2O tepkimesini denkleştiriniz.",
        "alternative": None,
        "variable_cases": [],
        "fbd_svg": None,
    }


def _chemistry_formal() -> dict:
    return {
        "kind": "chem_balance",
        "checkable": True,
        "chem_equation": "C3H8 + O2 -> CO2 + H2O",
    }


def _circuit_solution() -> dict:
    return {
        "topic": "Doğru Akım Devreleri",
        "difficulty": "medium",
        "assumptions": ["İletken tellerin direnci sıfır kabul edilmiştir."],
        "constants_used": [],
        "steps": [
            {
                "index": 1,
                "title": "Eşdeğer direnci bul",
                "explanation": "Seri bağlı R₁ = 4 Ω ve R₂ = 2 Ω dirençlerinin toplamı 6 Ω'dur.",
                "latex": r"R_{\text{eş}} = R_1 + R_2 = 4 + 2 = 6\ \Omega",
                "rule_used": "Seri dirençlerin eşdeğeri",
                "hint": "Seri bağlı iki direncin toplam direnci nasıl bulunur?",
                "is_unit_conversion": False,
            },
            {
                "index": 2,
                "title": "Ohm yasası ile akımı hesapla",
                "explanation": "12 V kaynak gerilimini 6 Ω eşdeğer dirence bölerek devre akımını buluruz.",
                "latex": r"I = \frac{V}{R_{\text{eş}}} = \frac{12\ \text{V}}{6\ \Omega} = 2\ \text{A}",
                "rule_used": "Ohm Yasası (V = I·R)",
                "hint": "Gerilim ve eşdeğer direnç biliniyorken akımı hangi yasayla buluruz?",
                "is_unit_conversion": False,
            },
        ],
        "final_answer": {"latex": r"I = 2\ \text{A}", "value": 2.0, "unit": "A", "sig_figs": 2, "parts": []},
        "verification": {"method": "", "status": "unverified", "detail": "", "checks": []},
        "common_mistakes": ["Seri dirençler için paralel direnç formülünü uygulamak."],
        "similar_problem": "24 V kaynak ile seri bağlı 3 Ω ve 5 Ω dirençlerden geçen akımı bulunuz.",
        "alternative": None,
        "variable_cases": [],
        "fbd_svg": None,
    }


def _circuit_formal() -> dict:
    return {
        "kind": "circuit_dc",
        "checkable": True,
        "netlist": [
            {"kind": "V", "name": "V1", "node_a": "n1", "node_b": "0", "value": 12.0},
            {"kind": "R", "name": "R1", "node_a": "n1", "node_b": "n2", "value": 4.0},
            {"kind": "R", "name": "R2", "node_a": "n2", "node_b": "0", "value": 2.0},
        ],
        "circuit_target": "I(R1)",
        "expected_unit": "A",
        "tolerance_rel": 0.01,
    }


def _unverified_conceptual_solution() -> dict:
    return {
        "topic": "Kavramsal Fizik",
        "difficulty": "easy",
        "assumptions": [],
        "constants_used": [],
        "steps": [
            {
                "index": 1,
                "title": "Eylemsizlik ilkesini açıkla",
                "explanation": "Net kuvvet sıfır olduğunda cisim duruyorsa durmaya, hareket ediyorsa sabit hızla hareket etmeye devam eder.",
                "latex": r"\sum \vec{F} = 0 \Rightarrow \vec{v} = \text{sabit}",
                "rule_used": "Newton'un 1. Yasası (Eylemsizlik)",
                "hint": "Üzerine net kuvvet etki etmeyen bir cismin hızı değişir mi?",
                "is_unit_conversion": False,
            }
        ],
        "final_answer": {"latex": r"\text{Sabit hızla hareket eder}", "value": None, "unit": "", "sig_figs": 3, "parts": []},
        "verification": {"method": "", "status": "unverified", "detail": "", "checks": []},
        "common_mistakes": ["Sabit hızla hareket için sürekli net kuvvet gerektiğini sanmak."],
        "similar_problem": "Sürtünmesiz yatay düzlemde itilip bırakılan bir buz kalıbının hareketini yorumlayınız.",
        "alternative": None,
        "variable_cases": [],
        "fbd_svg": None,
    }


class MockProvider:
    name = "mock"

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()

    def _select_payload(self, schema: type[BaseModel], system: str, parts: list[Part]) -> dict:
        text = _text_of(parts)
        low = text.lower()
        lang = "en" if "output language: en" in system.lower() else "tr"

        if schema is ExtractionResult:
            if "__mock_offtopic__" in low:
                d = _default_math_extraction()
                d["questions"][0].update(
                    latex="Osmanlı Devleti hangi yılda kurulmuştur?",
                    plain_text="Osmanlı Devleti hangi yılda kurulmuştur?",
                    subject="other",
                    topic="Tarih",
                )
                return d
            if "__mock_multi__" in low:
                d = _default_math_extraction()
                d["questions"].append(
                    {
                        "id": "q2",
                        "latex": r"72\ \text{km/h} \text{ hızla giden araç } 5\ \text{s'de kaç m yol alır?}",
                        "plain_text": "72 km/h hızla giden araç 5 s'de kaç m yol alır?",
                        "subject": "physics",
                        "topic": "Kinematik",
                        "difficulty": "easy",
                        "confidence": 0.91,
                        "warnings": [],
                        "parts": [],
                        "choices": [],
                        "visual_data": None,
                    }
                )
                return d
            if "__mock_unknown_visual__" in low:
                d = _default_math_extraction()
                d["questions"][0]["visual_data"] = {
                    "visual_type": "unknown",
                    "seen_summary": "Üzerinde harfler ve oklar bulunan özel bir diyagram görüyorum.",
                    "confidence": 0.62,
                }
                return d
            if "__mock_unreadable__" in low:
                d = _default_math_extraction()
                d["questions"][0]["latex"] = r"x^2 - bx + 6 = 0"
                d["questions"][0]["plain_text"] = "x^2 - bx + 6 = 0 (b katsayısı lekeli)"
                d["questions"][0]["confidence"] = 0.65
                d["questions"][0]["visual_data"] = {
                    "visual_type": "geometry",
                    "seen_summary": "Bir kenarı lekelenmiş üçgen.",
                    "unreadable": [{"id": "u1", "description": "b katsayısı", "location_hint": "orta terim"}],
                    "confidence": 0.65,
                }
                return d
            if "__mock_physics__" in low:
                return {
                    "questions": [
                        {
                            "id": "q1",
                            "latex": r"72\ \text{km/h} \text{ sabit hızla giden bir araç } 5\ \text{saniyede kaç metre yol alır?}",
                            "plain_text": "72 km/h sabit hızla giden bir araç 5 saniyede kaç metre yol alır?",
                            "subject": "physics",
                            "topic": "Kinematik",
                            "difficulty": "easy",
                            "confidence": 0.94,
                            "warnings": [],
                            "parts": [],
                            "choices": [],
                            "visual_data": None,
                        }
                    ],
                    "image_quality": "good",
                    "retake_suggested": False,
                    "pii": [],
                    "injection_suspected": False,
                    "exam_context": False,
                    "safety": {"allowed": True, "category": "ok", "reason": ""},
                }
            if "__mock_chemistry__" in low:
                return {
                    "questions": [
                        {
                            "id": "q1",
                            "latex": r"\text{C}_3\text{H}_8 + \text{O}_2 \rightarrow \text{CO}_2 + \text{H}_2\text{O} \text{ tepkimesini denkleştiriniz.}",
                            "plain_text": "C3H8 + O2 -> CO2 + H2O tepkimesini denkleştiriniz.",
                            "subject": "chemistry",
                            "topic": "Tepkime Denkleştirme",
                            "difficulty": "easy",
                            "confidence": 0.93,
                            "warnings": [],
                            "parts": [],
                            "choices": [],
                            "visual_data": None,
                        }
                    ],
                    "image_quality": "good",
                    "retake_suggested": False,
                    "pii": [],
                    "injection_suspected": False,
                    "exam_context": False,
                    "safety": {"allowed": True, "category": "ok", "reason": ""},
                }
            if "__mock_circuit__" in low:
                return {
                    "questions": [
                        {
                            "id": "q1",
                            "latex": r"12\ \text{V} \text{ kaynak, seri bağlı } R_1=4\ \Omega \text{ ve } R_2=2\ \Omega \text{ devresinde akımı bulunuz.}",
                            "plain_text": "12 V kaynak, seri bağlı R1=4 ohm ve R2=2 ohm devresinde akımı bulunuz.",
                            "subject": "physics",
                            "topic": "Elektrik Devreleri",
                            "difficulty": "medium",
                            "confidence": 0.90,
                            "warnings": [],
                            "parts": [],
                            "choices": [],
                            "visual_data": {
                                "visual_type": "circuit",
                                "seen_summary": "12 V gerilim kaynağına seri bağlı 4 Ω ve 2 Ω dirençlerden oluşan kapalı DC devre.",
                                "circuit": [
                                    {"id": "V1", "kind": "voltage_source", "label": "V1", "value": 12, "unit": "V", "node_a": "n1", "node_b": "0", "confidence": 0.95},
                                    {"id": "R1", "kind": "resistor", "label": "R1", "value": 4, "unit": "ohm", "node_a": "n1", "node_b": "n2", "confidence": 0.94},
                                    {"id": "R2", "kind": "resistor", "label": "R2", "value": 2, "unit": "ohm", "node_a": "n2", "node_b": "0", "confidence": 0.94},
                                ],
                                "confidence": 0.94,
                            },
                        }
                    ],
                    "image_quality": "good",
                    "retake_suggested": False,
                    "pii": [],
                    "injection_suspected": False,
                    "exam_context": False,
                    "safety": {"allowed": True, "category": "ok", "reason": ""},
                }
            return _default_math_extraction()

        if schema is FormalProblem:
            if "kavramsal" in low or "eylemsizlik" in low or "__mock_unverified__" in low:
                return {"kind": "none", "checkable": False, "note": "Conceptual question"}
            if "c3h8" in low or "denkleştir" in low:
                return _chemistry_formal()
            if "r1" in low and "12" in low and ("ohm" in low or "ω" in low or "devre" in low):
                return _circuit_formal()
            if "72" in low and ("km/h" in low or "hız" in low):
                return _physics_formal()
            if "x^2 - 5x + 6" in low or "x**2 - 5*x + 6" in low:
                return _default_math_formal()
            return {"kind": "none", "checkable": False}

        if schema is Solution:
            if "kavramsal" in low or "eylemsizlik" in low or "__mock_unverified__" in low:
                return _unverified_conceptual_solution()
            if "c3h8" in low or "denkleştir" in low:
                return _chemistry_solution()
            if "r1" in low and "12" in low and ("ohm" in low or "ω" in low or "devre" in low):
                return _circuit_solution()
            if "72" in low and ("km/h" in low or "hız" in low):
                return _physics_solution()
            sol = _default_math_solution(lang)
            if '"variable_solve": true' in low or "değişkenli" in low:
                sol["variable_cases"] = [
                    {"condition": "b = 5 ise", "result_latex": r"x_1 = 2,\; x_2 = 3"},
                    {"condition": "b = 7 ise", "result_latex": r"x_1 = 1,\; x_2 = 6"},
                ]
            return sol

        return {}

    async def generate_json(
        self,
        *,
        model: str,
        system: str,
        parts: list[Part],
        schema: type[BaseModel],
    ) -> LLMResult:
        text = _text_of(parts)
        if "__mock_invalid_json__" in text:
            return LLMResult(raw_text="{not valid json", usage=Usage(10, 5, "mock", 0.0))
        if self.settings.mock_delay_ms > 0:
            await asyncio.sleep(min(self.settings.mock_delay_ms, 50) / 1000.0)
        payload = self._select_payload(schema, system, parts)
        raw = json.dumps(payload, ensure_ascii=False)
        return LLMResult(raw_text=raw, data=payload, usage=Usage(input_tokens=120, output_tokens=200, model="mock", cost_usd=0.0))

    async def stream_json(
        self,
        *,
        model: str,
        system: str,
        parts: list[Part],
        schema: type[BaseModel],
        usage_out: Usage | None = None,
    ) -> AsyncIterator[str]:
        text = _text_of(parts)
        payload = self._select_payload(schema, system, parts)
        raw = json.dumps(payload, ensure_ascii=False)
        delay = max(0, self.settings.mock_delay_ms) / 1000.0
        chunk_size = max(80, len(raw) // 8)
        emitted = 0
        for i in range(0, len(raw), chunk_size):
            if "__mock_stream_fail__" in text and emitted >= 2:
                raise LLMUnavailableError("Simulated mid-stream failure")
            if delay > 0:
                await asyncio.sleep(delay / 4)
            emitted += 1
            yield raw[i : i + chunk_size]
        if usage_out is not None:
            usage_out.input_tokens = 150
            usage_out.output_tokens = 320
            usage_out.model = "mock"
            usage_out.cost_usd = 0.0

    async def stream_text(
        self,
        *,
        model: str,
        system: str,
        parts: list[Part],
        usage_out: Usage | None = None,
    ) -> AsyncIterator[str]:
        text = _text_of(parts).lower()
        lang = "en" if "language: en" in system.lower() else "tr"
        if any(w in text for w in ("futbol", "tarih", "siyaset", "yemek tarifi", "politics", "recipe")):
            reply = (
                "I can only help with math, physics, and chemistry questions related to this problem."
                if lang == "en"
                else "Yalnızca matematik, fizik ve kimya konularında, bu çözüm bağlamında yardımcı olabilirim. İstersen çözümü incelediğimiz adımlardan birini sorabilirsin."
            )
        elif lang == "en":
            reply = "Great question! In this step we applied the rule directly to isolate the unknown. Substituting the result back into the original equation confirms both sides match."
        else:
            reply = "Çok güzel bir soru! Bu adımda kuralı doğrudan uygulayarak bilinmeyeni yalnız bıraktık. Bulduğumuz sonucu baştaki denklemde yerine koyduğumuzda eşitliğin sağlandığını görebilirsin."
        for word in reply.split(" "):
            if self.settings.mock_delay_ms > 0:
                await asyncio.sleep(min(self.settings.mock_delay_ms, 40) / 1000.0)
            yield word + " "
        if usage_out is not None:
            usage_out.input_tokens = 90
            usage_out.output_tokens = 45
            usage_out.model = "mock"
            usage_out.cost_usd = 0.0


def get_provider(settings: Settings | None = None) -> LLMProvider:
    s = settings or get_settings()
    if s.llm_provider == "gemini":
        from app.llm.gemini import GeminiProvider
        return GeminiProvider(s)
    return MockProvider(s)
