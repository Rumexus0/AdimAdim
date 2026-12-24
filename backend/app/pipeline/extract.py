"""Extraction pipeline: crop/rotate -> CLAHE -> optional tiling -> LLM -> OpenCV/RDKit -> safety -> cache."""
from __future__ import annotations

import asyncio
from pathlib import Path
import time

from sqlalchemy.orm import Session

from app.api.uploads import read_upload_bytes
from app.config import Settings, get_settings
from app.db.models import RequestLog, Upload
from app.llm.base import LLMOutputError, LLMProvider, LLMUnavailableError, Part
from app.llm.cost import record_spend
from app.llm.prompts import load_prompt
from app.llm.router import pick_model, should_escalate_extraction
from app.llm.structured import call_validated
from app.logging import get_logger
from app.pipeline.cache import cache_get, cache_set, make_cache_key
from app.pipeline.preprocess import apply_crop_rotate, preprocess_with_metrics
from app.pipeline.safety import audit_extraction_safety
from app.pipeline.tiling import make_tiles
from app.schemas.extraction import CropBox, ExtractionResult
from app.tools.chem import enrich_chemistry_structures
from app.tools.faces import detect_faces
from app.tools.graph_calibration import calibrate_visual_data

log = get_logger(__name__)


async def run_extraction(
    *,
    db: Session,
    provider: LLMProvider,
    upload: Upload,
    crop: CropBox | None = None,
    rotation: int = 0,
    lang: str = "tr",
    mock_hint: str = "",
    settings: Settings | None = None,
) -> tuple[ExtractionResult, dict]:
    s = settings or get_settings()
    t0 = time.perf_counter()
    prompt = load_prompt("extraction", prompts_dir=s.prompts_dir)

    cache_key = make_cache_key(
        "extract",
        {
            "sha256": upload.sha256,
            "crop": crop.model_dump() if crop else None,
            "rotation": rotation,
            "lang": lang,
            "prompt": f"{prompt.version}:{prompt.sha}",
            "provider": provider.name,
            "hint": mock_hint,
        },
    )
    cached = cache_get(db, cache_key)
    if cached is not None:
        ext = ExtractionResult.model_validate(cached)
        return ext, {"cached": True, "latency_ms": int((time.perf_counter() - t0) * 1000), "cost_usd": 0.0}

    def _prepare_images_sync():
        png_bytes = read_upload_bytes(upload)
        if png_bytes is None:
            raise FileNotFoundError("Uploaded image bytes not found on disk or database")
        cropped = apply_crop_rotate(png_bytes, crop, rotation)  # type: ignore[arg-type]
        prep = preprocess_with_metrics(cropped)
        detected_faces = detect_faces(cropped)
        ch, cw = prep.bgr.shape[:2]
        eff_longest = max(cw, ch) if crop is not None else max(upload.width, upload.height, cw, ch)
        tile_list = make_tiles(prep.enhanced_png, original_longest_side=eff_longest)
        return prep, detected_faces, tile_list

    prep_res, faces, tiles = await asyncio.to_thread(_prepare_images_sync)
    enhanced_png = prep_res.enhanced_png
    bgr = prep_res.bgr

    quality_note = (
        f"Vision pre-check: deskew_applied={prep_res.skew_deg}deg, sharpness={prep_res.laplacian_var}, "
        f"blur_warning={prep_res.is_severely_blurry}, zoomed_tiles={len(tiles)}. "
        "Cross-check tiny exponents, subscripts, minus signs, and A-E options using the zoomed tiles when provided."
    )
    parts: list[Part] = [
        Part(
            kind="text",
            text=(
                f"Extract the school/exam question(s) and structured visual data from this image. "
                f"Preferred explanation language: {lang}. {quality_note} {mock_hint}".strip()
            ),
        ),
        Part(kind="image", image_bytes=enhanced_png, mime_type="image/png"),
    ]
    for tile in tiles:
        parts.append(Part(kind="text", text=f"High-resolution zoomed tile {tile.index} bbox={tile.bbox_norm}:"))
        parts.append(Part(kind="image", image_bytes=tile.png_bytes, mime_type="image/png"))

    model = pick_model("extract", settings=s)
    ext, usage = await call_validated(
        provider,
        model=model,
        system=prompt.text,
        parts=parts,
        schema=ExtractionResult,
        max_retries=2,
    )

    # Escalate to strong model if confidence < 0.8 or complex visual detected (only when light != strong).
    # If escalation fails (e.g. strong model 503), gracefully keep the already-valid primary extraction.
    if ext.questions:
        min_conf = min(q.confidence for q in ext.questions)
        vtype = next((q.visual_data.visual_type for q in ext.questions if q.visual_data), None)
        strong_model = pick_model("extract_escalated", settings=s)
        if strong_model != model and should_escalate_extraction(min_conf, vtype):
            try:
                ext2, usage2 = await call_validated(
                    provider,
                    model=strong_model,
                    system=prompt.text,
                    parts=parts,
                    schema=ExtractionResult,
                    max_retries=1,
                )
                usage.input_tokens += usage2.input_tokens
                usage.output_tokens += usage2.output_tokens
                usage.cost_usd = round(usage.cost_usd + usage2.cost_usd, 6)
                model = strong_model
                ext = ext2
            except (LLMUnavailableError, LLMOutputError) as exc:
                log.warning(
                    "Extraction escalation failed; keeping primary result",
                    extra={"data": {"strong_model": strong_model, "error": str(exc)[:180]}},
                )

    # Numerical enrichment on visual_data: OpenCV graph calibration & RDKit chemistry checks
    def _enrich_visuals_sync() -> None:
        for q in ext.questions:
            if q.visual_data is not None:
                if q.visual_data.axes:
                    calibrate_visual_data(bgr, q.visual_data)
                if q.visual_data.chemistry_structures:
                    enrich_chemistry_structures(q.visual_data.chemistry_structures)
                if q.confidence < 0.4:
                    ext.retake_suggested = True

    await asyncio.to_thread(_enrich_visuals_sync)

    if ext.image_quality == "poor" or prep_res.is_severely_blurry:
        ext.retake_suggested = True

    ext = audit_extraction_safety(ext, faces=faces, lang=lang)

    latency_ms = int((time.perf_counter() - t0) * 1000)
    if usage.cost_usd > 0 or usage.input_tokens > 0:
        record_spend(db, cost_usd=usage.cost_usd, input_tokens=usage.input_tokens, output_tokens=usage.output_tokens, settings=s)

    db.add(
        RequestLog(
            endpoint="/v1/extract",
            status_code=200,
            ok=True,
            latency_ms=latency_ms,
            model=model,
            cost_usd=usage.cost_usd,
        )
    )
    db.commit()

    cache_set(db, cache_key, "extract", ext.model_dump(mode="json"), f"{prompt.version}:{prompt.sha}")
    return ext, {"cached": False, "latency_ms": latency_ms, "cost_usd": usage.cost_usd, "model": model}
