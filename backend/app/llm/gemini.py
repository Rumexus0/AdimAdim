"""Google Gemini multimodal provider using the official google-genai SDK.
Includes automatic failover across configured fallback models on transient 503/504/429 errors."""
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
import json
import time

from pydantic import BaseModel

from app.config import Settings, get_settings
from app.llm.base import LLMResult, LLMUnavailableError, Part, Usage
from app.llm.cost import estimate_cost
from app.logging import get_logger

log = get_logger(__name__)

# Cooldown after transient failures: short for 503/504 spikes, longer for 429 quota or 404 missing models.
_MODEL_COOLDOWN_SECONDS = 60.0
_QUOTA_COOLDOWN_SECONDS = 300.0
_MISSING_MODEL_COOLDOWN_SECONDS = 600.0
_model_cooldown_until: dict[str, float] = {}


def _mark_overloaded(
    model: str,
    *,
    quota: bool = False,
    missing: bool = False,
    now_ts: float | None = None,
) -> None:
    t = time.monotonic() if now_ts is None else now_ts
    if missing:
        dur = _MISSING_MODEL_COOLDOWN_SECONDS
    elif quota:
        dur = _QUOTA_COOLDOWN_SECONDS
    else:
        dur = _MODEL_COOLDOWN_SECONDS
    _model_cooldown_until[model] = t + dur


def _mark_healthy(model: str) -> None:
    _model_cooldown_until.pop(model, None)


def order_candidates(primary: str, fallback_csv: str, now_ts: float | None = None) -> list[str]:
    """Order candidate models putting non-cooled-down models first; never returns empty if primary is set."""
    all_cands = candidate_models(primary, fallback_csv)
    t = time.monotonic() if now_ts is None else now_ts
    healthy = [m for m in all_cands if _model_cooldown_until.get(m, 0.0) <= t]
    cooled = [m for m in all_cands if _model_cooldown_until.get(m, 0.0) > t]
    return healthy + cooled


def _is_transient_error(exc: Exception) -> bool:
    if isinstance(exc, (asyncio.TimeoutError, TimeoutError, ConnectionResetError, BrokenPipeError)):
        return True
    msg = str(exc)
    return any(
        tok in msg
        for tok in (
            "503",
            "UNAVAILABLE",
            "504",
            "DEADLINE_EXCEEDED",
            "429",
            "RESOURCE_EXHAUSTED",
            "500",
            "INTERNAL",
            "RemoteProtocolError",
            "ReadTimeout",
            "ConnectTimeout",
        )
    )


def _is_model_unavailable_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(
        tok in msg
        for tok in (
            "404",
            "not_found",
            "not found",
            "is not supported for generatecontent",
            "model_not_found",
        )
    )


async def _iter_stream_with_timeout(
    stream_coro,
    *,
    open_timeout: float,
    chunk_timeout: float,
):
    stream = await asyncio.wait_for(stream_coro, timeout=open_timeout)
    aiter = stream.__aiter__()
    while True:
        try:
            chunk = await asyncio.wait_for(aiter.__anext__(), timeout=chunk_timeout)
        except StopAsyncIteration:
            break
        yield chunk


def _is_quota_error(exc: Exception) -> bool:
    msg = str(exc)
    return any(tok in msg for tok in ("429", "RESOURCE_EXHAUSTED"))


def _is_thinking_unsupported(exc: Exception) -> bool:
    msg = str(exc).lower()
    return ("thinking" in msg) and any(tok in msg for tok in ("400", "invalid_argument", "not supported", "unsupported", "unknown"))


def _is_schema_rejected_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(tok in msg for tok in ("400", "invalid_argument")) and any(
        tok in msg for tok in ("schema", "constraint", "too many states", "response_schema", "additionalproperties")
    )


def candidate_models(primary: str, fallback_csv: str) -> list[str]:
    seen: list[str] = []
    for raw in [primary, *fallback_csv.split(",")]:
        m = raw.strip()
        if m and m not in seen:
            seen.append(m)
    return seen


class GeminiProvider:
    name = "gemini"

    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        if not self.settings.gemini_api_key:
            raise LLMUnavailableError("GEMINI_API_KEY is not configured")
        from google import genai  # lazy import so tests without key stay fast
        self._client = genai.Client(api_key=self.settings.gemini_api_key)

    def _build_contents(self, parts: list[Part]):
        from google.genai import types
        items = []
        for p in parts:
            if p.kind == "text":
                items.append(types.Part.from_text(text=p.text))
            else:
                items.append(types.Part.from_bytes(data=p.image_bytes, mime_type=p.mime_type))
        return items

    def _usage_from_resp(self, resp, model: str) -> Usage:
        meta = getattr(resp, "usage_metadata", None)
        in_tok = int(getattr(meta, "prompt_token_count", 0) or 0) if meta else 0
        cand_tok = int(getattr(meta, "candidates_token_count", 0) or 0) if meta else 0
        thought_tok = int(getattr(meta, "thoughts_token_count", 0) or 0) if meta else 0
        out_tok = cand_tok + thought_tok
        return Usage(
            input_tokens=in_tok,
            output_tokens=out_tok,
            model=model,
            cost_usd=estimate_cost(model, in_tok, out_tok, self.settings),
        )

    def _config(
        self,
        *,
        system: str,
        schema: type[BaseModel] | None,
        temperature: float,
        thinking_level: str | None = None,
        force_prompt_schema: bool = False,
    ):
        from google.genai import types
        afc = types.AutomaticFunctionCallingConfig(disable=True)
        extra_kwargs: dict = {}
        lvl = (thinking_level or "").strip().upper()
        if lvl in ("LOW", "MEDIUM", "HIGH", "MINIMAL"):
            extra_kwargs["thinking_config"] = types.ThinkingConfig(thinking_level=lvl)
        if schema is not None:
            schema_dict = schema.model_json_schema()
            raw_schema = json.dumps(schema_dict, ensure_ascii=False)
            # Gemini Developer API rejects `additionalProperties` and large/deep response_schema graphs
            # (e.g. ExtractionResult with 19 $defs / >15KB triggers 400 "too many states for serving").
            use_prompt_schema = (
                force_prompt_schema
                or '"additionalProperties"' in raw_schema
                or len(raw_schema) > 8000
                or len(schema_dict.get("$defs", {})) > 12
            )
            if use_prompt_schema:
                return types.GenerateContentConfig(
                    system_instruction=(
                        f"{system}\n\nReturn ONLY a valid JSON object matching this JSON Schema:\n{raw_schema}"
                    ),
                    response_mime_type="application/json",
                    temperature=temperature,
                    automatic_function_calling=afc,
                    **extra_kwargs,
                )
            return types.GenerateContentConfig(
                system_instruction=system,
                response_mime_type="application/json",
                response_schema=schema,
                temperature=temperature,
                automatic_function_calling=afc,
                **extra_kwargs,
            )
        return types.GenerateContentConfig(
            system_instruction=system,
            temperature=temperature,
            automatic_function_calling=afc,
            **extra_kwargs,
        )

    def _thinking_level_for(self, schema: type[BaseModel] | None) -> str | None:
        lvl = (self.settings.gemini_thinking_level or "").strip().upper()
        if not lvl:
            return None
        # Keep extraction & formalization fast (LOW thinking); use configured level (default MEDIUM) for solving.
        if schema is not None and schema.__name__ in ("ExtractionResult", "FormalProblem"):
            return "LOW"
        return lvl

    async def generate_json(
        self,
        *,
        model: str,
        system: str,
        parts: list[Part],
        schema: type[BaseModel],
    ) -> LLMResult:
        models = order_candidates(model, self.settings.gemini_fallback_models)
        contents = self._build_contents(parts)
        thinking_level = self._thinking_level_for(schema)
        cfg = self._config(system=system, schema=schema, temperature=0.0, thinking_level=thinking_level)
        cfg_no_think = self._config(system=system, schema=schema, temperature=0.0, thinking_level=None)
        per_attempt_timeout = min(self.settings.llm_timeout_seconds, 30.0)
        last_exc: Exception | None = None

        for m_idx, target in enumerate(models):
            # Fail over fast to healthy backup models (like gemini-3.1-flash-lite) instead of stalling on one 503 model.
            max_attempts = 2 if m_idx == 0 else 1
            active_cfg = cfg
            for attempt in range(max_attempts):
                try:
                    resp = await asyncio.wait_for(
                        self._client.aio.models.generate_content(
                            model=target,
                            contents=contents,
                            config=active_cfg,
                        ),
                        timeout=per_attempt_timeout,
                    )
                    _mark_healthy(target)
                    if m_idx > 0 or attempt > 0:
                        log.info(
                            "Gemini generate_json succeeded after retry/failover",
                            extra={"data": {"model": target, "attempt": attempt + 1}},
                        )
                    return LLMResult(raw_text=resp.text or "", usage=self._usage_from_resp(resp, target))
                except Exception as exc:
                    if active_cfg is cfg and thinking_level and _is_thinking_unsupported(exc):
                        active_cfg = cfg_no_think
                        try:
                            resp = await asyncio.wait_for(
                                self._client.aio.models.generate_content(
                                    model=target,
                                    contents=contents,
                                    config=active_cfg,
                                ),
                                timeout=per_attempt_timeout,
                            )
                            _mark_healthy(target)
                            return LLMResult(raw_text=resp.text or "", usage=self._usage_from_resp(resp, target))
                        except Exception as exc2:
                            exc = exc2
                    if _is_schema_rejected_error(exc):
                        active_cfg = self._config(
                            system=system,
                            schema=schema,
                            temperature=0.0,
                            thinking_level=None if active_cfg is cfg_no_think else thinking_level,
                            force_prompt_schema=True,
                        )
                        try:
                            resp = await asyncio.wait_for(
                                self._client.aio.models.generate_content(
                                    model=target,
                                    contents=contents,
                                    config=active_cfg,
                                ),
                                timeout=per_attempt_timeout,
                            )
                            _mark_healthy(target)
                            return LLMResult(raw_text=resp.text or "", usage=self._usage_from_resp(resp, target))
                        except Exception as exc2:
                            exc = exc2
                    last_exc = exc
                    if _is_model_unavailable_error(exc):
                        _mark_overloaded(target, missing=True)
                        log.warning(
                            "Gemini model unavailable (404/not found), failing over",
                            extra={"data": {"failed_model": target, "has_next": m_idx + 1 < len(models)}},
                        )
                        break
                    if not _is_transient_error(exc):
                        raise LLMUnavailableError(f"Gemini generate_json failed ({target}): {exc}") from exc
                    if _is_quota_error(exc):
                        _mark_overloaded(target, quota=True)
                        log.warning(
                            "Gemini model quota exhausted, failing over",
                            extra={"data": {"failed_model": target, "has_next": m_idx + 1 < len(models)}},
                        )
                        break
                    if attempt + 1 < max_attempts:
                        await asyncio.sleep(0.8 * (attempt + 1))
                        continue
                    _mark_overloaded(target)
                    log.warning(
                        "Gemini model overloaded, failing over",
                        extra={"data": {"failed_model": target, "has_next": m_idx + 1 < len(models)}},
                    )
        # If every candidate hit a transient 503/504, give the primary model one final calm retry.
        if last_exc is not None and _is_transient_error(last_exc) and not _is_quota_error(last_exc):
            await asyncio.sleep(2.0)
            try:
                resp = await asyncio.wait_for(
                    self._client.aio.models.generate_content(
                        model=model,
                        contents=contents,
                        config=cfg,
                    ),
                    timeout=per_attempt_timeout,
                )
                _mark_healthy(model)
                log.info("Gemini generate_json recovered on final retry", extra={"data": {"model": model}})
                return LLMResult(raw_text=resp.text or "", usage=self._usage_from_resp(resp, model))
            except Exception as exc:
                last_exc = exc
        raise LLMUnavailableError(f"Gemini generate_json failed across {models}: {last_exc}") from last_exc

    async def stream_json(
        self,
        *,
        model: str,
        system: str,
        parts: list[Part],
        schema: type[BaseModel],
        usage_out: Usage | None = None,
    ) -> AsyncIterator[str]:
        models = order_candidates(model, self.settings.gemini_fallback_models)
        contents = self._build_contents(parts)
        thinking_level = self._thinking_level_for(schema)
        cfg = self._config(system=system, schema=schema, temperature=0.0, thinking_level=thinking_level)
        cfg_no_think = self._config(system=system, schema=schema, temperature=0.0, thinking_level=None)
        last_exc: Exception | None = None

        open_timeout = min(self.settings.llm_timeout_seconds, 28.0)
        chunk_timeout = min(self.settings.llm_timeout_seconds, 28.0)

        for m_idx, target in enumerate(models):
            emitted = False
            active_cfg = cfg
            for think_try in range(2):
                try:
                    async for chunk in _iter_stream_with_timeout(
                        self._client.aio.models.generate_content_stream(
                            model=target,
                            contents=contents,
                            config=active_cfg,
                        ),
                        open_timeout=open_timeout,
                        chunk_timeout=chunk_timeout,
                    ):
                        if usage_out is not None and getattr(chunk, "usage_metadata", None):
                            u = self._usage_from_resp(chunk, target)
                            usage_out.input_tokens = u.input_tokens
                            usage_out.output_tokens = u.output_tokens
                            usage_out.model = target
                            usage_out.cost_usd = u.cost_usd
                        if chunk.text:
                            emitted = True
                            yield chunk.text
                    _mark_healthy(target)
                    return
                except Exception as exc:
                    if think_try == 0 and not emitted and active_cfg is cfg and thinking_level and _is_thinking_unsupported(exc):
                        active_cfg = cfg_no_think
                        continue
                    last_exc = exc
                    if not emitted and _is_model_unavailable_error(exc):
                        _mark_overloaded(target, missing=True)
                        log.warning(
                            "Gemini stream_json model unavailable (404/not found), failing over",
                            extra={"data": {"failed_model": target, "has_next": m_idx + 1 < len(models)}},
                        )
                        break
                    if emitted or not _is_transient_error(exc):
                        raise LLMUnavailableError(f"Gemini stream_json failed ({target}): {exc}") from exc
                    _mark_overloaded(target, quota=_is_quota_error(exc))
                    log.warning(
                        "Gemini stream_json overloaded/quota before first chunk, failing over",
                        extra={"data": {"failed_model": target, "has_next": m_idx + 1 < len(models)}},
                    )
                    break

        # Final non-stream fallback across candidates
        res = await self.generate_json(model=model, system=system, parts=parts, schema=schema)
        if usage_out is not None:
            usage_out.input_tokens = res.usage.input_tokens
            usage_out.output_tokens = res.usage.output_tokens
            usage_out.model = res.usage.model
            usage_out.cost_usd = res.usage.cost_usd
        yield res.raw_text

    async def stream_text(
        self,
        *,
        model: str,
        system: str,
        parts: list[Part],
        usage_out: Usage | None = None,
    ) -> AsyncIterator[str]:
        models = order_candidates(model, self.settings.gemini_fallback_models)
        contents = self._build_contents(parts)
        cfg = self._config(system=system, schema=None, temperature=0.3)
        last_exc: Exception | None = None

        open_timeout = min(self.settings.llm_timeout_seconds, 22.0)
        chunk_timeout = min(self.settings.llm_timeout_seconds, 25.0)

        for target in models:
            emitted = False
            try:
                async for chunk in _iter_stream_with_timeout(
                    self._client.aio.models.generate_content_stream(
                        model=target,
                        contents=contents,
                        config=cfg,
                    ),
                    open_timeout=open_timeout,
                    chunk_timeout=chunk_timeout,
                ):
                    if usage_out is not None and getattr(chunk, "usage_metadata", None):
                        u = self._usage_from_resp(chunk, target)
                        usage_out.input_tokens = u.input_tokens
                        usage_out.output_tokens = u.output_tokens
                        usage_out.model = target
                        usage_out.cost_usd = u.cost_usd
                    if chunk.text:
                        emitted = True
                        yield chunk.text
                _mark_healthy(target)
                return
            except Exception as exc:
                last_exc = exc
                if not emitted and _is_model_unavailable_error(exc):
                    _mark_overloaded(target, missing=True)
                    continue
                if emitted or not _is_transient_error(exc):
                    raise LLMUnavailableError(f"Gemini stream_text failed ({target}): {exc}") from exc
                _mark_overloaded(target)
        raise LLMUnavailableError(f"Gemini stream_text failed across {models}: {last_exc}") from last_exc
