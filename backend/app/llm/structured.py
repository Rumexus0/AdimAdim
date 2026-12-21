"""Schema-validated LLM calls with up to 2 retries on invalid JSON/schema output."""
from __future__ import annotations

import json
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.llm.base import LLMOutputError, LLMProvider, Part, Usage

T = TypeVar("T", bound=BaseModel)


def _extract_json_blob(raw: str) -> str:
    s = raw.strip()
    if s.startswith("```"):
        lines = s.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        s = "\n".join(lines).strip()
    return s


def parse_and_validate(raw_text: str, schema: type[T]) -> T:
    blob = _extract_json_blob(raw_text)
    data = json.loads(blob)
    return schema.model_validate(data)


async def call_validated(
    provider: LLMProvider,
    *,
    model: str,
    system: str,
    parts: list[Part],
    schema: type[T],
    max_retries: int = 2,
) -> tuple[T, Usage]:
    """Call provider.generate_json and validate against `schema`.
    Retries up to `max_retries` times (total max_retries + 1 attempts), appending the
    validation error to guide the model on retry."""
    total_usage = Usage(model=model)
    attempt_parts = list(parts)
    last_err: Exception | None = None

    for attempt in range(max_retries + 1):
        res = await provider.generate_json(
            model=model,
            system=system,
            parts=attempt_parts,
            schema=schema,
        )
        total_usage.input_tokens += res.usage.input_tokens
        total_usage.output_tokens += res.usage.output_tokens
        total_usage.cost_usd = round(total_usage.cost_usd + res.usage.cost_usd, 6)
        try:
            if res.data is not None:
                parsed = schema.model_validate(res.data)
            else:
                parsed = parse_and_validate(res.raw_text, schema)
            return parsed, total_usage
        except (json.JSONDecodeError, ValidationError, TypeError, ValueError) as exc:
            last_err = exc
            if attempt < max_retries:
                attempt_parts = list(parts) + [
                    Part(
                        kind="text",
                        text=(
                            f"Your previous output failed JSON/schema validation: {str(exc)[:600]}. "
                            "Return ONLY valid JSON matching the exact schema."
                        ),
                    )
                ]

    raise LLMOutputError(f"LLM output failed validation after {max_retries + 1} attempts: {last_err}")
