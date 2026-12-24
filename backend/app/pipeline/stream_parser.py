"""Incremental JSON stream parser that emits completed `assumptions` and individual `steps` objects
as the LLM streams structured JSON."""
from __future__ import annotations

import json


class StepStreamParser:
    """Watches a streamed JSON object for `"assumptions": [...]` and `"steps": [{...}, ...]`.
    String- and escape-aware so braces inside LaTeX strings never corrupt depth tracking."""

    def __init__(self) -> None:
        self._buf: str = ""
        self._emitted_assumptions = False
        self._steps_array_start: int | None = None
        self._steps_scan_pos: int = 0
        self._emitted_step_count: int = 0

    @property
    def full_text(self) -> str:
        return self._buf

    def feed(self, chunk: str) -> list[tuple[str, object]]:
        self._buf += chunk
        events: list[tuple[str, object]] = []

        if not self._emitted_assumptions:
            arr = self._try_extract_array('"assumptions"')
            if arr is not None:
                self._emitted_assumptions = True
                events.append(("assumptions", arr))

        if self._steps_array_start is None:
            idx = self._find_key_array_open('"steps"')
            if idx is not None:
                self._steps_array_start = idx
                self._steps_scan_pos = idx + 1  # right after '['

        if self._steps_array_start is not None:
            for step_obj in self._scan_completed_objects():
                self._emitted_step_count += 1
                events.append(("step", step_obj))

        return events

    def _find_key_array_open(self, key_literal: str) -> int | None:
        """Find `[` for a top-level key (`brace_depth == 1`, outside strings) so nested objects or
        string contents mentioning `"steps": [` never hijack stream parsing."""
        buf = self._buf
        n = len(buf)
        klen = len(key_literal)
        brace_depth = 0
        bracket_depth = 0
        in_str = False
        esc = False
        i = 0
        while i < n:
            ch = buf[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                i += 1
                continue
            if ch == '"':
                if brace_depth == 1 and bracket_depth == 0 and buf.startswith(key_literal, i):
                    j = i + klen
                    while j < n and buf[j] in " \t\r\n":
                        j += 1
                    if j < n and buf[j] == ":":
                        j += 1
                        while j < n and buf[j] in " \t\r\n":
                            j += 1
                        if j < n and buf[j] == "[":
                            return j
                in_str = True
            elif ch == "{":
                brace_depth += 1
            elif ch == "}":
                brace_depth = max(0, brace_depth - 1)
            elif ch == "[":
                bracket_depth += 1
            elif ch == "]":
                bracket_depth = max(0, bracket_depth - 1)
            i += 1
        return None

    def _try_extract_array(self, key_literal: str) -> list | None:
        start = self._find_key_array_open(key_literal)
        if start is None:
            return None
        buf = self._buf
        depth = 0
        in_str = False
        esc = False
        for i in range(start, len(buf)):
            ch = buf[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "[":
                    depth += 1
                elif ch == "]":
                    depth -= 1
                    if depth == 0:
                        try:
                            val = json.loads(buf[start : i + 1])
                            return val if isinstance(val, list) else None
                        except json.JSONDecodeError:
                            return None
        return None

    def _scan_completed_objects(self) -> list[dict]:
        buf = self._buf
        n = len(buf)
        i = self._steps_scan_pos
        completed: list[dict] = []

        while i < n:
            # Skip whitespace and commas between elements
            while i < n and buf[i] in " \t\r\n,":
                i += 1
            if i >= n or buf[i] == "]":
                break
            if buf[i] != "{":
                break
            obj_start = i
            depth = 0
            in_str = False
            esc = False
            j = obj_start
            closed = False
            while j < n:
                ch = buf[j]
                if in_str:
                    if esc:
                        esc = False
                    elif ch == "\\":
                        esc = True
                    elif ch == '"':
                        in_str = False
                else:
                    if ch == '"':
                        in_str = True
                    elif ch == "{":
                        depth += 1
                    elif ch == "}":
                        depth -= 1
                        if depth == 0:
                            closed = True
                            break
                j += 1
            if not closed:
                break
            raw_obj = buf[obj_start : j + 1]
            try:
                parsed = json.loads(raw_obj)
                if isinstance(parsed, dict):
                    completed.append(parsed)
            except json.JSONDecodeError:
                pass
            i = j + 1
            self._steps_scan_pos = i

        return completed
