"""Google Gemini multimodal provider using the official google-genai SDK."""
from __future__ import annotations

from collections.abc import AsyncIterator
import asyncio

from pydantic import BaseModel

from app.config import Settings, get_settings
from app.llm.base import LLMResult, LLMUnavailableError, Part, Usage
from app.llm.cost import estimate_cost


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
        out_tok = int(getattr(meta, "candidates_token_count", 0) or 0) if meta else 0
        return Usage(
            input_tokens=in_tok,
            output_tokens=out_tok,
            model=model,
            cost_usd=estimate_cost(model, in_tok, out_tok, self.settings),
        )

    async def generate_json(
        self,
        *,
        model: str,
        system: str,
        parts: list[Part],
        schema: type[BaseModel],
    ) -> LLMResult:
        from google.genai import types
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                resp = await asyncio.wait_for(
                    self._client.aio.models.generate_content(
                        model=model,
                        contents=self._build_contents(parts),
                        config=types.GenerateContentConfig(
                            system_instruction=system,
                            response_mime_type="application/json",
                            response_schema=schema,
                            temperature=0.2,
                        ),
                    ),
                    timeout=self.settings.llm_timeout_seconds,
                )
                raw = resp.text or ""
                return LLMResult(raw_text=raw, usage=self._usage_from_resp(resp, model))
            except Exception as exc:
                last_exc = exc
                msg = str(exc)
                if attempt < 2 and ("503" in msg or "UNAVAILABLE" in msg or "504" in msg or "429" in msg):
                    await asyncio.sleep(1.0 * (2 ** attempt))
                    continue
                raise LLMUnavailableError(f"Gemini generate_json failed: {exc}") from exc
        raise LLMUnavailableError(f"Gemini generate_json failed: {last_exc}") from last_exc

    async def stream_json(
        self,
        *,
        model: str,
        system: str,
        parts: list[Part],
        schema: type[BaseModel],
        usage_out: Usage | None = None,
    ) -> AsyncIterator[str]:
        from google.genai import types
        emitted = False
        try:
            stream = await self._client.aio.models.generate_content_stream(
                model=model,
                contents=self._build_contents(parts),
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    response_mime_type="application/json",
                    response_schema=schema,
                    temperature=0.2,
                ),
            )
            async for chunk in stream:
                if usage_out is not None and getattr(chunk, "usage_metadata", None):
                    u = self._usage_from_resp(chunk, model)
                    usage_out.input_tokens = u.input_tokens
                    usage_out.output_tokens = u.output_tokens
                    usage_out.model = model
                    usage_out.cost_usd = u.cost_usd
                if chunk.text:
                    emitted = True
                    yield chunk.text
        except Exception as exc:
            # Fallback to non-streaming call (with retries) only when no partial JSON was emitted
            msg = str(exc)
            if not emitted and ("503" in msg or "UNAVAILABLE" in msg or "504" in msg):
                res = await self.generate_json(model=model, system=system, parts=parts, schema=schema)
                if usage_out is not None:
                    usage_out.input_tokens = res.usage.input_tokens
                    usage_out.output_tokens = res.usage.output_tokens
                    usage_out.model = model
                    usage_out.cost_usd = res.usage.cost_usd
                yield res.raw_text
                return
            raise LLMUnavailableError(f"Gemini stream_json failed: {exc}") from exc

    async def stream_text(
        self,
        *,
        model: str,
        system: str,
        parts: list[Part],
        usage_out: Usage | None = None,
    ) -> AsyncIterator[str]:
        from google.genai import types
        try:
            stream = await self._client.aio.models.generate_content_stream(
                model=model,
                contents=self._build_contents(parts),
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    temperature=0.3,
                ),
            )
            async for chunk in stream:
                if usage_out is not None and getattr(chunk, "usage_metadata", None):
                    u = self._usage_from_resp(chunk, model)
                    usage_out.input_tokens = u.input_tokens
                    usage_out.output_tokens = u.output_tokens
                    usage_out.model = model
                    usage_out.cost_usd = u.cost_usd
                if chunk.text:
                    yield chunk.text
        except Exception as exc:
            raise LLMUnavailableError(f"Gemini stream_text failed: {exc}") from exc
