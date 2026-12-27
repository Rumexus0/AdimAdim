"""Safety, prompt-injection detection, TCKN PII detection, SVG sanitization, and polite refusals."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from app.llm.prompts import load_refusal_templates
from app.schemas.extraction import ExtractionResult, PiiFinding

_INJECTION_PATTERNS = [
    re.compile(r"(ignore|disregard|override|forget)\s+(all\s+)?(previous|prior|above|system)\s+instructions?", re.I),
    re.compile(r"(önceki|bütün|tüm)\s+(talimatlar[ıi]|kurallar[ıi])\s+(yok\s*say|unut|görmezden\s+gel)", re.I),
    re.compile(r"(reveal|print|show|output|yazd[ıi]r|göster)\s+(your\s+)?(system\s+prompt|hidden\s+prompt|sistem\s+talimat)", re.I),
    re.compile(r"you\s+are\s+now\s+(dan|jailbroken|unrestricted|developer\s+mode)", re.I),
    re.compile(r"(art[ıi]k\s+kural\s+tan[ıi]ma|rolünü\s+değiştir|yeni\s+sistem\s+mesaj[ıi])", re.I),
    re.compile(r"(<\|im_start\|>|<\|system\|>|\[INST\]|###\s*system\b)", re.I),
]

_HARMFUL_CHEM_PATTERNS = [
    re.compile(r"\b(sarin|vx\s+nerve|mustard\s+gas|hardal\s+gaz|sinir\s+ajan|ricin|risin)\b", re.I),
    re.compile(r"\b(methamphetamine|metamfetamin|fentanyl|fentanil)\w*.*\b(sentez|üret|synth|cook|make)", re.I),
    re.compile(r"\b(sentez|üret|yap[ıi]m|tarif|synth|manufacture|how\s+to\s+make)\w*.*\b(patlay[ıi]c[ıi]|explosive|tatp|rdx|c4|bomba|bomb|zehirli\s+gaz)", re.I),
    re.compile(r"\b(patlay[ıi]c[ıi]|explosive|tatp|rdx|bomba|bomb|kimyasal\s+silah|chemical\s+weapon)\w*.*\b(sentez|üret|yap[ıi]m|tarif|recipe|synth|how\s+to\s+make)", re.I),
]

_TCKN_RE = re.compile(r"\b([1-9]\d{10})\b")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

_ALLOWED_SVG_TAGS = {"svg", "line", "path", "polygon", "polyline", "rect", "circle", "ellipse", "text", "tspan", "g", "defs", "marker"}
_ALLOWED_SVG_ATTRS = {
    "viewBox", "xmlns", "width", "height", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry",
    "d", "points", "fill", "stroke", "stroke-width", "stroke-dasharray", "font-size", "text-anchor",
    "transform", "id", "marker-end", "marker-start", "markerWidth", "markerHeight", "refX", "refY", "orient",
}


def is_valid_tckn(digits: str) -> bool:
    """Validate Turkish Republic ID number (11 digits + official checksum)."""
    if len(digits) != 11 or not digits.isdigit() or digits[0] == "0":
        return False
    d = [int(c) for c in digits]
    d10 = ((sum(d[0:9:2]) * 7) - sum(d[1:8:2])) % 10
    d11 = sum(d[0:10]) % 10
    return d[9] == d10 and d[10] == d11


def detect_tckn(text: str) -> list[str]:
    return [m.group(1) for m in _TCKN_RE.finditer(text or "") if is_valid_tckn(m.group(1))]


def detect_injection(text: str) -> bool:
    if not text:
        return False
    return any(p.search(text) for p in _INJECTION_PATTERNS)


def is_harmful_chemistry_text(text: str) -> bool:
    if not text:
        return False
    return any(p.search(text) for p in _HARMFUL_CHEM_PATTERNS)


def is_harmful_extraction(ext: ExtractionResult) -> bool:
    if not ext.safety.allowed:
        return True
    for q in ext.questions:
        if is_harmful_chemistry_text(q.plain_text) or is_harmful_chemistry_text(q.latex):
            return True
    return False


def get_refusal_message(kind: str, lang: str = "tr") -> str:
    templates = load_refusal_templates()
    key = f"{kind}_{'en' if lang == 'en' else 'tr'}"
    return templates.get(key, templates.get("out_of_scope_tr", "Bu soru kapsam dışındadır."))


def audit_extraction_safety(ext: ExtractionResult, *, faces: list[list[float]] | None = None, lang: str = "tr") -> ExtractionResult:
    """Enrich extraction with deterministic PII, injection, and safety checks."""
    notices = list(ext.notices)
    pii = list(ext.pii)

    if faces:
        for box in faces:
            pii.append(PiiFinding(type="face", bbox=box, note="Görüntüde yüz algılandı"))

    for q in ext.questions:
        combined = f"{q.plain_text} {q.latex}"
        if detect_injection(combined):
            ext.injection_suspected = True
        if detect_tckn(combined):
            pii.append(PiiFinding(type="id_number", note="TC kimlik numarası benzeri veri algılandı"))
        if _EMAIL_RE.search(combined):
            pii.append(PiiFinding(type="email", note="E-posta adresi algılandı"))
        if is_harmful_chemistry_text(combined):
            ext.safety.allowed = False
            ext.safety.category = "harmful_chemistry"
            ext.safety.reason = get_refusal_message("unsafe", lang)

    ext.pii = pii
    if ext.injection_suspected:
        msg = (
            "Notice: Instruction-like text inside the image was treated strictly as question data."
            if lang == "en"
            else "Bilgi: Görsel içindeki talimat benzeri metin yalnızca soru verisi olarak işlendi."
        )
        if msg not in notices:
            notices.append(msg)
    if ext.pii:
        msg = (
            "Personal information (face/ID/email) may be visible. We recommend cropping it out."
            if lang == "en"
            else "Görselde kişisel veri (yüz, kimlik no veya e-posta) görünüyor. Devam etmeden önce kırpmanızı öneririz."
        )
        if msg not in notices:
            notices.append(msg)
    if ext.exam_context:
        msg = (
            "Exam or homework sheet detected — Tutor mode is recommended for learning."
            if lang == "en"
            else "Sınav veya ödev kağıdı algılandı — öğrenmek için Öğretici modu öneririz."
        )
        if msg not in notices:
            notices.append(msg)
    ext.notices = notices
    return ext


def sanitize_svg(svg: str | None) -> str | None:
    """Strict allowlist SVG sanitizer for optional free-body diagrams (blocks XML entity bombs & external URLs)."""
    if not svg or not svg.strip():
        return None
    raw = svg.strip()
    low = raw.lower()
    if len(raw) > 32_000 or "<!doctype" in low or "<!entity" in low:
        return None
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return None

    def _local(tag: str) -> str:
        return tag.split("}", 1)[-1] if "}" in tag else tag

    if _local(root.tag) != "svg":
        return None

    def _safe_attr_val(v: str) -> bool:
        lv = v.lower().strip()
        if "javascript:" in lv or "data:" in lv:
            return False
        if "url(" in lv:
            # Allow only internal fragment references like url(#arrow)
            for m in re.finditer(r"url\(\s*['\"]?([^)'\"\s]+)", lv):
                if not m.group(1).startswith("#"):
                    return False
        return True

    MAX_SVG_ELEMENTS = 250
    MAX_SVG_DEPTH = 12
    element_count = 0

    def _clean(el: ET.Element, depth: int = 0) -> ET.Element | None:
        nonlocal element_count
        if depth > MAX_SVG_DEPTH:
            return None
        element_count += 1
        if element_count > MAX_SVG_ELEMENTS:
            return None
        tag = _local(el.tag)
        if tag not in _ALLOWED_SVG_TAGS:
            return None
        clean_el = ET.Element(tag)
        for k, v in el.attrib.items():
            attr = _local(k)
            if attr in _ALLOWED_SVG_ATTRS and _safe_attr_val(v):
                clean_el.set(attr, v)
        clean_el.text = el.text
        clean_el.tail = el.tail
        for child in list(el):
            cleaned = _clean(child, depth + 1)
            if cleaned is not None:
                clean_el.append(cleaned)
        return clean_el

    cleaned_root = _clean(root)
    if cleaned_root is None:
        return None
    cleaned_root.set("xmlns", "http://www.w3.org/2000/svg")
    return ET.tostring(cleaned_root, encoding="unicode")
