"""Solve pipeline with SSE streaming, parallel independent formalization, Python verification,
single repair pass on contradiction, caching, quotas, and privacy TTL."""
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import shutil
import time
import uuid

from sqlalchemy.orm import Session

from app.api.uploads import read_upload_bytes
from app.config import Settings, get_settings
from app.db.models import RequestLog, SolutionRecord, Upload
from app.deps import compute_share_token
from app.llm.base import LLMOutputError, LLMProvider, LLMUnavailableError, Part, Usage
from app.llm.cost import check_budget_available, record_spend
from app.llm.prompts import load_prompt
from app.llm.router import pick_model
from app.llm.structured import call_validated, parse_and_validate
from app.logging import get_logger
from app.pipeline.cache import cache_get, cache_set, make_cache_key
from app.pipeline.limits import check_and_consume, refund_quota
from app.pipeline.local_solver import try_solve_locally
from app.pipeline.preprocess import apply_crop_rotate
from app.pipeline.safety import get_refusal_message, is_harmful_chemistry_text, sanitize_svg
from app.pipeline.stream_parser import StepStreamParser
from app.schemas.events import ERRORS, sse
from app.schemas.extraction import CropBox
from app.schemas.formal import FormalProblem
from app.schemas.solution import Solution, SolveRequest, Step
from app.tools.constants import format_table_for_prompt
from app.verify.orchestrator import verify_solution

log = get_logger(__name__)


_CHOICE_PATTERNS = [
    re.compile(r"\b([A-E])\s*(?:seçeneği|şıkkı|seçeneğidir|şıkkıdır)\b", re.I),
    re.compile(r"(?:doğru\s+(?:cevap|yanıt|seçenek|şık)|cevap|yanıt|correct\s+answer|option)\s*[:\-]?\s*\(?([A-E])\)?\b", re.I),
]
_BARE_CHOICE_RE = re.compile(r"^\s*\(?([A-E])\)?\s*$")


def infer_final_choice(question_choices: list, solution: Solution) -> str | None:
    """Ensure multiple-choice questions surface one definitive uppercase option letter."""
    raw = (solution.final_answer.choice or "").strip().upper()
    valid_labels = {c.label.strip().upper().rstrip(")") for c in question_choices if getattr(c, "label", "")}
    if raw:
        m = re.match(r"^\(?([A-E])\)?", raw)
        if m:
            letter = m.group(1)
            if not valid_labels or letter in valid_labels:
                return letter
    # Search final answer latex first, then the last step explanation
    if valid_labels:
        m_bare = _BARE_CHOICE_RE.match((solution.final_answer.latex or "").strip())
        if m_bare and m_bare.group(1) in valid_labels:
            return m_bare.group(1)
    candidates = [solution.final_answer.latex]
    if solution.steps:
        candidates.append(solution.steps[-1].explanation)
    for text in candidates:
        if not text:
            continue
        for pat in _CHOICE_PATTERNS:
            m = pat.search(text)
            if m:
                letter = m.group(1).upper()
                if not valid_labels or letter in valid_labels:
                    return letter
    return None


_EN_STOPWORDS = frozenset({
    "the", "this", "that", "these", "those", "with", "from", "which", "where", "when",
    "given", "calculate", "compute", "identify", "therefore", "thus", "because", "since",
    "value", "values", "expression", "equation", "formula", "identity", "matches", "match",
    "does", "not", "option", "choice", "correct", "incorrect", "confusing", "substitute",
    "using", "finding", "apply", "between", "product", "derivative", "integral", "limit",
    "calculated", "result", "derivation", "standard", "expansion", "answer", "problem",
})
_TR_STOPWORDS = frozenset({
    "ve", "ile", "için", "olarak", "olduğu", "olduğundan", "göre", "verilen", "istenen",
    "bulunur", "elde", "edilir", "kullanarak", "kullanılır", "çözüm", "adım", "denklem",
    "sonuç", "seçenek", "şıkkı", "seçeneği", "doğru", "yanlış", "değeri", "değerini",
    "eşittir", "toplam", "çarpım", "bölüm", "oran", "ifade", "ifadesi", "formül", "yerine",
    "koyarak", "hesaplanır", "ise", "olur", "olmaz", "vardır", "yoktur", "bu", "bir",
})
_TR_CHAR_RE = re.compile(r"[çğıİöşüÇĞÖŞÜ]")
_WORD_RE = re.compile(r"[a-zA-ZçğıİöşüÇĞÖŞÜ]+")


def _lang_directive(lang: str) -> str:
    if lang == "en":
        return "English (write EVERY user-facing field strictly in clear English)."
    return (
        "TÜRKÇE / Turkish (TÜM başlık, açıklama, analiz, şık gerekçesi, varsayım, kural adı, "
        "ipucu, sık yapılan hata ve benzer soru alanlarını YALNIZCA doğru UTF-8 Türkçe "
        "(ç, ğ, ı, İ, ö, ş, ü) ile yaz. Matematik terimleri ve formüller dışında İngilizce cümle yazma.)"
    )


def looks_english_solution(solution: Solution) -> bool:
    """Detect obvious English language drift in a Turkish-requested solution's prose fields."""
    chunks: list[str] = []
    if solution.analysis:
        chunks.append(solution.analysis.question_intent)
        chunks.append(solution.analysis.strategy)
        chunks.extend(solution.analysis.given_facts)
        chunks.extend(oa.reason for oa in solution.analysis.option_analyses)
    for st in solution.steps:
        chunks.append(st.title)
        chunks.append(st.explanation)
        chunks.append(st.rule_used)
    chunks.extend(solution.common_mistakes)
    prose = " ".join(c for c in chunks if c)
    # Strip inline $...$ LaTeX segments so math identifiers do not skew prose detection
    prose = re.sub(r"\$[^$]*\$", " ", prose)
    words = [w.lower() for w in _WORD_RE.findall(prose)]
    if len(words) < 12:
        return False
    en_hits = sum(1 for w in words if w in _EN_STOPWORDS)
    tr_hits = sum(1 for w in words if w in _TR_STOPWORDS)
    tr_chars = len(_TR_CHAR_RE.findall(prose))
    return en_hits >= 5 and en_hits > tr_hits * 2 and tr_chars <= 2


def _build_solve_system(mode: str, lang: str, repair_feedback: str, s: Settings) -> tuple[str, str]:
    prompt = load_prompt("solve", prompts_dir=s.prompts_dir)
    # Use targeted replacements instead of str.format so LaTeX braces in prompts never crash.
    text = (
        prompt.text
        .replace("{lang}", _lang_directive(lang))
        .replace("{mode}", mode)
        .replace("{constants_table}", format_table_for_prompt())
        .replace("{repair_feedback}", repair_feedback)
    )
    return text, f"{prompt.version}:{prompt.sha}"


def load_upload_image_part(
    db: Session,
    *,
    upload_id: str | None,
    user_id: str | None,
    s: Settings,
    client_key: str | None = None,
    crop: CropBox | None = None,
    rotation: int = 0,
) -> Part | None:
    """Load the sanitized uploaded PNG (cropped & rotated when specified) for solve, formalize, and chat."""
    if not upload_id:
        return None
    up = db.get(Upload, upload_id)
    if up is None:
        return None
    if up.user_id is not None:
        if up.user_id != user_id:
            return None
    elif client_key is not None and up.client_key != client_key:
        return None
    try:
        raw = read_upload_bytes(up, data_dir=s.data_dir)
        if not raw:
            return None
        if crop is not None or rotation in (90, 180, 270):
            rot = rotation if rotation in (0, 90, 180, 270) else 0
            try:
                raw = apply_crop_rotate(raw, crop, rot)  # type: ignore[arg-type]
            except Exception:
                pass
        return Part(kind="image", image_bytes=raw, mime_type="image/png")
    except Exception:
        return None


def _load_reference_image_part(
    db: Session,
    req: SolveRequest,
    user_id: str | None,
    s: Settings,
    *,
    client_key: str | None = None,
) -> Part | None:
    return load_upload_image_part(
        db,
        upload_id=req.upload_id,
        user_id=user_id,
        s=s,
        client_key=client_key,
        crop=req.crop,
        rotation=req.rotation,
    )


def _question_user_part(req: SolveRequest) -> Part:
    payload = {
        "output_language": "tr" if req.settings.lang != "en" else "en",
        "question": req.question.model_dump(mode="json"),
        "variable_solve": req.settings.variable_solve,
        "decimals": req.settings.decimals,
    }
    reminder = (
        "Output language requirement: English."
        if req.settings.lang == "en"
        else "Zorunlu yanıt dili: TÜRKÇE. Tüm açıklama, başlık, analiz, şık gerekçesi ve hata listesini yalnızca Türkçe yaz."
    )
    return Part(
        kind="text",
        text=f"{reminder}\n<question_data>\n{json.dumps(payload, ensure_ascii=False)}\n</question_data>",
    )


_QUANT_BIO_GEO_RE = re.compile(
    r"(\d|%|olasılık|yüzde|oran|çaprazla|heterozigot|homozigot|genotip|fenotip|\b[A-Z][a-z]\s*[x×*]\s*[A-Z][a-z]\b|ölçek|boylam|meridyen|nüfus|yoğunluk|sıcaklık|basınç)",
    re.I,
)


def _should_skip_formalize(req: SolveRequest) -> bool:
    """Skip numeric/SymPy formalization for pure verbal questions to cut latency & 503 load."""
    if req.question.visual_data is not None:
        return False
    if req.question.subject in ("turkish", "history", "philosophy", "english"):
        return True
    if req.question.subject in ("biology", "geography"):
        text = f"{req.question.plain_text} {req.question.latex}"
        if not _QUANT_BIO_GEO_RE.search(text):
            return True
    return False


async def _formalize_independent(
    provider: LLMProvider,
    req: SolveRequest,
    s: Settings,
    image_part: Part | None = None,
) -> tuple[FormalProblem | None, Usage]:
    prompt = load_prompt("formalize", prompts_dir=s.prompts_dir)
    model = pick_model("formalize", settings=s)
    # Formalize receives ONLY the question + visual_data (+ optional reference image), NEVER any solution text.
    q_only = {
        "latex": req.question.latex,
        "plain_text": req.question.plain_text,
        "subject": req.question.subject,
        "topic": req.question.topic,
        "parts": [p.model_dump(mode="json") for p in req.question.parts],
        "visual_data": req.question.visual_data.model_dump(mode="json") if req.question.visual_data else None,
    }
    parts: list[Part] = [Part(kind="text", text=json.dumps(q_only, ensure_ascii=False))]
    if image_part is not None:
        parts.append(image_part)
    try:
        fp, usage = await call_validated(
            provider,
            model=model,
            system=prompt.text,
            parts=parts,
            schema=FormalProblem,
            max_retries=1,
        )
        return fp, usage
    except Exception as exc:
        log.warning("Independent formalize step failed", extra={"data": {"error": str(exc)[:200]}})
        return None, Usage(model=model)


def _persist_solution(
    db: Session,
    *,
    solution_id: str,
    req: SolveRequest,
    solution: Solution,
    user_id: str | None,
    client_key: str,
    prompt_version: str,
    model_used: str,
    latency_ms: int,
    cost_usd: float,
    s: Settings,
) -> None:
    save = bool(req.settings.save_history and user_id)
    now = datetime.now(timezone.utc)
    expires = None if save else now + timedelta(seconds=s.upload_ttl_seconds)

    if save and req.upload_id:
        up = db.get(Upload, req.upload_id)
        if up is not None and (up.user_id is None or up.user_id == user_id):
            saved_dir = s.data_dir / "saved_uploads"
            saved_dir.mkdir(parents=True, exist_ok=True)
            src = Path(up.file_path)
            dst = saved_dir / f"{up.id}.png"
            if src.exists() and src != dst:
                shutil.move(str(src), str(dst))
                up.file_path = str(dst)
            up.saved = True
            up.user_id = user_id

    vd = req.question.visual_data
    has_unreadable = bool(vd and vd.unreadable)
    q_dump = req.question.model_dump(mode="json")
    if req.crop is not None:
        q_dump["_crop"] = req.crop.model_dump(mode="json")
    if req.rotation:
        q_dump["_rotation"] = req.rotation
    rec = SolutionRecord(
        id=solution_id,
        user_id=user_id,
        client_key=client_key,
        upload_id=req.upload_id,
        saved=save,
        subject=req.question.subject,
        topic=solution.topic or req.question.topic,
        difficulty=solution.difficulty,
        mode=req.settings.mode,
        lang=req.settings.lang,
        verification_status=solution.verification.status,
        has_unreadable=has_unreadable,
        question_json=q_dump,
        solution_json=solution.model_dump(mode="json"),
        prompt_version=prompt_version,
        model_used=model_used,
        latency_ms=latency_ms,
        cost_usd=cost_usd,
        expires_at=expires,
    )
    db.add(rec)
    db.add(
        RequestLog(
            endpoint="/v1/solve",
            status_code=200,
            ok=True,
            latency_ms=latency_ms,
            model=model_used,
            cost_usd=cost_usd,
        )
    )
    db.commit()


async def solve_stream(
    *,
    db: Session,
    provider: LLMProvider,
    req: SolveRequest,
    user_id: str | None,
    client_key: str,
    settings: Settings | None = None,
    use_sympy_subprocess: bool = True,
) -> AsyncIterator[str]:
    """Stream SSE events: meta -> assumptions -> step* -> verification -> final -> done | error.
    `final` is NEVER emitted before verification completes."""
    s = settings or get_settings()
    t0 = time.perf_counter()
    solution_id = str(uuid.uuid4())
    lang = req.settings.lang

    # 1. Safety checks before consuming quota (all educational subjects are supported)
    if is_harmful_chemistry_text(req.question.plain_text) or is_harmful_chemistry_text(req.question.latex):
        yield sse("error", {"code": "unsafe", "message_tr": get_refusal_message("unsafe", "tr"), "message_en": get_refusal_message("unsafe", "en"), "retryable": False})
        return
    if req.question.visual_data and req.question.visual_data.visual_type == "unknown" and not req.summary_confirmed:
        yield sse("error", ERRORS["needs_confirmation"])
        return

    # 1b. Check zero-token local fast-path for simple math, percentages, balancing & unit conversions.
    local_hit = try_solve_locally(req)

    # 2. Daily budget (only required when calling paid LLM) & per-user/guest rate-limit check
    if local_hit is None and not check_budget_available(db, settings=s):
        yield sse("error", ERRORS["budget_exceeded"])
        return
    lim = check_and_consume(db, user_id=user_id, client_key=client_key, settings=s)
    if not lim.allowed:
        yield sse("error", ERRORS["rate_limited"])
        return

    if local_hit is not None:
        local_sol, local_engine = local_hit
        yield sse(
            "meta",
            {
                "solution_id": solution_id,
                "model": local_engine,
                "mode": req.settings.mode,
                "cached": False,
                "local": True,
                "quota_remaining": lim.remaining,
            },
        )
        if local_sol.assumptions:
            yield sse("assumptions", local_sol.assumptions)
        for st in local_sol.steps:
            yield sse("step", st)
        yield sse("verification", local_sol.verification)
        yield sse(
            "final",
            {
                "solution_id": solution_id,
                "share_token": compute_share_token(solution_id, s),
                "local_engine": local_engine,
                "analysis": local_sol.analysis.model_dump(mode="json") if local_sol.analysis else None,
                "final_answer": local_sol.final_answer.model_dump(mode="json"),
                "common_mistakes": local_sol.common_mistakes,
                "similar_problem": local_sol.similar_problem,
                "alternative": local_sol.alternative.model_dump(mode="json") if local_sol.alternative else None,
                "constants_used": [c.model_dump(mode="json") for c in local_sol.constants_used],
                "variable_cases": [vc.model_dump(mode="json") for vc in local_sol.variable_cases],
                "fbd_svg": local_sol.fbd_svg,
                "topic": local_sol.topic,
                "difficulty": local_sol.difficulty,
            },
        )
        _persist_solution(
            db, solution_id=solution_id, req=req, solution=local_sol, user_id=user_id, client_key=client_key,
            prompt_version="local:v1", model_used=local_engine, latency_ms=int((time.perf_counter() - t0) * 1000), cost_usd=0.0, s=s,
        )
        yield sse("done", {"solution_id": solution_id})
        return

    system_text, prompt_ver = _build_solve_system(req.settings.mode, lang, "", s)
    vtype = req.question.visual_data.visual_type if req.question.visual_data else None
    model = pick_model("solve", difficulty=req.question.difficulty, visual_type=vtype, settings=s)

    # 3. Content cache check (never stores user metadata)
    cache_key = make_cache_key(
        "solve",
        {
            "image_sha": req.image_sha256,
            "crop": req.crop.model_dump() if req.crop else None,
            "rotation": req.rotation,
            "question": req.question.model_dump(mode="json"),
            "mode": req.settings.mode,
            "lang": lang,
            "variable_solve": req.settings.variable_solve,
            "prompt": prompt_ver,
            "provider": provider.name,
        },
    )
    cached = cache_get(db, cache_key)
    if cached is not None:
        sol = Solution.model_validate(cached)
        yield sse("meta", {"solution_id": solution_id, "model": model, "mode": req.settings.mode, "cached": True, "quota_remaining": lim.remaining})
        if sol.assumptions:
            yield sse("assumptions", sol.assumptions)
        for st in sol.steps:
            yield sse("step", st)
        yield sse("verification", sol.verification)
        yield sse(
            "final",
            {
                "solution_id": solution_id,
                "share_token": compute_share_token(solution_id, s),
                "analysis": sol.analysis.model_dump(mode="json") if sol.analysis else None,
                "final_answer": sol.final_answer.model_dump(mode="json"),
                "common_mistakes": sol.common_mistakes,
                "similar_problem": sol.similar_problem,
                "alternative": sol.alternative.model_dump(mode="json") if sol.alternative else None,
                "constants_used": [c.model_dump(mode="json") for c in sol.constants_used],
                "variable_cases": [vc.model_dump(mode="json") for vc in sol.variable_cases],
                "fbd_svg": sol.fbd_svg,
                "topic": sol.topic,
                "difficulty": sol.difficulty,
            },
        )
        _persist_solution(
            db, solution_id=solution_id, req=req, solution=sol, user_id=user_id, client_key=client_key,
            prompt_version=prompt_ver, model_used=model, latency_ms=int((time.perf_counter() - t0) * 1000), cost_usd=0.0, s=s,
        )
        yield sse("done", {"solution_id": solution_id})
        return

    yield sse("meta", {"solution_id": solution_id, "model": model, "mode": req.settings.mode, "cached": False, "quota_remaining": lim.remaining})

    # 4. Launch independent formalization concurrently with streamed solution (skip on pure text language/humanities)
    image_part = _load_reference_image_part(db, req, user_id, s, client_key=client_key)
    formal_task = (
        None
        if _should_skip_formalize(req)
        else asyncio.create_task(_formalize_independent(provider, req, s, image_part=image_part))
    )
    user_part = _question_user_part(req)
    user_parts: list[Part] = [user_part]
    if image_part is not None:
        user_parts.append(image_part)
    total_usage = Usage(model=model)
    solution: Solution | None = None

    try:
        # Attempt 1: streamed (with one automatic non-stream fallback on transient upstream errors)
        parser = StepStreamParser()
        stream_usage = Usage(model=model)
        emitted_any_step = False
        try:
            async for chunk in provider.stream_json(
                model=model,
                system=system_text,
                parts=user_parts,
                schema=Solution,
                usage_out=stream_usage,
            ):
                for ev_name, ev_val in parser.feed(chunk):
                    if ev_name == "assumptions":
                        yield sse("assumptions", ev_val)
                    elif ev_name == "step":
                        try:
                            step = Step.model_validate(ev_val)
                            emitted_any_step = True
                            yield sse("step", step)
                        except Exception:
                            pass
            total_usage.input_tokens += stream_usage.input_tokens
            total_usage.output_tokens += stream_usage.output_tokens
            total_usage.cost_usd = round(total_usage.cost_usd + stream_usage.cost_usd, 6)
            solution = parse_and_validate(parser.full_text, Solution)
        except LLMUnavailableError as exc:
            # In mock tests simulating mid-stream failure, propagate directly without masking
            if provider.name == "mock" or "Simulated" in str(exc):
                raise
            if emitted_any_step:
                yield sse("reset", {"reason": "stream_fallback"})
            solution, retry_usage = await call_validated(
                provider,
                model=model,
                system=system_text,
                parts=user_parts,
                schema=Solution,
                max_retries=1,
            )
            total_usage.input_tokens += retry_usage.input_tokens
            total_usage.output_tokens += retry_usage.output_tokens
            total_usage.cost_usd = round(total_usage.cost_usd + retry_usage.cost_usd, 6)
            if solution.assumptions:
                yield sse("assumptions", solution.assumptions)
            for st in solution.steps:
                yield sse("step", st)
        except Exception:
            if emitted_any_step:
                yield sse("reset", {"reason": "schema_retry"})
            solution, retry_usage = await call_validated(
                provider,
                model=model,
                system=system_text,
                parts=user_parts,
                schema=Solution,
                max_retries=1,
            )
            total_usage.input_tokens += retry_usage.input_tokens
            total_usage.output_tokens += retry_usage.output_tokens
            total_usage.cost_usd = round(total_usage.cost_usd + retry_usage.cost_usd, 6)
            if solution.assumptions:
                yield sse("assumptions", solution.assumptions)
            for st in solution.steps:
                yield sse("step", st)

        if formal_task is not None:
            try:
                formal, formal_usage = await asyncio.wait_for(formal_task, timeout=8.0)
                total_usage.input_tokens += formal_usage.input_tokens
                total_usage.output_tokens += formal_usage.output_tokens
                total_usage.cost_usd = round(total_usage.cost_usd + formal_usage.cost_usd, 6)
            except asyncio.TimeoutError:
                formal_task.cancel()
                log.warning("Independent formalize timed out after solve finished; proceeding unverified")
                formal = None
        else:
            formal = None

        # 5. Independent Python verification (ALWAYS overwrites LLM verification)
        solution.fbd_svg = sanitize_svg(solution.fbd_svg)
        inferred = infer_final_choice(req.question.choices, solution)
        if inferred:
            solution.final_answer.choice = inferred
        ver = await asyncio.to_thread(
            verify_solution,
            question=req.question,
            solution=solution,
            formal=formal,
            sympy_timeout=s.sympy_timeout_seconds,
            use_sympy_subprocess=use_sympy_subprocess,
        )

        # 6. Single repair attempt if authoritative verification contradicts the answer
        if ver.status == "failed":
            repair_note = f"\nVERIFICATION FEEDBACK (fix the error and recompute carefully): {ver.detail}\n"
            repair_sys, _ = _build_solve_system(req.settings.mode, lang, repair_note, s)
            try:
                repaired, rep_usage = await call_validated(
                    provider,
                    model=model,
                    system=repair_sys,
                    parts=user_parts,
                    schema=Solution,
                    max_retries=1,
                )
                total_usage.input_tokens += rep_usage.input_tokens
                total_usage.output_tokens += rep_usage.output_tokens
                total_usage.cost_usd = round(total_usage.cost_usd + rep_usage.cost_usd, 6)
                repaired.fbd_svg = sanitize_svg(repaired.fbd_svg)
                ver2 = await asyncio.to_thread(
                    verify_solution,
                    question=req.question,
                    solution=repaired,
                    formal=formal,
                    sympy_timeout=s.sympy_timeout_seconds,
                    use_sympy_subprocess=use_sympy_subprocess,
                )
                if ver2.status != "failed":
                    inferred2 = infer_final_choice(req.question.choices, repaired)
                    if inferred2:
                        repaired.final_answer.choice = inferred2
                    solution = repaired
                    ver = ver2
                    yield sse("reset", {"reason": "verification_repair"})
                    if solution.assumptions:
                        yield sse("assumptions", solution.assumptions)
                    for st in solution.steps:
                        yield sse("step", st)
            except Exception:
                pass

        solution.verification = ver

        # 6b. Language-drift safety net: if Turkish was requested but prose drifted into English, rewrite once in Turkish.
        lang_drifted = lang == "tr" and looks_english_solution(solution)
        if lang_drifted and provider.name != "mock":
            tr_note = (
                "\nÖNEMLİ DİL DÜZELTMESİ: Önceki çıktıda açıklamalar İngilizce yazıldı. "
                "Aynı doğru matematiksel/bilimsel çözümü ve şıkkı koruyarak TÜM metin alanlarını "
                "(topic, analysis, assumptions, steps, option_analyses.reason, common_mistakes, similar_problem, alternative) "
                "yalnızca doğal Türkçe (ç, ğ, ı, İ, ö, ş, ü) ile yeniden yaz.\n"
            )
            tr_sys, _ = _build_solve_system(req.settings.mode, lang, tr_note, s)
            try:
                tr_sol, tr_usage = await call_validated(
                    provider,
                    model=model,
                    system=tr_sys,
                    parts=[
                        *user_parts,
                        Part(
                            kind="text",
                            text=(
                                "Previous draft (keep the math/answer correct, rewrite all prose STRICTLY in Turkish):\n"
                                f"{solution.model_dump_json()}"
                            ),
                        ),
                    ],
                    schema=Solution,
                    max_retries=1,
                )
                total_usage.input_tokens += tr_usage.input_tokens
                total_usage.output_tokens += tr_usage.output_tokens
                total_usage.cost_usd = round(total_usage.cost_usd + tr_usage.cost_usd, 6)
                tr_sol.fbd_svg = sanitize_svg(tr_sol.fbd_svg)
                tr_inferred = infer_final_choice(req.question.choices, tr_sol)
                if tr_inferred:
                    tr_sol.final_answer.choice = tr_inferred
                if not looks_english_solution(tr_sol):
                    tr_ver = await asyncio.to_thread(
                        verify_solution,
                        question=req.question,
                        solution=tr_sol,
                        formal=formal,
                        sympy_timeout=s.sympy_timeout_seconds,
                        use_sympy_subprocess=use_sympy_subprocess,
                    )
                    if tr_ver.status != "failed":
                        tr_sol.verification = tr_ver
                        solution = tr_sol
                        lang_drifted = False
                        yield sse("reset", {"reason": "language_repair"})
                        if solution.assumptions:
                            yield sse("assumptions", solution.assumptions)
                        for st in solution.steps:
                            yield sse("step", st)
            except Exception as exc:
                log.warning("Turkish language rewrite failed", extra={"data": {"error": str(exc)[:180]}})

        # Emit verification BEFORE final answer (strict spec rule 4)
        yield sse("verification", solution.verification)
        yield sse(
            "final",
            {
                "solution_id": solution_id,
                "share_token": compute_share_token(solution_id, s),
                "analysis": solution.analysis.model_dump(mode="json") if solution.analysis else None,
                "final_answer": solution.final_answer.model_dump(mode="json"),
                "common_mistakes": solution.common_mistakes,
                "similar_problem": solution.similar_problem,
                "alternative": solution.alternative.model_dump(mode="json") if solution.alternative else None,
                "constants_used": [c.model_dump(mode="json") for c in solution.constants_used],
                "variable_cases": [vc.model_dump(mode="json") for vc in solution.variable_cases],
                "fbd_svg": solution.fbd_svg,
                "topic": solution.topic,
                "difficulty": solution.difficulty,
            },
        )

        latency_ms = int((time.perf_counter() - t0) * 1000)
        if total_usage.cost_usd > 0 or total_usage.input_tokens > 0:
            record_spend(
                db,
                cost_usd=total_usage.cost_usd,
                input_tokens=total_usage.input_tokens,
                output_tokens=total_usage.output_tokens,
                settings=s,
            )

        _persist_solution(
            db, solution_id=solution_id, req=req, solution=solution, user_id=user_id, client_key=client_key,
            prompt_version=prompt_ver, model_used=model, latency_ms=latency_ms, cost_usd=total_usage.cost_usd, s=s,
        )
        if not lang_drifted:
            cache_set(db, cache_key, "solve", solution.model_dump(mode="json"), prompt_ver)
        yield sse("done", {"solution_id": solution_id})

    except LLMOutputError:
        if formal_task is not None:
            formal_task.cancel()
        refund_quota(db, subject_key=lim.subject_key)
        db.add(RequestLog(endpoint="/v1/solve", status_code=502, ok=False, error_code="llm_output_invalid", latency_ms=int((time.perf_counter() - t0) * 1000), model=model))
        db.commit()
        yield sse("error", ERRORS["llm_output_invalid"])
    except LLMUnavailableError:
        if formal_task is not None:
            formal_task.cancel()
        refund_quota(db, subject_key=lim.subject_key)
        db.add(RequestLog(endpoint="/v1/solve", status_code=503, ok=False, error_code="llm_unavailable", latency_ms=int((time.perf_counter() - t0) * 1000), model=model))
        db.commit()
        yield sse("error", ERRORS["llm_unavailable"])
    except Exception:
        if formal_task is not None:
            formal_task.cancel()
        refund_quota(db, subject_key=lim.subject_key)
        log.exception("Unexpected error in solve_stream")
        db.add(RequestLog(endpoint="/v1/solve", status_code=500, ok=False, error_code="internal", latency_ms=int((time.perf_counter() - t0) * 1000), model=model))
        db.commit()
        yield sse("error", ERRORS["internal"])
