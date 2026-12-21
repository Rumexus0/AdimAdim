"""Versioned prompt loader reading prompts/manifest.yaml and prompts/<name>/<version>.md."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

from app.config import get_settings


@dataclass(frozen=True)
class Prompt:
    name: str
    version: str
    text: str
    sha: str


def load_manifest(prompts_dir: Path | None = None) -> dict[str, str]:
    base = prompts_dir or get_settings().prompts_dir
    manifest_path = base / "manifest.yaml"
    data = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Invalid prompts/manifest.yaml")
    return {str(k): str(v) for k, v in data.items()}


@lru_cache(maxsize=32)
def _read_prompt_cached(base_str: str, name: str, version: str) -> Prompt:
    path = Path(base_str) / name / f"{version}.md"
    if not path.exists():
        raise FileNotFoundError(f"Prompt file not found: {path}")
    text = path.read_text(encoding="utf-8")
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
    return Prompt(name=name, version=version, text=text, sha=sha)


def load_prompt(name: str, *, version: str | None = None, prompts_dir: Path | None = None) -> Prompt:
    base = prompts_dir or get_settings().prompts_dir
    manifest = load_manifest(base)
    ver = version or manifest[name]
    return _read_prompt_cached(str(base.resolve()), name, ver)


def load_refusal_templates(prompts_dir: Path | None = None) -> dict[str, str]:
    prompt = load_prompt("refusal", prompts_dir=prompts_dir)
    data = yaml.safe_load(prompt.text)
    return {str(k): str(v) for k, v in (data or {}).items()}
