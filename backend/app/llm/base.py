"""LLM provider protocol and shared types."""
from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Literal, Protocol

from pydantic import BaseModel


@dataclass(frozen=True)
class Part:
    kind: Literal["text", "image"]
    text: str = ""
    image_bytes: bytes = b""
    mime_type: str = "image/png"


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""
    cost_usd: float = 0.0


@dataclass
class LLMResult:
    raw_text: str
    data: dict | None = None
    usage: Usage = field(default_factory=Usage)


class LLMOutputError(RuntimeError):
    """Raised when the LLM fails schema validation after retries."""


class LLMUnavailableError(RuntimeError):
    """Raised when the upstream provider is unreachable or returns a transport error."""


class LLMProvider(Protocol):
    name: str

    async def generate_json(
        self,
        *,
        model: str,
        system: str,
        parts: list[Part],
        schema: type[BaseModel],
    ) -> LLMResult: ...

    def stream_json(
        self,
        *,
        model: str,
        system: str,
        parts: list[Part],
        schema: type[BaseModel],
        usage_out: Usage | None = None,
    ) -> AsyncIterator[str]: ...

    def stream_text(
        self,
        *,
        model: str,
        system: str,
        parts: list[Part],
        usage_out: Usage | None = None,
    ) -> AsyncIterator[str]: ...
